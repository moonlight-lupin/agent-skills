"""Nonblocking background index runtime regression tests.

These tests are hermetic: synthetic manifests/loaders replace filesystem
discovery and YAML parsing so the hot-path timeouts are deterministic.
"""

from __future__ import annotations

import importlib.util
import json
import os
import statistics
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from scripts import index_runtime as ir


PLUGIN_DIR = Path(__file__).resolve().parent.parent


def _load_plugin():
    name = f"_sr_runtime_plugin_{id(object())}"
    spec = importlib.util.spec_from_file_location(name, PLUGIN_DIR / "__init__.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _skill(skill_id: str, description: str, text: str | None = None) -> dict:
    return {
        "skill_id": skill_id,
        "name": skill_id.rsplit("/", 1)[-1],
        "description": description,
        "text": text
        or f"{skill_id} {skill_id.rsplit('/', 1)[-1]} {description} triggers: {description}",
    }


def _make_runtime(tmp_path, manifest_fn, loader_fn, *, cache_enabled=False):
    home = str((tmp_path / "home").resolve(strict=False))
    (tmp_path / "home").mkdir(parents=True, exist_ok=True)
    runtime = ir.IndexRuntime(
        manifest_fn=manifest_fn,
        loader=loader_fn,
        cache_enabled=cache_enabled,
        refresh_interval=3600.0,
    )
    runtime.start()
    return runtime, home


def _stop(runtime):
    try:
        runtime.stop(timeout=2.0)
    except Exception:
        pass


def test_cold_callback_never_waits_for_slow_discovery(tmp_path, monkeypatch):
    slow_started = threading.Event()
    calls = {"manifest": 0, "loader": 0}

    def manifest():
        calls["manifest"] += 1
        time.sleep(0.4)
        return ("m1",)

    def loader():
        calls["loader"] += 1
        slow_started.set()
        time.sleep(0.8)
        return [_skill("kernel-driver-ioctl", "Windows kernel driver IOCTL pool overflow")]

    monkeypatch.setenv("HERMES_HOME", str(tmp_path / "home"))
    runtime, home = _make_runtime(tmp_path, manifest, loader)
    plugin = _load_plugin()
    plugin._runtime = runtime
    plugin._runtime_mod = ir
    plugin._session_capability_snaps["s1"] = (time.time(), {"kernel-driver-ioctl"})
    try:
        runtime.request_refresh(home, "test-cold")
        # Wait until the worker is actually inside slow discovery.
        assert slow_started.wait(2.0)
        t0 = time.perf_counter()
        out = plugin._on_pre_llm_call(
            session_id="s1",
            user_message="kernel ioctl privilege escalation",
            is_first_turn=False,
        )
        elapsed = time.perf_counter() - t0
        assert out is None
        assert elapsed < 0.10, f"cold pre_llm_call blocked {elapsed:.3f}s"

        # Repeated concurrent hot calls during the build coalesce.
        def invoke(_):
            t = time.perf_counter()
            plugin._on_pre_llm_call(
                session_id="s1", user_message="kernel ioctl", is_first_turn=False
            )
            return time.perf_counter() - t

        with ThreadPoolExecutor(max_workers=8) as pool:
            timings = list(pool.map(invoke, range(24)))
            for _ in range(12):
                runtime.request_refresh(home, "concurrent")
        assert max(timings) < 0.10
        assert runtime.wait_until_ready(home, timeout=5.0)
        assert calls["loader"] == 1
        t0 = time.perf_counter()
        result = runtime.query(home, "kernel driver ioctl", top_k=3)
        assert time.perf_counter() - t0 < 0.05
        assert result and result[0][0][0] == "kernel-driver-ioctl"
    finally:
        _stop(runtime)


def test_lifecycle_event_only_schedules_refresh(tmp_path, monkeypatch):
    calls = {"loader": 0}
    gate = threading.Event()

    def manifest():
        return ("m1",)

    def loader():
        calls["loader"] += 1
        gate.wait(timeout=2.0)
        return [_skill("demo", "demo skill")]

    monkeypatch.setenv("HERMES_HOME", str(tmp_path / "home"))
    runtime, home = _make_runtime(tmp_path, manifest, loader)
    plugin = _load_plugin()
    plugin._runtime = runtime
    plugin._runtime_mod = ir
    try:
        runtime.request_refresh(home, "initial")
        time.sleep(0.05)
        t0 = time.perf_counter()
        plugin._on_skill_lifecycle("installed", skill_name="demo")
        plugin._on_skill_lifecycle("modified", skill_name="demo")
        assert time.perf_counter() - t0 < 0.05
        gate.set()
        # The two events arrived while the initial build was running and
        # coalesce into at most one follow-up build, never concurrent ones.
        assert runtime.wait_until_ready(home, timeout=5.0)
        time.sleep(0.1)
        assert 1 <= calls["loader"] <= 2
    finally:
        _stop(runtime)


def test_failed_rebuild_keeps_last_known_good_index(tmp_path, monkeypatch):
    state = {"version": "v1", "fail": False, "skill": "one"}

    def manifest():
        return (state["version"],)

    def loader():
        if state["fail"]:
            raise RuntimeError("simulated discovery failure")
        return [_skill(state["skill"], f"{state['skill']} windows skill")]

    monkeypatch.setenv("HERMES_HOME", str(tmp_path / "home"))
    runtime, home = _make_runtime(tmp_path, manifest, loader)
    try:
        runtime.request_refresh(home, "initial")
        assert runtime.wait_until_ready(home, timeout=5.0)
        first = runtime.stats()["homes"][0]
        assert first["generation"] == 1
        assert first["skill_count"] == 1

        state["version"] = "v2"
        state["fail"] = True
        runtime.request_refresh(home, "lifecycle", force=True)
        deadline = time.time() + 5.0
        while time.time() < deadline:
            info = runtime.stats()["homes"][0]
            if not info["building"] and info["status"] in ("degraded", "error"):
                break
            time.sleep(0.01)
        after = runtime.stats()["homes"][0]
        assert after["status"] == "degraded"
        assert after["last_error"]
        assert after["generation"] == 1
        assert after["skill_count"] == 1
        # Stale index fails open instead of leaking changed visibility.
        assert runtime.query(home, "windows skill", visible_names={"one"}) is None

        state["fail"] = False
        state["version"] = "v3"
        state["skill"] = "two"
        runtime.request_refresh(home, "retry", force=True)
        deadline = time.time() + 5.0
        while time.time() < deadline:
            info = runtime.stats()["homes"][0]
            if info["status"] == "ready" and info["generation"] >= 2:
                break
            time.sleep(0.01)
        assert runtime.wait_until_ready(home, timeout=5.0)
        result = runtime.query(home, "two windows skill", top_k=3)
        assert result and result[0][0][0] == "two"
    finally:
        _stop(runtime)


def test_persistent_cache_restore_corruption_and_profile_isolation(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path / "home"))

    def manifest():
        return ("m1",)

    def loader_a():
        return [_skill("alpha", "cache persistence skill")]

    runtime, home = _make_runtime(tmp_path, manifest, loader_a, cache_enabled=True)
    try:
        runtime.request_refresh(home, "build")
        assert runtime.wait_until_ready(home, timeout=5.0)
        cache_path = runtime._cache_path(home)
        assert cache_path.exists()
        payload = json.loads(cache_path.read_text(encoding="utf-8"))
        assert payload["schema_version"] == ir.SCHEMA_VERSION
        assert payload["skills"][0]["skill_id"] == "alpha"
    finally:
        _stop(runtime)

    # Warm restart must not touch the loader.
    def loader_forbidden():
        raise AssertionError("loader must not run on warm cache restore")

    runtime2, home2 = _make_runtime(tmp_path, manifest, loader_forbidden, cache_enabled=True)
    try:
        runtime2.request_refresh(home2, "warm")
        assert runtime2.wait_until_ready(home2, timeout=5.0)
        info = runtime2.stats()["homes"][0]
        assert info["cache_hit"] is True
        result = runtime2.query(home2, "cache persistence", top_k=2)
        assert result and result[0][0][0] == "alpha"
    finally:
        _stop(runtime2)

    # Corrupt cache is discarded and rebuilt automatically.
    cache_path.write_text("{not valid json", encoding="utf-8")
    runtime3, home3 = _make_runtime(tmp_path, manifest, loader_a, cache_enabled=True)
    try:
        runtime3.request_refresh(home3, "corrupt")
        assert runtime3.wait_until_ready(home3, timeout=5.0)
        info = runtime3.stats()["homes"][0]
        assert info["cache_hit"] is False
        assert json.loads(cache_path.read_text(encoding="utf-8"))["schema_version"] == ir.SCHEMA_VERSION
    finally:
        _stop(runtime3)

    # Incompatible schema version is rebuilt, not trusted.
    bad = json.loads(cache_path.read_text(encoding="utf-8"))
    bad["schema_version"] = ir.SCHEMA_VERSION + 99
    cache_path.write_text(json.dumps(bad), encoding="utf-8")
    runtime4, home4 = _make_runtime(tmp_path, manifest, loader_a, cache_enabled=True)
    try:
        runtime4.request_refresh(home4, "schema")
        assert runtime4.wait_until_ready(home4, timeout=5.0)
        assert runtime4.stats()["homes"][0]["cache_hit"] is False
    finally:
        _stop(runtime4)


