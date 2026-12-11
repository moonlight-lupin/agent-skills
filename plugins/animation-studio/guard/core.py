"""Pure decision logic for the animation-studio guard hooks.

Nothing here imports Hermes, so it can be tested with plain pytest. ``__init__.py``
wires these functions to the hook surface.
"""

from __future__ import annotations

import json
import re
from typing import Any, Iterable, Mapping

SKILL_ID = "animation-studio:story-film"
ONE_SHOT_SKILL_ID = "animation-studio:one-shot-film"
SKILL_IDS = (SKILL_ID, ONE_SHOT_SKILL_ID)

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
_H3_ENDPOINT_RE = re.compile(r"(?:^|/)h3(?:-[a-z0-9]+)?/", re.IGNORECASE)
H3_HEAD_FIELD = "integrated_multimodal_description:"
H3_SOUND_FIELDS = ("overall_soundscape:", "non_diegetic_music:")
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
    "and the shot's keyframe have been approved. If the user wants the whole film made in "
    f"one run with questions only about the look, load skill_view(\"{ONE_SHOT_SKILL_ID}\") instead."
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
    if uses_h3_fields(endpoint_id, prompt):
        problems.extend(lint_h3_fields(prompt))
        return problems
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


def uses_h3_fields(endpoint_id: str, prompt: str) -> bool:
    """True when a MiniMax H3 route is given the vendor's field format instead of the four blocks."""

    return bool(_H3_ENDPOINT_RE.search(endpoint_id)) and H3_HEAD_FIELD in prompt.lower()


def lint_h3_fields(prompt: str) -> list[str]:
    """Check a prompt written in the H3 field format (see performance-prompt.md)."""

    problems: list[str] = []
    lower = prompt.lower()
    missing = [field for field in H3_SOUND_FIELDS if field not in lower]
    if missing:
        problems.append(
            "the H3 field prompt is missing these sound fields: " + ", ".join(missing)
            + "; fill both (write N/A for no music), because an empty sound field invites extra voices"
        )
    if _TIMED_BEAT_RE.search(prompt):
        problems.append(
            "the H3 field prompt uses a time range; write single time points such as "
            "\"At 00:03.500\" instead"
        )
    return problems


def lint_message(findings: list[tuple[str, list[str]]]) -> str:
    """Build the refusal text the model reads. *findings* is ``[(endpoint_id, problems)]``."""

    lines = ["animation-studio refused this video request:"]
    prompt_problem = frame_problem = False
    for endpoint, problems in findings:
        for problem in problems:
            lines.append(f"- {endpoint}: {problem}.")
            if any(k in problem for k in ("block labels", "time ranges", "H3 field prompt")):
                prompt_problem = True
            else:
                frame_problem = True
    files = []
    if prompt_problem:
        files.append("references/performance-prompt.md for the prompt format")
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


_COST_KEYS = frozenset({"cost", "cost_usd", "total_cost", "total_cost_usd", "billed_cost",
                        "billed_amount", "charged_amount"})
DEFAULT_CALL_CAP = 40


def _number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip().lstrip("$").replace("US$", ""))
        except ValueError:
            return None
    return None


def parse_cost(result: Any) -> float | None:
    """Best-effort read of the cost a fal tool result reports, in US dollars.

    Returns ``None`` when the result names no cost. A ``total*`` field wins over
    per-item fields so a batch is not counted twice.
    """

    if isinstance(result, str):
        try:
            result = json.loads(result)
        except ValueError:
            return None
    totals: list[float] = []
    items: list[float] = []

    def walk(node: Any, depth: int) -> None:
        if depth > 8:
            return
        if isinstance(node, Mapping):
            for key, value in node.items():
                name = str(key).lower()
                amount = _number(value) if name in _COST_KEYS else None
                if amount is not None and 0 <= amount < 10_000:
                    (totals if name.startswith("total") else items).append(amount)
                else:
                    walk(value, depth + 1)
        elif isinstance(node, list):
            for value in node:
                walk(value, depth + 1)

    walk(result, 0)
    if totals:
        return max(totals)
    return sum(items) if items else None


