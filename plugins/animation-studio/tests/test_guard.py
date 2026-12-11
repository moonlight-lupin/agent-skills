"""Tests for the animation-studio guard hooks.

Each test names the failure it defends against. The hook module is loaded by path so
the tests need neither Hermes nor an installed plugin.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

GUARD_DIR = Path(__file__).resolve().parent.parent / "guard"
PKG = "animation_studio_guard_under_test"


def _load_guard():
    if PKG in sys.modules:
        return sys.modules[PKG]
    spec = importlib.util.spec_from_file_location(
        PKG, GUARD_DIR / "__init__.py", submodule_search_locations=[str(GUARD_DIR)]
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[PKG] = module
    spec.loader.exec_module(module)
    return module


guard = _load_guard()
core = sys.modules[f"{PKG}.core"]

GOOD_PROMPT = """CHARACTER AND EMOTIONAL CONTROL
Mara is Image 2. Emotion is shown through restraint.

PERFORMANCE RULES
Nobody looks at the camera.

CONTINUITY
Same faces and wardrobe as the first frame.

TIMED BEATS (total 6 s)
0.0-2.0 s: Mara tugs at her glove.
2.0-6.0 s: She looks up, then away. Hold.
"""

I2V = "minimax/h3-max/image-to-video"
R2V = "bytedance/seedance-2.5/reference-to-video"
T2V = "minimax/h3-max/text-to-video"


class FakeState:
    def __init__(self):
        self.data = {}

    def get(self, key, default=None):
        return self.data.get(key, default)

    def set(self, key, value):
        self.data[key] = value


class FakeCtx:
    def __init__(self, **settings):
        self.settings = settings
        self.state = FakeState()
        self.hooks = {}

    def get_config(self, key, default=None):
        return self.settings.get(key, default)

    def register_hook(self, name, callback, **kwargs):
        self.hooks[name] = callback


def make(**settings):
    ctx = FakeCtx(**settings)
    guard.register(ctx)
    return ctx


def load_skill(ctx, session="s1"):
    ctx.hooks["post_tool_call"](
        tool_name="skill_view", args={"name": core.SKILL_ID}, result="", task_id=session
    )


# --- tool recognition ---------------------------------------------------------------


@pytest.mark.parametrize("name,expected", [
    ("mcp__fal__run_model", "run_model"),
    ("mcp_fal_submit_jobs", "submit_jobs"),
    ("mcp__fal__recommend_model", "recommend_model"),
    ("mcp__falcon__run_model", None),
    ("terminal", None),
    ("", None),
])
def test_fal_tool_names(name, expected):
    """A similarly named server or a built-in tool must not be treated as fal."""
    assert core.fal_tool(name) == expected


def test_read_only_fal_tools_are_left_alone():
    """Model search and cost estimates must never prompt or block."""
    ctx = make(lint="always")
    for tool in ("recommend_model", "estimate_cost", "wait_for_jobs", "search_models"):
        assert ctx.hooks["pre_tool_call"](tool_name=f"mcp__fal__{tool}", args={"task": "x"}, task_id="s1") is None


def test_submit_jobs_extracts_every_request():
    """A batch must be checked item by item, not only its first request."""
    args = {"requests": [
        {"index": 0, "endpoint_id": I2V, "input": {"prompt": "a"}},
        {"index": 1, "endpoint_id": R2V, "input": {"prompt": "b"}},
        "garbage",
    ]}
    assert [e for e, _ in core.extract_requests("mcp__fal__submit_jobs", args)] == [I2V, R2V]


# --- lint ---------------------------------------------------------------------------


def test_good_request_passes_lint():
    assert core.lint_video_request(I2V, {"prompt": GOOD_PROMPT, "image_url": "https://x/k.png"}) == []


def test_reference_images_count_as_anchor():
    payload = {"prompt": GOOD_PROMPT, "image_urls": ["https://x/a.png"]}
    assert core.lint_video_request(R2V, payload) == []


def test_missing_keyframe_is_reported():
    """The method's core rule: no video call without an approved frame."""
    problems = core.lint_video_request(I2V, {"prompt": GOOD_PROMPT})
    assert len(problems) == 1 and "first frame or reference image" in problems[0]