def test_cache_is_profile_isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path / "profile-a"))

    def manifest_for(home_name):
        return lambda: (f"{home_name}-manifest",)

    def make_loader(home_name):
        def loader():
            current = Path(os.environ["HERMES_HOME"]).name
            return [_skill(f"{current}-skill", f"skill owned by {home_name}")]
        return loader

    a_home_dir = tmp_path / "profile-a"
    b_home_dir = tmp_path / "profile-b"
    a_home_dir.mkdir()
    b_home_dir.mkdir()
    runtime, home_a = _make_runtime(
        tmp_path / "a", manifest_for("a"), make_loader("a"), cache_enabled=True
    )
    home_b = str(b_home_dir.resolve(strict=False))
    try:
        runtime.request_refresh(home_a, "a")
        assert runtime.wait_until_ready(home_a, timeout=5.0)
        monkeypatch.setenv("HERMES_HOME", home_b)
        runtime.request_refresh(home_b, "b")
        assert runtime.wait_until_ready(home_b, timeout=5.0)
        result_a = runtime.query(home_a, "skill owned profile-a", top_k=1)
        result_b = runtime.query(home_b, "skill owned profile-b", top_k=1)
        assert result_a and result_a[0][0][0] == "profile-a-skill"
        assert result_b and result_b[0][0][0] == "profile-b-skill"
        assert runtime._cache_path(home_a) != runtime._cache_path(home_b)
    finally:
        _stop(runtime)


