"""Structure tests for the animation-studio package.

They check the things Hermes checks when it loads the two halves, so a broken
manifest fails in CI instead of at install time. Pure stdlib plus PyYAML-free parsing.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KIT = ROOT / "kit"
GUARD = ROOT / "guard"
BLENDER = ROOT / "blender"
SKILL = KIT / "skills" / "story-film"
ONE_SHOT = KIT / "skills" / "one-shot-film"

PLUGIN_SCHEMA = "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
MCP_SCHEMA = "https://agent-plugins.org/schemas/1.0.0/mcp.schema.json"
NAME_RE = re.compile(r"^(?!.*(?:--|\.\.))[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?$")


def _json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _frontmatter(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\n"), "SKILL.md must start with YAML frontmatter"
    return text[4:text.index("\n---", 4)]


def test_the_two_halves_cannot_be_confused_by_the_loader():
    """Hermes treats a directory with plugin.yaml as native and ignores its mcp.json,
    so the MCP half must be plugin.json only and the hook half plugin.yaml only."""
    assert (KIT / "plugin.json").is_file() and not (KIT / "plugin.yaml").exists()
    assert (GUARD / "plugin.yaml").is_file() and not (GUARD / "plugin.json").exists()
    assert not (ROOT / "plugin.yaml").exists() and not (ROOT / "plugin.json").exists()


def test_plugin_json_is_a_v1_manifest():
    manifest = _json(KIT / "plugin.json")
    assert manifest["$schema"] == PLUGIN_SCHEMA
    assert manifest["name"] == "animation-studio" and NAME_RE.fullmatch(manifest["name"])
    allowed = {"$schema", "name", "version", "description", "author", "homepage", "repository",
               "license", "keywords", "extensions"}
    assert set(manifest) <= allowed


def test_kit_does_not_carry_the_blender_server():
    """Hermes starts a package's stdio servers when the package is enabled, whether or not the
    app is installed, and refuses to install a package whose app is missing. So the kit, which
    everyone needs, must hold fal only; Blender lives in its own opt-in package."""
    config = _json(KIT / "mcp.json")
    assert set(config) == {"$schema", "mcpServers"} and config["$schema"] == MCP_SCHEMA
    assert config["mcpServers"] == {"fal": {"type": "streamable-http", "url": "https://mcp.fal.ai/mcp-relay"}}
    assert "requires" not in json.dumps(_json(KIT / "plugin.json"))


def test_blender_package_is_a_separate_v1_package():
    manifest = _json(BLENDER / "plugin.json")
    assert manifest["$schema"] == PLUGIN_SCHEMA and manifest["name"] == "animation-studio-blender"
    assert not (BLENDER / "plugin.yaml").exists()
    config = _json(BLENDER / "mcp.json")
    assert config["$schema"] == MCP_SCHEMA and set(config["mcpServers"]) == {"blender"}
    blender = config["mcpServers"]["blender"]
    assert blender["type"] == "stdio" and set(blender) <= {"type", "command", "args", "env", "cwd"}
    assert not any(ch.isspace() or ch in "/\\" for ch in blender["command"])


def test_no_credentials_in_package_files():
    """mcp.json env and headers are plain package data, never a place for keys."""
    for path in (KIT / "mcp.json", KIT / "plugin.json", BLENDER / "mcp.json", BLENDER / "plugin.json"):
        text = path.read_text(encoding="utf-8")
        assert "headers" not in text
        assert not re.search(r"(?i)(api[_-]?key|token|secret|bearer)\s*[\"':=]", text)


def test_server_declarations_match_mcp_servers():
    """A declaration for a server that mcp.json does not define makes the package fail to load."""
    for half in (KIT, BLENDER):
        declared = _json(half / "plugin.json")["extensions"]["com.nousresearch.hermes"]["servers"]
        assert set(declared) <= set(_json(half / "mcp.json")["mcpServers"])


def test_blender_is_gated_and_untrusted():
    """Blender's MCP server runs arbitrary Python in the user's Blender: each call must ask,
    and the tools must not be offered on a machine without Blender."""
    blender = _json(BLENDER / "plugin.json")["extensions"]["com.nousresearch.hermes"]["servers"]["blender"]
    assert blender["trust"] == "untrusted"
    assert blender["requires"] == {"app": True}
    assert set(blender["app"]) == {"win32", "darwin", "linux"}


def test_skill_frontmatter_meets_agent_skills_rules():
    fm = _frontmatter(SKILL / "SKILL.md")
    assert re.search(r"^name: story-film$", fm, re.M), "skill name must equal its directory name"
    description = re.search(r"^description: >-\n((?:  .*\n?)+)", fm, re.M).group(1)
    folded = " ".join(line.strip() for line in description.splitlines())
    assert 1 <= len(folded) <= 1024
    metadata = re.search(r"^metadata:\n((?:  .*\n?)+)", fm, re.M).group(1)
    for line in metadata.splitlines():
        value = line.split(":", 1)[1].strip()
        assert not value.startswith(("[", "{")), "portable skill metadata values must be strings"


def test_one_shot_skill_frontmatter_and_references():
    """It borrows story-film's reference files, so every one it names must exist there."""
    fm = _frontmatter(ONE_SHOT / "SKILL.md")
    assert re.search(r"^name: one-shot-film$", fm, re.M)
    description = re.search(r"^description: >-\n((?:  .*\n?)+)", fm, re.M).group(1)
    assert 1 <= len(" ".join(line.strip() for line in description.splitlines())) <= 1024
    text = (ONE_SHOT / "SKILL.md").read_text(encoding="utf-8")
    assert 'skill_view("animation-studio:story-film")' in text
    for name in set(re.findall(r"references/([a-z-]+\.md)", text)):
        assert (SKILL / "references" / name).is_file(), name
    assert f'version: "{_json(KIT / "plugin.json")["version"]}"' in fm