def test_empty_reference_list_is_not_an_anchor():
    problems = core.lint_video_request(R2V, {"prompt": GOOD_PROMPT, "image_urls": []})
    assert any("first frame or reference image" in p for p in problems)


def test_text_to_video_is_reported():
    problems = core.lint_video_request(T2V, {"prompt": GOOD_PROMPT})
    assert any("text-to-video" in p for p in problems)


def test_missing_blocks_are_named():
    """The refusal must say which labels are missing so a weak model can repair it."""
    problems = core.lint_video_request(I2V, {"prompt": "a woman smiles, cinematic", "image_url": "u"})
    assert len(problems) == 1
    for label in core.PROMPT_BLOCKS:
        assert label in problems[0]


def test_timed_beats_need_time_ranges():
    prompt = GOOD_PROMPT.replace("0.0-2.0 s:", "First:").replace("2.0-6.0 s:", "Then:")
    problems = core.lint_video_request(I2V, {"prompt": prompt, "image_url": "u"})
    assert len(problems) == 1 and "time ranges" in problems[0]


def test_en_dash_time_ranges_are_accepted():
    """The skill's own template writes ranges with an en dash."""
    prompt = GOOD_PROMPT.replace("0.0-2.0 s", "0.0–2.0 s").replace("2.0-6.0 s", "2.0–6.0 s")
    assert core.lint_video_request(I2V, {"prompt": prompt, "image_url": "u"}) == []


def test_non_video_endpoints_are_never_linted():
    """Image, music and speech calls have no performance prompt to check."""
    for endpoint in ("google/nano-banana-3", "google/nano-banana-3/edit", "elevenlabs/tts/eleven-v4",
                     "fal-ai/some/video-to-audio"):
        assert core.lint_video_request(endpoint, {"prompt": "x"}) == []


# --- pre_tool_call ------------------------------------------------------------------


def test_lint_is_off_until_the_skill_is_loaded():
    """Someone making a quick unrelated clip must not be blocked by a method they never asked for."""
    ctx = make()
    result = ctx.hooks["pre_tool_call"](
        tool_name="mcp__fal__run_model", args={"endpoint_id": T2V, "input": {"prompt": "a cat"}}, task_id="s1")
    assert result["action"] == "approve"


def test_bad_video_request_is_blocked_after_skill_load():
    ctx = make()
    load_skill(ctx)
    result = ctx.hooks["pre_tool_call"](
        tool_name="mcp__fal__run_model", args={"endpoint_id": T2V, "input": {"prompt": "a cat"}}, task_id="s1")
    assert result["action"] == "block"
    assert core.SKILL_ID in result["message"] and "TIMED BEATS" in result["message"]


def test_skill_load_in_one_session_does_not_gate_another():
    ctx = make()
    load_skill(ctx, session="s1")
    result = ctx.hooks["pre_tool_call"](
        tool_name="mcp__fal__run_model", args={"endpoint_id": T2V, "input": {"prompt": "a cat"}}, task_id="s2")
    assert result["action"] == "approve"


def test_one_bad_item_blocks_the_whole_batch():
    ctx = make(lint="always")
    args = {"requests": [
        {"endpoint_id": I2V, "input": {"prompt": GOOD_PROMPT, "image_url": "u"}},
        {"endpoint_id": I2V, "input": {"prompt": "no blocks", "image_url": "u"}},
    ]}
    assert ctx.hooks["pre_tool_call"](tool_name="mcp__fal__submit_jobs", args=args, task_id="s1")["action"] == "block"


def test_good_video_request_asks_for_approval():
    ctx = make(lint="always")
    result = ctx.hooks["pre_tool_call"](
        tool_name="mcp__fal__run_model",
        args={"endpoint_id": I2V, "input": {"prompt": GOOD_PROMPT, "image_url": "u"}}, task_id="s1")
    assert result["action"] == "approve" and I2V in result["message"]


def test_image_generation_asks_for_approval_but_is_not_linted():
    ctx = make(lint="always")
    result = ctx.hooks["pre_tool_call"](
        tool_name="mcp__fal__run_model",
        args={"endpoint_id": "google/nano-banana-3", "input": {"prompt": "portrait"}}, task_id="s1")
    assert result["action"] == "approve"


def test_settings_can_turn_both_gates_off():
    ctx = make(lint="off", approve_spend=False)
    load_skill(ctx)
    assert ctx.hooks["pre_tool_call"](
        tool_name="mcp__fal__run_model", args={"endpoint_id": T2V, "input": {"prompt": "x"}}, task_id="s1") is None


