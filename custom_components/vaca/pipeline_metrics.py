"""Per-satellite, in-memory Assist timing without audio, transcripts or stream tokens."""

from __future__ import annotations

import re
import time
from typing import Any

_ENGINES = {"stt-start": "stt", "intent-start": "conversation", "tts-start": "tts"}
_STAGES = {"wake_word-start", "wake_word-end", "stt-vad-end", "stt-end", "intent-end", "tts-end"} | set(_ENGINES)
_DURATIONS = {
    "wake_check_ms": ("wake_word-start", "wake_word-end"),
    "run_to_wake_end_ms": ("run-start", "wake_word-end"),
    "run_to_stt_start_ms": ("run-start", "stt-start"),
    "run_ms": ("run-start", "end"),
    "stt_ms": ("stt-start", "stt-end"),
    "speech_end_to_transcript_ms": ("stt-vad-end", "stt-end"),
    "intent_ms": ("intent-start", "intent-end"),
    "tts_ms": ("tts-start", "tts-end"),
    "speech_end_to_tts_start_ms": ("stt-vad-end", "tts-start"),
}
_TERMINALS = {
    "run-end": "completed",
    "error": "error",
    "wake_word-rejected": "wake_rejected",
    "disconnect": "disconnected",
}


class PipelineMetrics:
    """Track one running pipeline. Return at most one summary for each run."""

    def __init__(self) -> None:
        self._times: dict[str, float] = {}
        self._fields: dict[str, Any] = {}

    def observe(self, event: str, data: dict[str, Any] | None = None) -> dict | None:
        """Use only known timing points, IDs and the native local processing flag."""
        if event not in _STAGES and event not in _TERMINALS and event != "run-start":
            return None
        now = time.monotonic()
        payload = data if isinstance(data, dict) else {}
        if event == "run-start":
            previous = self._finish("superseded", now) if self._times else None
            self._times = {event: now}
            pipeline = payload.get("pipeline")
            if isinstance(pipeline, str) and re.fullmatch(r"[0-9A-Za-z]{26}", pipeline):
                self._fields["pipeline_id"] = pipeline
            return previous

        if not self._times:
            return None
        if event in _TERMINALS:
            return self._finish(_TERMINALS[event], now)
        if event in self._times:
            return None
        self._times[event] = now
        if event in _ENGINES:
            domain = _ENGINES[event]
            engine = payload.get("engine")
            if isinstance(engine, str) and re.fullmatch(rf"{domain}\.[a-z0-9_]{{1,220}}", engine):
                self._fields[f"{domain}_engine"] = engine
        elif event == "intent-end" and isinstance(payload.get("processed_locally"), bool):
            self._fields["processed_locally"] = payload["processed_locally"]
        return None

    def _finish(self, outcome: str, now: float) -> dict:
        times, fields = self._times, self._fields
        self._times, self._fields = {}, {}
        times["end"] = now
        fields["outcome"] = outcome
        for label, (start, stop) in _DURATIONS.items():
            if start in times and stop in times and times[stop] >= times[start]:
                fields[label] = round((times[stop] - times[start]) * 1000)
        return fields