def test_guard_settings_cover_budget_mode():
    manifest = (GUARD / "plugin.yaml").read_text(encoding="utf-8")
    for key in ("budget_usd", "max_paid_calls", "unpriced_call_usd"):
        assert re.search(rf"^  {key}:$", manifest, re.M), key


def test_every_reference_the_skill_names_exists():
    text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    named = set(re.findall(r"references/([a-z-]+\.md)", text))
    assert named, "SKILL.md should point at its reference files"
    for name in named:
        assert (SKILL / "references" / name).is_file(), name


def test_skill_and_guard_agree_on_the_prompt_blocks():
    """The guard refuses prompts without these labels, so the skill must teach exactly them."""
    core = (GUARD / "core.py").read_text(encoding="utf-8")
    labels = re.findall(r'^    "([A-Z ]+)",$', core, re.M)
    assert labels == ["CHARACTER AND EMOTIONAL CONTROL", "PERFORMANCE RULES", "CONTINUITY", "TIMED BEATS"]
    template = (SKILL / "references" / "performance-prompt.md").read_text(encoding="utf-8")
    for label in labels:
        assert f"\n{label}" in template, label


def test_all_parts_share_one_version():
    version = _json(KIT / "plugin.json")["version"]
    assert _json(BLENDER / "plugin.json")["version"] == version
    assert f"version: {version}\n" in (GUARD / "plugin.yaml").read_text(encoding="utf-8")
    assert f'version: "{version}"' in _frontmatter(SKILL / "SKILL.md")


def test_guard_names_the_skill_the_kit_ships():
    core = (GUARD / "core.py").read_text(encoding="utf-8")
    assert 'SKILL_ID = "animation-studio:story-film"' in core


def test_guard_manifest_declares_the_hooks_it_registers():
    manifest = (GUARD / "plugin.yaml").read_text(encoding="utf-8")
    declared = set(re.findall(r"^  - (\w+)$", manifest.split("provides_hooks:")[1].split("requires_plugins:")[0], re.M))
    registered = set(re.findall(r'register_hook\("(\w+)"', (GUARD / "__init__.py").read_text(encoding="utf-8")))
    assert declared == registered == {"pre_llm_call", "pre_tool_call", "post_tool_call"}