def test_malformed_args_never_raise():
    """Hermes blocks the tool when a pre_tool_call hook raises, so the hook must not."""
    ctx = make(lint="always")
    for args in (None, "text", {"requests": "nope"}, {"input": 3}, {"requests": [None, 1]}):
        ctx.hooks["pre_tool_call"](tool_name="mcp__fal__submit_jobs", args=args, task_id="s1")
        ctx.hooks["pre_tool_call"](tool_name="mcp__fal__run_model", args=args, task_id="s1")


def test_broken_settings_backend_fails_open():
    class Boom(FakeCtx):
        def get_config(self, key, default=None):
            raise RuntimeError("config unreadable")

    ctx = Boom()
    guard.register(ctx)
    result = ctx.hooks["pre_tool_call"](
        tool_name="mcp__fal__run_model", args={"endpoint_id": I2V, "input": {}}, task_id="s1")
    assert result is None or result["action"] == "approve"


# --- post_tool_call -----------------------------------------------------------------


def test_ledger_records_generation_calls_and_counts_them():
    ctx = make()
    args = {"requests": [{"endpoint_id": I2V, "input": {}}, {"endpoint_id": R2V, "input": {}}]}
    ctx.hooks["post_tool_call"](tool_name="mcp__fal__submit_jobs", args=args, result="{}", task_id="s1", duration_ms=12)
    ledger = ctx.state.data["ledger"]
    assert ledger[0]["endpoints"] == [I2V, R2V] and ledger[0]["tool"] == "submit_jobs"
    message = ctx.hooks["pre_tool_call"](
        tool_name="mcp__fal__run_model", args={"endpoint_id": I2V, "input": {}}, task_id="s1")["message"]
    assert "already made this session: 2" in message


def test_refused_call_is_not_recorded_or_counted():
    """Hermes fires post_tool_call for a blocked call; it never reached fal, so it is not spend."""
    ctx = make()
    args = {"endpoint_id": I2V, "input": {"prompt": "no blocks", "image_url": "u"}}
    ctx.hooks["post_tool_call"](
        tool_name="mcp__fal__run_model", args=args, result='{"error": "refused"}', task_id="s1",
        duration_ms=0, status="blocked", error_type="plugin_block")
    assert "ledger" not in ctx.state.data
    message = ctx.hooks["pre_tool_call"](tool_name="mcp__fal__run_model", args=args, task_id="s1")["message"]
    assert "already made this session: 0" in message


def test_lint_refusal_then_real_call_leaves_one_ledger_entry():
    """The sequence the field test hit: a refused request, then the corrected one."""
    ctx = make(lint="always")
    bad = {"endpoint_id": I2V, "input": {"prompt": "no blocks", "image_url": "u"}}
    good = {"endpoint_id": I2V, "input": {"prompt": GOOD_PROMPT, "image_url": "u"}}
    assert ctx.hooks["pre_tool_call"](tool_name="mcp__fal__run_model", args=bad, task_id="s1")["action"] == "block"
    ctx.hooks["post_tool_call"](tool_name="mcp__fal__run_model", args=bad, result="", task_id="s1",
                                duration_ms=0, status="blocked")
    ctx.hooks["post_tool_call"](tool_name="mcp__fal__run_model", args=good, result="{}", task_id="s1",
                                duration_ms=41000, status="ok")
    ledger = ctx.state.data["ledger"]
    assert len(ledger) == 1 and ledger[0]["status"] == "ok" and ledger[0]["duration_ms"] == 41000


def test_errored_call_is_recorded_but_not_counted():
    """A schema error costs nothing, but a timeout may have started a job: keep it visible."""
    ctx = make()
    args = {"endpoint_id": I2V, "input": {}}
    ctx.hooks["post_tool_call"](tool_name="mcp__fal__run_model", args=args, result="boom", task_id="s1",
                                duration_ms=30, status="error")
    assert ctx.state.data["ledger"][0]["status"] == "error"
    message = ctx.hooks["pre_tool_call"](tool_name="mcp__fal__run_model", args=args, task_id="s1")["message"]
    assert "already made this session: 0" in message


