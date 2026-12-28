"""Structural and hygiene checks for the map-story-explainer skill.

Pure stdlib + pytest; no Remotion, ffmpeg, edge-tts or numpy needed.
"""
import json
import re
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
SCRIPTS = SKILL_DIR / "scripts"

EXPECTED_SCRIPTS = {
    "make_narration.py",
    "pad_narration.py",
    "make_music.py",
    "bed_probe.py",
    "caption_check.py",
    "words_dump.py",
    "qa.py",
    "loudnorm_master.py",
}


def _skill_text() -> str:
    return (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")


def _frontmatter(text: str) -> dict:
    """Minimal YAML frontmatter reader for flat keys + one nested `metadata:` map."""
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.S)
    assert m, "SKILL.md must start with YAML frontmatter"
    data, current = {}, None
    for raw in m.group(1).splitlines():
        if not raw.strip():
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        line = raw.strip()
        if indent == 0:
            key, _, rest = line.partition(":")
            current = key.strip()
            data[current] = rest.strip()
        elif current == "metadata":
            key, _, rest = line.partition(":")
            data.setdefault("metadata", {})
            if isinstance(data["metadata"], str):
                data["metadata"] = {}
            data["metadata"][key.strip()] = rest.strip()
        else:
            # folded / plain multi-line scalar continuation
            data[current] = (data.get(current, "") + " " + line).strip()
    return data


def test_required_files_exist():
    for name in ("SKILL.md", "README.md", "LICENSE", "package.json", "remotion.config.ts"):
        assert (SKILL_DIR / name).is_file(), f"missing {name}"
    assert "MIT License" in (SKILL_DIR / "LICENSE").read_text(encoding="utf-8")


def test_frontmatter_follows_collection_conventions():
    text = _skill_text()
    fm = _frontmatter(text)
    assert fm["name"] == SKILL_DIR.name
    assert fm["license"] == "MIT"
    # description may be the `>` folded marker; the real text lives in the body
    body = text.split("---", 2)[2]
    desc_start = text.find("description:")
    desc_block = text[desc_start:text.find("\nlicense:", desc_start)]
    words = " ".join(
        l.strip() for l in desc_block.splitlines()[1:] if l.strip() not in (">", "|", ">-", "|-", "")
    )
    assert 80 <= len(words) <= 1024, f"description length {len(words)} outside 80..1024"
    assert words, "description must not be empty"
    assert "Use when" in words
    meta = fm["metadata"]
    assert meta.get("version")
    assert meta.get("author")
    assert "platforms" in meta and "linux" in meta["platforms"]
    assert "tags" in meta
    assert "related_skills" in meta
    assert body.lstrip().startswith("# ")


def test_all_scripts_present_and_compile():
    names = {p.name for p in SCRIPTS.glob("*.py")}
    assert names == EXPECTED_SCRIPTS, f"scripts mismatch: {sorted(names ^ EXPECTED_SCRIPTS)}"
    for p in sorted(SCRIPTS.glob("*.py")):
        src = p.read_text(encoding="utf-8")
        compile(src, str(p), "exec")  # raises SyntaxError on bad files


def test_every_script_is_documented():
    skill = _skill_text()
    readme = (SKILL_DIR / "README.md").read_text(encoding="utf-8")
    for name in sorted(EXPECTED_SCRIPTS):
        assert name in skill, f"{name} not mentioned in SKILL.md"
        assert name in readme, f"{name} not mentioned in README.md"


def test_no_local_paths_or_story_slug_hardcoded():
    banned = ("c:\\users\\", "c:/users/", "onedrive", "desktop\\", "desktop/")
    for p in [SCRIPTS / n for n in EXPECTED_SCRIPTS] + [SKILL_DIR / "package.json"]:
        low = p.read_text(encoding="utf-8").lower()
        for b in banned:
            assert b not in low, f"{p.name} contains hardcoded local path fragment {b!r}"
    # default arguments should not point at one particular story's output name
    for name in ("qa.py", "loudnorm_master.py"):
        src = (SCRIPTS / name).read_text(encoding="utf-8")
        assert "valdivia-tsunami-1960" not in src.lower(), f"{name} default output is story-specific"


def test_no_secrets_or_binary_blobs():
    for p in SKILL_DIR.rglob("*"):
        if p.is_file():
            assert p.stat().st_size < 200_000, f"{p.relative_to(SKILL_DIR)} is unexpectedly large"
    for p in [SKILL_DIR / "SKILL.md", SKILL_DIR / "README.md", *SCRIPTS.glob("*.py")]:
        text = p.read_text(encoding="utf-8")
        assert not re.search(r"gh[pousr]_[A-Za-z0-9]{20,}", text), f"possible GitHub token in {p.name}"
        assert not re.search(r"sk-[A-Za-z0-9]{20,}", text), f"possible API key in {p.name}"


def test_package_json_is_a_remotion_manifest():
    pkg = json.loads((SKILL_DIR / "package.json").read_text(encoding="utf-8"))
    deps = pkg["dependencies"]
    assert deps["remotion"] == "4.0.551"
    assert deps["@remotion/cli"] == "4.0.551"
    for dep in ("react", "react-dom", "d3-geo", "topojson-client", "world-atlas", "typescript"):
        assert dep in deps, f"missing dependency {dep}"
    assert {"studio", "still", "render"} <= set(pkg["scripts"])
    assert "remotion render" in pkg["scripts"]["render"]
    assert "--crf=18" in pkg["scripts"]["render"]


def test_remotion_config_sets_jpeg_and_overwrite():
    cfg = (SKILL_DIR / "remotion.config.ts").read_text(encoding="utf-8")
    assert "Config.setVideoImageFormat('jpeg')" in cfg
    assert "Config.setOverwriteOutput(true)" in cfg


def test_workflow_covers_the_hard_won_lessons():
    """Guards against silently dropping the fixes documented in the skill."""
    skill = _skill_text()
    for needle in ("WordBoundary", "adelay=", "Easing.bezier", "loudnorm", "cubic-bezier(.82"):
        assert needle in skill, f"SKILL.md lost key guidance: {needle!r}"
    narr = (SCRIPTS / "make_narration.py").read_text(encoding="utf-8")
    assert 'boundary="WordBoundary"' in narr
    assert "adelay=" in narr, "make_narration.py must bake the scene lead into the wav"
    master = (SCRIPTS / "loudnorm_master.py").read_text(encoding="utf-8")
    assert "linear=true" in master and "-c:v" in master
