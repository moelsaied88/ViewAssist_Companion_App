# Last Assist run

Each VACA satellite gets a diagnostic sensor called **Last Assist run**. Its state describes the last observed run ending in completion, error, wake rejection, disconnection or replacement. A completed pipeline can still have misunderstood the request. The timestamp identifies when the result was collected. Startup begins with no report.

The attributes include observed engine entity IDs, the pipeline ID, the local processing flag when supplied by Home Assistant, and elapsed milliseconds from monotonic timestamps. A selected conversation engine can delegate to another service. Check the agent's own routing diagnostics for those calls.

- `wake_check_ms` measures an explicit wake check only when both boundaries arrive.
- `run_to_wake_end_ms` includes the lead-in to verification. `run_to_stt_start_ms` is also available when verification is skipped. Neither includes detection or voting on the Portal.
- `speech_end_to_transcript_ms` measures final recognition delay after voice activity ends.
- `intent_ms` measures the requested intent stage.
- `speech_end_to_tts_start_ms` measures the delay from the end of detected speech to the beginning of synthesis. It excludes audio rendering and speaker latency.
- `tts_ms` and `stt_ms` measure those stages, which can overlap other work. The recognition stage includes speech capture.
- `run_ms` ends at the last observed pipeline event. Missing boundaries leave the duration absent.

No request text, replies, audio, stream tokens, conversation IDs or error payloads are copied by this sensor. Existing sensors keep their previous behavior. Metrics live in memory until the terminal event and the sensor uses normal Home Assistant recorder policy.

The branch builds on the app identity work. Run `python -m unittest discover -s tests`. Before release, exercise a normal request, an interruption, concurrent satellites, streamed speech, an STT error and a disconnect in a staging Home Assistant instance.