def test_refusal_names_only_the_file_that_fixes_it():
    """A missing-label refusal must not send the model to the keyframe reference, and the reverse."""
    labels = core.lint_message([(I2V, core.lint_video_request(I2V, {"prompt": "x", "image_url": "u"}))])
    assert "performance-prompt.md" in labels and "blocking.md" not in labels
    frame = core.lint_message([(I2V, core.lint_video_request(I2V, {"prompt": GOOD_PROMPT}))])
    assert "blocking.md" in frame and "performance-prompt.md" not in frame
    both = core.lint_message([(T2V, core.lint_video_request(T2V, {"prompt": "x"}))])
    assert both.index("performance-prompt.md") < both.index("blocking.md")


# --- budget mode --------------------------------------------------------------------


RUN = "mcp__fal__run_model"
IMG = {"endpoint_id": "google/nano-banana-3", "input": {"prompt": "portrait"}}


def paid(ctx, result="{}", session="s1", args=IMG):
    ctx.hooks["post_tool_call"](tool_name=RUN, args=args, result=result, task_id=session, status="ok")


def test_budget_mode_allows_without_a_prompt_under_the_ceiling():
    """An unattended run cannot answer a prompt; the ceiling the user set is the approval."""
    ctx = make(budget_usd=5)
    assert ctx.hooks["pre_tool_call"](tool_name=RUN, args=IMG, task_id="s1") is None


def test_budget_mode_refuses_once_reported_spend_reaches_the_budget():
    ctx = make(budget_usd=0.30)
    paid(ctx, '{"cost": 0.168}')
    assert ctx.hooks["pre_tool_call"](tool_name=RUN, args=IMG, task_id="s1") is None
    paid(ctx, '{"cost": 0.186}')
    result = ctx.hooks["pre_tool_call"](tool_name=RUN, args=IMG, task_id="s1")
    assert result["action"] == "block" and "US$0.35 of the US$0.30" in result["message"]
    assert ctx.state.data["ledger"][0]["cost_usd"] == 0.168


WAIT = "mcp__fal__wait_for_jobs"
IMG_JOB = {"index": 0, "endpoint_id": "google/nano-banana-3/edit", "request_id": "r1", "status": "completed",
           "has_result": True, "result": {"images": [], "usage": {"cost": 0.076}}}
VID_JOB = {"index": 1, "endpoint_id": I2V, "request_id": "r2", "status": "completed", "has_result": True,
           "result": {"video": {"url": "u"}, "timings": {"inference": 15.9}}}


def waited(ctx, jobs, session="s1"):
    import json
    ctx.hooks["post_tool_call"](tool_name=WAIT, args={"jobs": []}, result=json.dumps({"jobs": jobs}),
                                task_id=session, status="ok")


def test_cost_that_arrives_with_wait_for_jobs_is_counted_once():
    """submit_jobs returns handles only; fal reports the cost with the finished result,
    and the same finished job can be read again."""
    ctx = make(budget_usd=0.10)
    batch = {"requests": [dict(IMG)]}
    ctx.hooks["post_tool_call"](tool_name="mcp__fal__submit_jobs", args=batch, result='{"jobs": []}',
                                task_id="s1", status="ok")
    assert ctx.hooks["pre_tool_call"](tool_name=RUN, args=IMG, task_id="s1") is None
    waited(ctx, [IMG_JOB]); waited(ctx, [IMG_JOB])
    assert ctx.hooks["pre_tool_call"](tool_name=RUN, args=IMG, task_id="s1") is None      # 0.076 < 0.10
    waited(ctx, [dict(IMG_JOB, request_id="r9")])
    result = ctx.hooks["pre_tool_call"](tool_name=RUN, args=IMG, task_id="s1")
    assert result["action"] == "block" and "US$0.15 of the US$0.10" in result["message"]
    settled = [e for e in ctx.state.data["ledger"] if e["status"] == "settled"]
    assert len(settled) == 2 and settled[0]["cost_usd"] == 0.076


def test_job_still_running_is_not_settled():
    ctx = make(budget_usd=0.05, unpriced_call_usd=1)
    waited(ctx, [dict(VID_JOB, status="pending", has_result=False, result=None)])
    assert ctx.hooks["pre_tool_call"](tool_name=RUN, args=IMG, task_id="s1") is None


