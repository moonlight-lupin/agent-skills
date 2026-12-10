"""Pure decision logic for the animation-studio guard hooks.

Nothing here imports Hermes, so it can be tested with plain pytest. ``__init__.py``
wires these functions to the hook surface.
"""

from __future__ import annotations

import re
from typing import Any, Iterable, Mapping

SKILL_ID = "animation-studio:story-film"

# The four block labels the story-film skill's performance prompt uses, in order.
PROMPT_BLOCKS = (
    "CHARACTER AND EMOTIONAL CONTROL",
    "PERFORMANCE RULES",
    "CONTINUITY",
    "TIMED BEATS",
)

# fal MCP tools that start a generation. Everything else on the server only reads.
SPEND_TOOLS = frozenset({"run_model", "submit_jobs"})

_FAL_TOOL_RE = re.compile(r"^mcp_+fal_+(?P<tool>[a-z0-9_]+)$", re.IGNORECASE)
_VIDEO_ENDPOINT_RE = re.compile(r"(?:text|image|reference|first-last-frame)-to-video|/(?:t2v|i2v)\b", re.IGNORECASE)
_TEXT_ONLY_VIDEO_RE = re.compile(r"text-to-video|/t2v\b", re.IGNORECASE)
_TIMED_BEAT_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:s|sec)?\s*[-–—]\s*\d+(?:\.\d+)?\s*(?:s|sec)\b", re.IGNORECASE)
_VISUAL_KEY_RE = re.compile(r"(?:image|video|frame).*(?:url|urls)$|^reference_conditions$", re.IGNORECASE)

_INTENT_RE = re.compile(
    r"\b(?:"
    r"short film|ai (?:film|series|movie|short)|story ?video|animated (?:short|series|film)|"
    r"animation (?:series|short|project)|storyboard|shot list|character (?:sheet|bible|reference)|"
    r"consistent characters?|same (?:face|character) across|dialogue scene|"
    r"blender (?:graybox|blocking|white model)|white model"
    r")\b",
    re.IGNORECASE,
)

NUDGE_TEXT = (
    "[animation-studio] This looks like a narrative video project. Before planning or "
    f"generating anything, load the production method with skill_view(\"{SKILL_ID}\") and "
    "follow its stages in order. Do not call a video model until the character references "
    "and the shot's keyframe have been approved."
)


def fal_tool(tool_name: str) -> str | None:
    """Return the bare fal tool name for a Hermes MCP tool name, else ``None``."""

    match = _FAL_TOOL_RE.match(tool_name or "")
    return match.group("tool").lower() if match else None


def is_spend_tool(tool_name: str) -> bool:
    return fal_tool(tool_name) in SPEND_TOOLS


def extract_requests(tool_name: str, args: Mapping[str, Any] | None) -> list[tuple[str, Mapping[str, Any]]]:
    """Return ``(endpoint_id, input)`` for each generation a spend-tool call would start."""

    if not is_spend_tool(tool_name) or not isinstance(args, Mapping):
        return []
    raw: Iterable[Any]
    if fal_tool(tool_name) == "submit_jobs":
        requests = args.get("requests")
        raw = requests if isinstance(requests, list) else []
    else:
        raw = [args]
    out: list[tuple[str, Mapping[str, Any]]] = []
    for item in raw:
        if not isinstance(item, Mapping):
            continue
        endpoint = item.get("endpoint_id") or item.get("endpoint") or item.get("model") or ""
        payload = item.get("input")
        out.append((str(endpoint), payload if isinstance(payload, Mapping) else {}))
    return out


def is_video_endpoint(endpoint_id: str) -> bool:
    return bool(_VIDEO_ENDPOINT_RE.search(endpoint_id or ""))


def has_visual_anchor(payload: Mapping[str, Any]) -> bool:
    """True when the request carries a first frame or at least one reference image or video."""

    return any(_VISUAL_KEY_RE.search(str(key)) and bool(value) for key, value in payload.items())


