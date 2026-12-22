#!/bin/bash
set -eu
cd "$(dirname "$0")"
PYTHONPATH=src "${PY:-python3}" -m pytest -o addopts= -q tests/test_{workflows,review12,live6,fast15,f16,local_skills,local_speech,speech_clarity,owner_token,brain,planner*,voice_*,early_stt,instant*,local_decider*,live_*,task_*,stream_repeats,safety_tasks_capture,gate_fast_path,gate_floor,gemini_decider,decide_malformed}.py