def test_unpriced_result_counts_the_flat_figure():
    """The video result in the field test named no cost; without a flat figure a film's
    most expensive calls would never move the dollar budget."""
    ctx = make(budget_usd=2, unpriced_call_usd=1.2)
    waited(ctx, [VID_JOB])
    assert ctx.hooks["pre_tool_call"](tool_name=RUN, args=IMG, task_id="s1") is None      # 1.20 < 2
    waited(ctx, [dict(VID_JOB, request_id="r3")])
    result = ctx.hooks["pre_tool_call"](tool_name=RUN, args=IMG, task_id="s1")
    assert result["action"] == "block" and "US$2.40 of the US$2.00" in result["message"]


def test_run_model_still_processing_is_settled_later_not_twice():
    ctx = make(budget_usd=0.05)
    ctx.hooks["post_tool_call"](tool_name=RUN, args=IMG, result='{"status": "processing", "request_id": "r1"}',
                                task_id="s1", status="ok")
    assert ctx.hooks["pre_tool_call"](tool_name=RUN, args=IMG, task_id="s1") is None
    waited(ctx, [IMG_JOB])
    assert ctx.hooks["pre_tool_call"](tool_name=RUN, args=IMG, task_id="s1")["action"] == "block"


def test_budget_without_readable_cost_still_stops_at_the_call_cap():
    """If fal's result names no cost the dollar figure never moves, so a call cap must apply."""
    ctx = make(budget_usd=5)
    for _ in range(core.DEFAULT_CALL_CAP):
        paid(ctx, '{"images": []}')
    result = ctx.hooks["pre_tool_call"](tool_name=RUN, args=IMG, task_id="s1")
    assert result["action"] == "block" and "limit is 40" in result["message"]


def test_call_cap_counts_a_batch_before_it_is_sent():
    ctx = make(max_paid_calls=3)
    paid(ctx); paid(ctx)
    batch = {"requests": [dict(IMG), dict(IMG)]}
    assert ctx.hooks["pre_tool_call"](tool_name="mcp__fal__submit_jobs", args=batch, task_id="s1")["action"] == "block"
    assert ctx.hooks["pre_tool_call"](tool_name=RUN, args=IMG, task_id="s1") is None


def test_budget_is_per_session():
    ctx = make(max_paid_calls=1)
    paid(ctx, session="s1")
    assert ctx.hooks["pre_tool_call"](tool_name=RUN, args=IMG, task_id="s1")["action"] == "block"
    assert ctx.hooks["pre_tool_call"](tool_name=RUN, args=IMG, task_id="s2") is None


def test_budget_mode_still_lints_video_requests():
    """A ceiling replaces the spend prompt, never the method check."""
    ctx = make(budget_usd=5, lint="always")
    bad = {"endpoint_id": I2V, "input": {"prompt": "no blocks", "image_url": "u"}}
    result = ctx.hooks["pre_tool_call"](tool_name=RUN, args=bad, task_id="s1")
    assert result["action"] == "block" and "block labels" in result["message"]


def test_budget_off_keeps_the_approval_prompt():
    ctx = make(budget_usd=0, max_paid_calls=0)
    assert ctx.hooks["pre_tool_call"](tool_name=RUN, args=IMG, task_id="s1")["action"] == "approve"


@pytest.mark.parametrize("result,expected", [
    ('{"cost": 0.168}', 0.168),
    ('{"total_cost": 0.5, "jobs": [{"cost": 0.2}, {"cost": 0.3}]}', 0.5),
    ('{"jobs": [{"cost": 0.2}, {"billed_cost": "0.3"}]}', 0.5),
    ({"result": {"cost_usd": "$0.07"}}, 0.07),
    ('{"images": [{"url": "u"}], "cost": true}', None),
    ("not json", None),
    ("", None),
])
def test_parse_cost(result, expected):
    got = core.parse_cost(result)
    assert got == expected or (got is not None and abs(got - expected) < 1e-9)


def test_one_shot_skill_load_turns_the_lint_on():
    ctx = make()
    ctx.hooks["post_tool_call"](tool_name="skill_view", args={"name": core.ONE_SHOT_SKILL_ID}, result="", task_id="s1")
    result = ctx.hooks["pre_tool_call"](
        tool_name=RUN, args={"endpoint_id": T2V, "input": {"prompt": "a cat"}}, task_id="s1")
    assert result["action"] == "block"