def lint_video_request(endpoint_id: str, payload: Mapping[str, Any]) -> list[str]:
    """Return the reasons a video request breaks the story-film method (empty when it is fine)."""

    if not is_video_endpoint(endpoint_id):
        return []
    problems: list[str] = []
    if _TEXT_ONLY_VIDEO_RE.search(endpoint_id):
        problems.append(
            "it uses a text-to-video endpoint, so the model would invent the faces and the frame; "
            "use an image-to-video or reference-to-video endpoint with the approved keyframe"
        )
    elif not has_visual_anchor(payload):
        problems.append(
            "it has no first frame or reference image; pass the approved keyframe and the "
            "character references"
        )
    prompt = str(payload.get("prompt") or "")
    upper = prompt.upper()
    missing = [label for label in PROMPT_BLOCKS if label not in upper]
    if missing:
        problems.append("the prompt is missing these block labels: " + ", ".join(missing))
    elif not _TIMED_BEAT_RE.search(prompt):
        problems.append(
            "the TIMED BEATS block has no time ranges; write each beat as a range such as "
            "\"0.0-1.5 s: ...\""
        )
    return problems


def lint_message(findings: list[tuple[str, list[str]]]) -> str:
    """Build the refusal text the model reads. *findings* is ``[(endpoint_id, problems)]``."""

    lines = ["animation-studio refused this video request:"]
    prompt_problem = frame_problem = False
    for endpoint, problems in findings:
        for problem in problems:
            lines.append(f"- {endpoint}: {problem}.")
            if "block labels" in problem or "time ranges" in problem:
                prompt_problem = True
            else:
                frame_problem = True
    files = []
    if prompt_problem:
        files.append("references/performance-prompt.md for the four-block prompt")
    if frame_problem:
        files.append("references/blocking.md for the keyframe")
    lines.append(
        f"Fix the request as described in skill_view(\"{SKILL_ID}\") "
        f"({'; '.join(files)}), then call the tool again. "
        "Do not reword the request to get around this check."
    )
    return "\n".join(lines)


def call_outcome(status: Any) -> str:
    """Map the ``status`` Hermes gives ``post_tool_call`` to ``blocked``, ``error`` or ``ok``.

    A missing or unknown status counts as ``ok``, so the ledger still works on a
    Hermes version that does not pass one.
    """

    text = str(status).strip().lower() if status is not None else ""
    if text in {"blocked", "denied", "cancelled", "canceled"}:
        return "blocked"
    if text in {"error", "failed", "timeout"}:
        return "error"
    return "ok"


def spend_message(requests: list[tuple[str, Mapping[str, Any]]], prior_calls: int) -> str:
    counts: dict[str, int] = {}
    for endpoint, _ in requests:
        counts[endpoint or "unknown endpoint"] = counts.get(endpoint or "unknown endpoint", 0) + 1
    listed = ", ".join(f"{name} x{n}" if n > 1 else name for name, n in counts.items())
    total = len(requests)
    noun = "generation" if total == 1 else "generations"
    return (
        f"fal.ai paid call: {total} {noun} ({listed}). "
        f"Generation calls already made this session: {prior_calls}."
    )


def wants_nudge(user_message: str) -> bool:
    return bool(_INTENT_RE.search(user_message or ""))


def loads_skill(tool_name: str, args: Mapping[str, Any] | None) -> bool:
    """True when a tool call loads the story-film skill."""

    if "skill" not in (tool_name or "").lower() or not isinstance(args, Mapping):
        return False
    return any(isinstance(value, str) and SKILL_ID in value for value in args.values())


def normalise_lint_mode(value: Any) -> str:
    text = str(value).strip().lower() if value is not None else "skill"
    if text in {"always", "skill", "off"}:
        return text
    if text in {"false", "0", "no", "none"}:
        return "off"
    if text in {"true", "1", "yes"}:
        return "always"
    return "skill"