def settlements(tool_name: str, result: Any) -> list[tuple[str | None, str, float | None]]:
    """Jobs whose outcome a fal tool result makes known: ``[(request_id, endpoint_id, cost)]``.

    fal reports cost with the finished result, not at submission: ``submit_jobs`` returns
    handles only, ``run_model`` may return ``processing``, and the figure arrives with a
    later ``wait_for_jobs``. Some results (video, at the time of writing) name no cost at
    all: those come back with ``cost`` ``None`` so the caller can apply a flat figure.
    """

    tool = fal_tool(tool_name)
    if tool not in {"run_model", "wait_for_jobs"}:
        return []
    data = result
    if isinstance(result, str):
        try:
            data = json.loads(result)
        except ValueError:
            data = None
    if tool == "run_model":
        if not isinstance(data, Mapping):
            return [(None, "", None)]
        if str(data.get("status", "")).lower() in {"processing", "pending", "submitted", "in_queue", "in_progress"}:
            return []
        rid = data.get("request_id")
        return [(str(rid) if rid else None, str(data.get("endpoint_id") or ""), parse_cost(data))]
    out: list[tuple[str | None, str, float | None]] = []
    jobs = data.get("jobs") if isinstance(data, Mapping) else None
    for job in jobs if isinstance(jobs, list) else []:
        if not isinstance(job, Mapping):
            continue
        if str(job.get("status", "")).lower() != "completed" and not job.get("has_result"):
            continue
        rid = job.get("request_id")
        out.append((str(rid) if rid else None, str(job.get("endpoint_id") or ""), parse_cost(job.get("result"))))
    return out


def budget_limits(budget_usd: Any, max_paid_calls: Any) -> tuple[float, int] | None:
    """Return ``(budget, call cap)`` when budget mode is on, else ``None``.

    Budget mode is on when either setting is positive. A dollar budget with no call cap
    gets ``DEFAULT_CALL_CAP``, because the dollar figure depends on fal reporting a cost.
    """

    budget = _number(budget_usd) or 0.0
    calls = _number(max_paid_calls) or 0.0
    if budget <= 0 and calls <= 0:
        return None
    return max(budget, 0.0), int(calls) if calls > 0 else DEFAULT_CALL_CAP


def budget_block(limits: tuple[float, int], spent: float, calls: int, new_calls: int) -> str | None:
    """The refusal text when a call would pass the user's ceiling, else ``None``."""

    budget, cap = limits
    if budget > 0 and spent >= budget:
        reason = f"reported spend is US${spent:.2f} of the US${budget:.2f} budget"
    elif calls + new_calls > cap:
        reason = f"{calls} paid generations are made and the limit is {cap}"
    else:
        return None
    return (
        f"animation-studio stopped paid generation: {reason}. Do not retry and do not look "
        "for another way to generate. Assemble what is approved so far, write the report, "
        "and tell the user the ceiling was reached; only they can raise it."
    )


def wants_nudge(user_message: str) -> bool:
    return bool(_INTENT_RE.search(user_message or ""))


def loads_skill(tool_name: str, args: Mapping[str, Any] | None) -> bool:
    """True when a tool call loads one of this plugin's film skills."""

    if "skill" not in (tool_name or "").lower() or not isinstance(args, Mapping):
        return False
    return any(isinstance(value, str) and any(skill in value for skill in SKILL_IDS)
               for value in args.values())


def normalise_lint_mode(value: Any) -> str:
    text = str(value).strip().lower() if value is not None else "skill"
    if text in {"always", "skill", "off"}:
        return text
    if text in {"false", "0", "no", "none"}:
        return "off"
    if text in {"true", "1", "yes"}:
        return "always"
    return "skill"