def test_ledger_holds_no_prompts_or_urls():
    """Prompts and media URLs can be private; the ledger keeps endpoints only."""
    ctx = make()
    args = {"endpoint_id": I2V, "input": {"prompt": "SECRET STORY", "image_url": "https://private/x.png"}}
    ctx.hooks["post_tool_call"](tool_name="mcp__fal__run_model", args=args, result="https://out", task_id="s1")
    assert "SECRET" not in repr(ctx.state.data) and "private" not in repr(ctx.state.data)


def test_ledger_is_capped():
    ctx = make()
    for _ in range(guard._LEDGER_MAX + 25):
        ctx.hooks["post_tool_call"](
            tool_name="mcp__fal__run_model", args={"endpoint_id": I2V, "input": {}}, result="", task_id="s1")
    assert len(ctx.state.data["ledger"]) == guard._LEDGER_MAX


# --- pre_llm_call -------------------------------------------------------------------


@pytest.mark.parametrize("message", [
    "make me an AI short film about two rival violinists",
    "I need consistent characters for my animated series",
    "turn this storyboard into video",
])
def test_nudge_fires_for_story_projects(message):
    ctx = make()
    result = ctx.hooks["pre_llm_call"](session_id="s1", user_message=message)
    assert core.SKILL_ID in result["context"]


@pytest.mark.parametrize("message", [
    "fix the failing unit test in parser.py",
    "generate a 5 second clip of waves",
    "summarise this video transcript",
])
def test_nudge_stays_quiet_for_unrelated_requests(message):
    ctx = make()
    assert ctx.hooks["pre_llm_call"](session_id="s1", user_message=message) is None


def test_nudge_fires_once_per_session_and_not_after_skill_load():
    ctx = make()
    first = ctx.hooks["pre_llm_call"](session_id="s1", user_message="an AI short film please")
    second = ctx.hooks["pre_llm_call"](session_id="s1", user_message="an AI short film please")
    assert first and second is None
    load_skill(ctx, session="s2")
    assert ctx.hooks["pre_llm_call"](session_id="s2", user_message="an AI short film please") is None


def test_nudge_can_be_disabled():
    ctx = make(nudge=False)
    assert ctx.hooks["pre_llm_call"](session_id="s1", user_message="an AI short film please") is None


# --- H3 field format -------------------------------------------------------

H3_EP = "minimax/h3-max/reference-to-video"
H3_PROMPT = (
    "integrated_multimodal_description: [Shot 1] She lifts the phone. At 00:01.000, "
    "(S1) says quietly <d>[English] I got the part.</d>\n"
    "overall_soundscape: Her one line. City hum.\n"
    "non_diegetic_music: N/A"
)


def test_h3_field_prompt_passes_without_the_four_blocks():
    assert core.lint_video_request(H3_EP, {"prompt": H3_PROMPT, "image_url": "https://x/k.png"}) == []


def test_h3_field_prompt_needs_both_sound_fields():
    prompt = H3_PROMPT.replace("non_diegetic_music: N/A", "")
    problems = core.lint_video_request(H3_EP, {"prompt": prompt, "image_url": "https://x/k.png"})
    assert len(problems) == 1 and "non_diegetic_music:" in problems[0]


def test_h3_field_prompt_refuses_time_ranges():
    prompt = H3_PROMPT.replace("At 00:01.000,", "1.0-3.0 s:")
    problems = core.lint_video_request(H3_EP, {"prompt": prompt, "image_url": "https://x/k.png"})
    assert any("single time points" in p for p in problems)


def test_h3_field_prompt_still_needs_a_frame():
    problems = core.lint_video_request(H3_EP, {"prompt": H3_PROMPT})
    assert len(problems) == 1 and "first frame" in problems[0]


def test_field_format_on_another_model_is_checked_as_four_blocks():
    problems = core.lint_video_request(
        "bytedance/seedance-2.5/image-to-video", {"prompt": H3_PROMPT, "image_url": "https://x/k.png"})
    assert any("block labels" in p for p in problems)


def test_h3_lint_message_points_at_the_prompt_reference():
    text = core.lint_message([(H3_EP, core.lint_h3_fields("integrated_multimodal_description: x"))])
    assert "performance-prompt.md" in text and "blocking.md" not in text
