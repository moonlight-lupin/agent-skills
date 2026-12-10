"""animation-studio-guard: hooks that keep a story-film production on its method.

Three hooks, all fail-open (an error inside a hook never blocks a tool call):

* ``pre_llm_call``  — once per session, when the request looks like a narrative video
  project, tell the model to load the ``animation-studio:story-film`` skill. Plugin
  skills are not listed in the system prompt, so weaker models do not find it unaided.
* ``pre_tool_call`` — for fal generation calls: refuse a video request that skips the
  keyframe or the four-block performance prompt, then ask the user to approve the spend.
* ``post_tool_call`` — notice when the skill is loaded, and keep a ledger of fal
  generation calls in plugin state. A refused call is not recorded; a call that
  returned an error is recorded with ``status: "error"`` and is not counted.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Any

from . import core

logger = logging.getLogger(__name__)

_LEDGER_KEY = "ledger"
_LEDGER_MAX = 500
_SESSIONS_MAX = 512


class _Guard:
    def __init__(self, ctx: Any) -> None:
        self._ctx = ctx
        self._lock = threading.Lock()
        self._skill_sessions: dict[str, None] = {}
        self._nudged_sessions: dict[str, None] = {}
        self._spend_counts: dict[str, int] = {}

    # -- settings -----------------------------------------------------------------

    def _setting(self, key: str, default: Any) -> Any:
        try:
            return self._ctx.get_config(key, default=default)
        except Exception:
            return default

    # -- small bounded per-session memory -----------------------------------------

    @staticmethod
    def _session(task_id: Any, kwargs: dict) -> str:
        return str(kwargs.get("session_id") or task_id or "")

    def _remember(self, store: dict, session: str) -> None:
        with self._lock:
            store[session] = None
            while len(store) > _SESSIONS_MAX:
                store.pop(next(iter(store)))

    # -- hooks --------------------------------------------------------------------

    def pre_llm_call(self, session_id: str = "", user_message: str = "", **kwargs):
        try:
            if not self._setting("nudge", True):
                return None
            session = str(session_id or "")
            if session in self._nudged_sessions or session in self._skill_sessions:
                return None
            if not core.wants_nudge(user_message):
                return None
            self._remember(self._nudged_sessions, session)
            return {"context": core.NUDGE_TEXT}
        except Exception:
            logger.exception("animation-studio-guard: pre_llm_call failed; continuing")
            return None

    def pre_tool_call(self, tool_name: str = "", args: dict | None = None, task_id: str = "", **kwargs):
        try:
            requests = core.extract_requests(tool_name, args)
            if not requests:
                return None
            session = self._session(task_id, kwargs)
            mode = core.normalise_lint_mode(self._setting("lint", "skill"))
            if mode == "always" or (mode == "skill" and session in self._skill_sessions):
                findings = [(endpoint, problems) for endpoint, payload in requests
                            if (problems := core.lint_video_request(endpoint, payload))]
                if findings:
                    return {"action": "block", "message": core.lint_message(findings)}
            if self._setting("approve_spend", True):
                return {
                    "action": "approve",
                    "message": core.spend_message(requests, self._spend_counts.get(session, 0)),
                    "rule_key": "animation-studio:fal-generation",
                }
            return None
        except Exception:
            logger.exception("animation-studio-guard: pre_tool_call failed; allowing the call")
            return None

    def post_tool_call(self, tool_name: str = "", args: dict | None = None, result: str = "",
                       task_id: str = "", **kwargs):
        try:
            session = self._session(task_id, kwargs)
            if core.loads_skill(tool_name, args):
                self._remember(self._skill_sessions, session)
                return None
            requests = core.extract_requests(tool_name, args)
            if not requests:
                return None
            # Hermes fires post_tool_call for refused calls too (status "blocked": this
            # guard's lint, a denied approval, another plugin). Those never reached fal.
            outcome = core.call_outcome(kwargs.get("status"))
            if outcome == "blocked":
                return None
            if outcome == "ok":
                with self._lock:
                    self._spend_counts[session] = self._spend_counts.get(session, 0) + len(requests)
                    while len(self._spend_counts) > _SESSIONS_MAX:
                        self._spend_counts.pop(next(iter(self._spend_counts)))
            self._append_ledger(session, tool_name, requests, kwargs.get("duration_ms"), outcome)
        except Exception:
            logger.exception("animation-studio-guard: post_tool_call failed; continuing")
        return None

    def _append_ledger(self, session: str, tool_name: str, requests: list, duration_ms: Any,
                       outcome: str = "ok") -> None:
        state = getattr(self._ctx, "state", None)
        if state is None:
            return
        entry = {
            "ts": int(time.time()),
            "session": session,
            "tool": core.fal_tool(tool_name),
            "endpoints": [endpoint for endpoint, _ in requests],
            "duration_ms": duration_ms if isinstance(duration_ms, (int, float)) else None,
            "status": outcome,
        }
        ledger = state.get(_LEDGER_KEY, default=[])
        if not isinstance(ledger, list):
            ledger = []
        ledger.append(entry)
        state.set(_LEDGER_KEY, ledger[-_LEDGER_MAX:])


def register(ctx) -> None:
    guard = _Guard(ctx)
    ctx.register_hook("pre_llm_call", guard.pre_llm_call)
    ctx.register_hook("pre_tool_call", guard.pre_tool_call)
    ctx.register_hook("post_tool_call", guard.post_tool_call)