def test_config_disabled_changes_never_leak_from_stale_cache(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path / "home"))
    disabled = {"names": {"eop-skill"}}
    gate = threading.Event()

    def manifest():
        return ("m-" + ",".join(sorted(disabled["names"])),)

    def loader():
        gate.wait(timeout=2.0)
        return [
            _skill("eop-skill", "Windows EoP privilege escalation kernel", "eop lpe privilege escalation kernel driver"),
            _skill("dos-skill", "Windows DoS crash hang resource exhaustion", "dos denial of service crash hang"),
        ]

    # Patch the shared disabled lookup used by the background builder.
    fake_agent = type(sys)("agent")
    fake_utils = type(sys)("agent.skill_utils")
    fake_utils.get_disabled_skill_names = lambda platform=None: set(disabled["names"])
    fake_agent.skill_utils = fake_utils
    monkeypatch.setitem(sys.modules, "agent", fake_agent)
    monkeypatch.setitem(sys.modules, "agent.skill_utils", fake_utils)

    runtime, home = _make_runtime(tmp_path, manifest, loader)
    try:
        runtime.request_refresh(home, "initial")
        gate.set()
        assert runtime.wait_until_ready(home, timeout=5.0)
        result = runtime.query(home, "eop privilege escalation", top_k=5, platform_hint="cli")
        ids = [sid for sid, _ in (result[0] if result else [])]
        assert "eop-skill" not in ids
        assert "dos-skill" in ids

        # Newly disabled skill must not appear while the config-change rebuild
        # is still in flight (stale index fails open).
        disabled["names"] = {"dos-skill"}
        gate.clear()
        runtime.request_refresh(home, "config-changed", force=True)
        in_flight = runtime.query(
            home, "dos denial crash", top_k=5, platform_hint="cli",
            visible_names={"eop-skill", "dos-skill"},
        )
        assert in_flight is None
        gate.set()
        deadline = time.time() + 5.0
        while time.time() < deadline:
            info = runtime.stats()["homes"][0]
            if info["status"] == "ready" and info["generation"] >= 2:
                break
            time.sleep(0.01)
        result = runtime.query(home, "eop privilege escalation", top_k=5, platform_hint="cli")
        ids = [sid for sid, _ in (result[0] if result else [])]
        assert "eop-skill" in ids
        assert "dos-skill" not in ids
    finally:
        _stop(runtime)


