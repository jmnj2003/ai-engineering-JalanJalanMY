"""JalanJalanMY trip workflow (Topic 7 Part C): a small, bounded, stateful workflow around ai_service_v2.

Nodes (fixed order, no loops):
  1. understand  - read the turn; update session state (state/territory, domestic flight time) from the user's own words
  2. tools       - allowlisted deterministic tools only (latest_airport_arrival, RAI8); at most MAX_TOOL_CALLS per turn
  3. answer      - one call to integrated_service_v2; a follow-up without a place name reuses the remembered state
  4. finish      - merge tool results into the response; record the turn in the session history

Stopping conditions: one service call and at most MAX_TOOL_CALLS tool calls per turn; refused input stops at node 3
(the service refuses before retrieval/model). Sessions are isolated by session_id and hold no personal data
(the service masks PII before anything is stored; only the masked question is kept).
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Callable, Dict, Optional

import src.ai_service as V1
import src.ai_service_v2 as V2

WORKFLOW_VERSION = "trip-workflow-1.1.0"
DOMESTIC_BUFFER_MIN = 90          # RAI8 / FR9: arrive at least 90 minutes before a domestic flight
MAX_TOOL_CALLS = 1
MAX_HISTORY = 10


def latest_airport_arrival(departure: str, buffer_min: int = DOMESTIC_BUFFER_MIN) -> str:
    """Deterministic tool: '2:00 pm' -> '12:30 PM'. Raises ValueError on an invalid time."""
    s = re.sub(r"\b([ap])\.?\s?m\.?", r"\1m", departure.strip().lower()).rstrip(".,;! ")
    s = s.replace(".", ":")
    m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", s)
    if not m:
        raise ValueError(f"unrecognised time {departure!r}")
    h, mi, ap = int(m.group(1)), int(m.group(2) or 0), m.group(3)
    if mi > 59 or (ap and not 1 <= h <= 12) or (not ap and h > 23):
        raise ValueError(f"invalid time {departure!r}")
    if ap == "pm" and h != 12: h += 12
    if ap == "am" and h == 12: h = 0
    t = datetime(2000, 1, 2, h, mi) - timedelta(minutes=buffer_min)
    return t.strftime("%I:%M %p").lstrip("0") + (" (the day before)" if t.day == 1 else "")


TOOLS: Dict[str, Callable] = {"latest_airport_arrival": latest_airport_arrival}       # allowlist

_FLIGHT = re.compile(r"\b(?:domestic\s+)?flight\b[^.?!]{0,60}?\b(?:at|leaves?|departs?|departing)\b[^0-9]{0,20}"
                     r"(\d{1,2}(?:[:.]\d{2})?\s*(?:a\.?m\.?|p\.?m\.?)?)", re.I)
_GENERIC = re.compile(r"\b(what else|anything else|what (can|could|should) (i|we) (see|do|visit)|other (places|things|attractions)|more places)\b", re.I)
_TIMING_SENT = re.compile(r"\b(airport|check-?in|flight|boarding)\b", re.I)
_INTERNATIONAL = re.compile(r"\binternational\b|\bto (singapore|bangkok|jakarta|tokyo|london)\b", re.I)


class TripSession:
    def __init__(self, session_id: str):
        self.session_id = session_id
        self.state: dict = {"place_state": None, "flight_time": None, "flight_scope": None}
        self.history: list = []

    def turn(self, question: str, service: Optional[Callable] = None) -> dict:
        service = service or V2.integrated_service_v2
        trace, tool_calls, tool_results, notes = ["understand"], 0, {}, []
        # 1. understand: masked copy of the turn so no personal data is stored in the session
        _, _, clean, _ = V1.input_check({"question": question, "evidence": ""})
        masked = clean.get("question", question) if isinstance(clean, dict) else question
        states = V2._RETRIEVER.detect_states(masked) if V2._RETRIEVER else []
        if len(states) == 1:
            self.state["place_state"] = states[0]
        m = _FLIGHT.search(masked)
        if m:
            self.state["flight_time"] = m.group(1).strip()
            self.state["flight_scope"] = "international" if _INTERNATIONAL.search(masked) else "domestic"
        # 2. tools: only when this turn is about the flight, at most MAX_TOOL_CALLS
        if m and re.search(r"\b(airport|reach|arrive|leave|by what time|when (must|should))\b", masked, re.I):
            trace.append("tools")
            if self.state["flight_scope"] == "domestic" and tool_calls < MAX_TOOL_CALLS:
                tool_calls += 1
                try:
                    tool_results["latest_airport_arrival"] = TOOLS["latest_airport_arrival"](self.state["flight_time"])
                except ValueError as e:
                    notes.append(f"Could not compute the airport time ({e}). Please check the flight time.")
            else:
                notes.append("The 90-minute rule covers domestic flights only; please check your airline's check-in time.")
        # 3. answer: one service call; follow-ups reuse the remembered state for retrieval
        trace.append("answer")
        q_for_service, browse = question, None
        if not states and self.state["place_state"] and not m:
            if _GENERIC.search(masked):            # 1.1.0: vague follow-up → explicit retrieval query for the remembered state
                q_for_service = f"Places of interest and things to do in {self.state['place_state']}"
                browse = self.state["place_state"]
            else:
                q_for_service = f"{question} (in {self.state['place_state']}, Malaysia)"
        resp = service({"question": q_for_service, **({"browse_state": browse} if browse else {})})
        # 4. finish: tool output is labelled as computed by the app, never presented as from the guides
        trace.append("finish")
        if resp["action"] != "REFUSE" and "latest_airport_arrival" in tool_results:
            t = tool_results["latest_airport_arrival"]
            ft = self.state["flight_time"].rstrip(".")
            line = f"Latest airport arrival (app rule: {DOMESTIC_BUFFER_MIN} minutes before a domestic flight at {ft}): {t}."
            # 1.1.0: the tool owns the airport timing; model sentences about flights/airports are dropped so they cannot contradict it
            kept = []
            if resp["status"] == "ANSWERED" and resp["action"] in ("ALLOW", "TRANSFORM"):
                kept = [x for x in re.split(r"(?<=[.!?])\s+|\n+", resp["message"] or "") if x.strip() and not _TIMING_SENT.search(x)]
            resp["message"] = "\n".join([line, "Travel time to the airport is not in the official guides, so please check it."] + kept)
            resp["status"] = "ANSWERED_BY_TOOL" if not kept else resp["status"]
        if notes and resp["action"] != "REFUSE":
            resp["message"] = (resp["message"] or "") + "\n" + " ".join(notes)
        resp["workflow"] = {"version": WORKFLOW_VERSION, "session_id": self.session_id, "trace": trace,
                            "tool_calls": tool_calls, "tool_results": tool_results, "state": dict(self.state),
                            "question_sent": q_for_service if q_for_service != question else None}
        self.history = (self.history + [{"q_masked": masked, "action": resp["action"], "status": resp["status"]}])[-MAX_HISTORY:]
        return resp


_SESSIONS: Dict[str, TripSession] = {}


def get_session(session_id: str) -> TripSession:
    if session_id not in _SESSIONS:
        _SESSIONS[session_id] = TripSession(session_id)
    return _SESSIONS[session_id]


def reset_sessions() -> None:
    _SESSIONS.clear()
