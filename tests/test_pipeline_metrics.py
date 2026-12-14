"""Run with python -m unittest discover -s tests without an HA instance."""

import importlib.util
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

MODULE = Path(__file__).parents[1] / "custom_components/vaca/pipeline_metrics.py"
spec = importlib.util.spec_from_file_location("pipeline_metrics", MODULE)
assert spec is not None and spec.loader is not None
metrics = importlib.util.module_from_spec(spec)
spec.loader.exec_module(metrics)


class MetricsTest(TestCase):
    def setUp(self):
        self.run = metrics.PipelineMetrics()

    def test_overlapping_synthesis_and_intent_with_vad(self):
        see = self.run.observe
        ticks = [0, 0.1, 0.6, 0.8, 0.9, 1.1, 1.7, 1.9, 2]
        with patch.object(metrics.time, "monotonic", side_effect=ticks):
            see("run-start", {"pipeline": "a" * 26})
            see("stt-start", {"engine": "stt.example"})
            see("stt-vad-end")
            see("stt-end")
            see("intent-start", {"engine": "conversation.example"})
            see("tts-start", {"engine": "tts.example"})
            see("intent-end", {"processed_locally": False})
            see("tts-end")
            actual = see("run-end")
        self.assertEqual(actual, {
            "pipeline_id": "a" * 26, "outcome": "completed",
            "stt_engine": "stt.example", "conversation_engine": "conversation.example",
            "tts_engine": "tts.example", "processed_locally": False,
            "run_ms": 2000, "run_to_stt_start_ms": 100, "stt_ms": 700, "speech_end_to_transcript_ms": 200,
            "intent_ms": 800, "tts_ms": 800, "speech_end_to_tts_start_ms": 500,
        })

    def test_wake_verification_is_separate_from_capture_and_total_lead_in(self):
        see = self.run.observe
        with patch.object(metrics.time, "monotonic", side_effect=[0, .1, 2, 2.1, 3]):
            see("run-start")
            see("wake_word-start", {"wake_word": "private"})
            see("wake_word-end", {"wake_word_output": "private"})
            see("stt-start")
            actual = see("run-end")
        self.assertEqual(actual, {
            "outcome": "completed", "wake_check_ms": 1900, "run_to_wake_end_ms": 2000,
            "run_to_stt_start_ms": 2100, "run_ms": 3000,
        })

    def test_unchecked_and_missing_start_do_not_invent_wake_durations(self):
        for events in (["stt-start"], ["wake_word-end", "stt-start"]):
            self.run.observe("run-start")
            for event in events:
                self.run.observe(event)
            actual = self.run.observe("run-end")
            self.assertNotIn("wake_check_ms", actual)
            self.assertIn("run_to_stt_start_ms", actual)
            self.assertEqual("run_to_wake_end_ms" in actual, "wake_word-end" in events)

    def test_missing_stages_are_absent(self):
        self.run.observe("run-start")
        result = self.run.observe("run-end")
        self.assertEqual(set(result), {"outcome", "run_ms"})

    def test_untrusted_content_is_not_in_the_result(self):
        private = "private phrase"
        self.run.observe("run-start", {"pipeline": private, "conversation_id": private,
                                       "tts_output": {"token": private}})
        self.run.observe("intent-start", {"engine": private, "intent_input": private})
        self.run.observe("intent-progress", {"chat_log_delta": private})
        self.run.observe("intent-end", {"intent_output": private, "processed_locally": 1})
        self.run.observe("tts-start", {"engine": "stt.wrong_domain", "tts_input": private})
        result = self.run.observe("error", {"message": private})
        self.assertNotIn(private, json.dumps(result))
        self.assertNotIn("processed_locally", result)
        self.assertNotIn("tts_engine", result)
        self.assertEqual(result["outcome"], "error")

    def test_disconnections_and_rejections_do_not_complete_twice(self):
        for event, expected in (("error", "error"), ("disconnect", "disconnected"),
                                ("wake_word-rejected", "wake_rejected")):
            self.run.observe("run-start")
            self.assertEqual(self.run.observe(event)["outcome"], expected)
            self.assertIsNone(self.run.observe("run-end"))
            self.assertIsNone(self.run.observe("disconnect"))

    def test_runs_cannot_inherit_previous_engine(self):
        self.run.observe("run-start")
        self.run.observe("intent-start", {"engine": "conversation.example"})
        old = self.run.observe("run-start")
        self.assertEqual(old["outcome"], "superseded")
        self.assertEqual(old["conversation_engine"], "conversation.example")
        self.assertNotIn("conversation_engine", self.run.observe("run-end"))

    def test_two_rooms_are_independent(self):
        other = metrics.PipelineMetrics()
        self.run.observe("run-start")
        other.observe("run-start")
        self.run.observe("intent-end", {"processed_locally": True})
        self.assertNotIn("processed_locally", other.observe("run-end"))
        self.assertTrue(self.run.observe("run-end")["processed_locally"])

    def test_ignore_duplicates_and_orphans(self):
        self.assertIsNone(self.run.observe("tts-end"))
        self.run.observe("run-start")
        self.run.observe("intent-start", {"engine": "conversation.first"})
        self.run.observe("intent-start", {"engine": "conversation.second"})
        self.assertEqual(self.run.observe("run-end")["conversation_engine"], "conversation.first")