def test_lifecycle_hook_reaches_runtime(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path / "home"))
    seen = []

    class FakeRuntime:
        def __init__(self):
            self.home_key = lambda: str(tmp_path / "home")

        def request_refresh(self, *args, **kwargs):
            seen.append((args, kwargs))

        def clear_rerank_cache(self, *args, **kwargs):
            pass

    plugin = _load_plugin()
    old_runtime, old_mod = plugin._runtime, plugin._runtime_mod
    plugin._runtime = FakeRuntime()
    plugin._runtime_mod = ir
    try:
        plugin._on_skill_lifecycle("installed", skill_name="x")
        plugin._on_skill_lifecycle("modified", skill_name="x")
        assert seen
    finally:
        plugin._runtime, plugin._runtime_mod = old_runtime, old_mod


def test_platform_disabled_not_leaked(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path / "home"))
    lookup = {
        "cli": {"secret-cli"},
        "telegram": set(),
    }

    fake_agent = type(sys)("agent")
    fake_utils = type(sys)("agent.skill_utils")
    fake_utils.get_disabled_skill_names = lambda platform=None: set(lookup.get(platform or "cli", set()))
    fake_agent.skill_utils = fake_utils
    monkeypatch.setitem(sys.modules, "agent", fake_agent)
    monkeypatch.setitem(sys.modules, "agent.skill_utils", fake_utils)

    runtime, home = _make_runtime(
        tmp_path,
        lambda: ("m1",),
        lambda: [
            _skill("secret-cli", "telegram bot skill", "telegram bot messages"),
            _skill("public", "telegram public skill", "telegram public messages"),
        ],
    )
    try:
        runtime.register_platform(home, "telegram")
        runtime.request_refresh(home, "initial")
        assert runtime.wait_until_ready(home, timeout=5.0)
        cli = runtime.query(home, "telegram messages", top_k=5, platform_hint="cli")
        cli_ids = [sid for sid, _ in (cli[0] if cli else [])]
        assert "secret-cli" not in cli_ids
        tg = runtime.query(home, "telegram messages", top_k=5, platform_hint="telegram")
        tg_ids = [sid for sid, _ in (tg[0] if tg else [])]
        assert "secret-cli" in tg_ids
    finally:
        _stop(runtime)


def _large_corpus(n: int) -> list[dict]:
    domains = [
        ("windows privilege escalation eop lpe token impersonation", "windows kernel driver ioctl irp pool overflow"),
        ("denial of service dos crash hang resource exhaustion", "fuzzing differential testing crash triage root cause"),
        ("named pipe ipc pipe server impersonation access token", "reverse engineering disassembly decompilation ghidra ida"),
        ("windows internals object security security descriptor access check", "kernel device object native api ring0"),
    ]
    skills = []
    for i in range(n):
        first, second = domains[i % len(domains)]
        skills.append(
            {
                "skill_id": f"skill-{i:05d}",
                "name": f"skill-{i:05d}",
                "description": f"{first} {second} fixture skill {i}",
                "text": f"skill-{i:05d} {first} {second} triggers: {first} {second}",
            }
        )
    return skills


@pytest.mark.parametrize("size", [873, 1000, 3000, 5000])
def test_warm_retrieval_performance_scales(tmp_path, monkeypatch, size):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path / "home"))
    corpus = _large_corpus(size)

    runtime, home = _make_runtime(tmp_path, lambda: ("large",), lambda: corpus)
    try:
        runtime.request_refresh(home, "large")
        assert runtime.wait_until_ready(home, timeout=30.0)
        assert runtime.stats()["homes"][0]["skill_count"] == size

        queries = [
            "windows privilege escalation kernel driver ioctl",
            "named pipe impersonation access token",
            "fuzzing differential testing root cause crash",
            "object security descriptor kernel ring0",
        ]
        # Warm-up
        for q in queries:
            runtime.query(home, q, top_k=6)
        # Uncached, distinct queries must also meet p99 target.
        uncached = []
        for i in range(12):
            q = f"{queries[i % len(queries)]} variant{i}"
            t0 = time.perf_counter()
            runtime.query(home, q, top_k=6, platform_hint="cli")
            uncached.append((time.perf_counter() - t0) * 1000.0)
        assert max(uncached) < 50.0, f"uncached p99 {max(uncached):.2f}ms for {size} skills"
        if size <= 1000:
            assert statistics.mean(uncached) < 10.0
        timings = []
        for i in range(40):
            q = queries[i % len(queries)]
            t0 = time.perf_counter()
            result = runtime.query(home, q, top_k=6, platform_hint="cli")
            timings.append((time.perf_counter() - t0) * 1000.0)
            assert result and result[0]
        avg = statistics.mean(timings)
        p99 = max(timings)
        assert avg < 10.0, f"avg warm retrieval {avg:.2f}ms for {size} skills"
        assert p99 < 50.0, f"p99 warm retrieval {p99:.2f}ms for {size} skills"
    finally:
        _stop(runtime)


def test_retrieval_quality_windows_security_terms(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path / "home"))
    corpus = [
        _skill("win-eop", "Windows local privilege escalation via access token impersonation and UAC", "windows eop lpe privilege escalation token impersonation uac integrity level"),
        _skill("win-dos", "Windows denial of service crash hang resource exhaustion analysis", "dos denial of service crash hang resource exhaustion bugcheck"),
        _skill("kernel-ioctl", "Windows kernel driver IOCTL IRP pool overflow vulnerability research", "kernel driver ioctl irp pool overflow device object ring0"),
        _skill("named-pipe", "Named pipe server impersonation IPC access token escalation", "named pipe ipc pipe server impersonation access token windows"),
        _skill("rev-eng", "Reverse engineering disassembly decompilation with Ghidra and IDA", "reverse engineering disassembly decompilation ghidra ida binary analysis"),
        _skill("fuzzing", "Differential fuzzing crash triage and root cause analysis", "fuzzing differential testing crash triage root cause analysis"),
        _skill("object-sec", "Windows object security descriptor access check internals", "windows internals object security security descriptor access check dacl sac"),
    ]
    runtime, home = _make_runtime(tmp_path, lambda: ("q",), lambda: corpus)
    try:
        runtime.request_refresh(home, "q")
        assert runtime.wait_until_ready(home, timeout=5.0)
        cases = {
            "eop lpe privilege escalation": "win-eop",
            "DoS crash hang resource exhaustion": "win-dos",
            "kernel driver IOCTL IRP": "kernel-ioctl",
            "named pipe IPC impersonation": "named-pipe",
            "reverse engineering disassembly decompilation": "rev-eng",
            "fuzzing differential testing root cause": "fuzzing",
            "windows internals object security descriptor": "object-sec",
        }
        for query, expected in cases.items():
            result = runtime.query(home, query, top_k=4)
            assert result, query
            ids = [sid for sid, _ in result[0]]
            assert expected in ids, f"{query!r} -> {ids}"

        # A query about one bug class still surfaces complementary skills.
        result = runtime.query(home, "eop privilege escalation via impersonation", top_k=6)
        ids = [sid for sid, _ in result[0]]
        assert "win-eop" in ids
        assert "named-pipe" in ids

        # Deterministic tie-breaking: same query twice gives same ordering.
        first = runtime.query(home, "windows kernel", top_k=5)
        second = runtime.query(home, "windows kernel", top_k=5)
        assert first[0] == second[0]
    finally:
        _stop(runtime)


def test_missing_optional_yaml_and_dependencies_still_fail_soft(tmp_path, monkeypatch):
    """Synthetic runtime must not import optional YAML or network modules."""
    monkeypatch.setenv("HERMES_HOME", str(tmp_path / "home"))
    runtime, home = _make_runtime(tmp_path, lambda: ("x",), lambda: [_skill("x", "x")])
    try:
        runtime.request_refresh(home, "x")
        assert runtime.wait_until_ready(home, timeout=5.0)
        assert runtime.query(home, "x", top_k=1)
        module_source = (PLUGIN_DIR / "scripts" / "index_runtime.py").read_text(encoding="utf-8")
        assert "import pickle" not in module_source
        assert "requests." not in module_source
    finally:
        _stop(runtime)
