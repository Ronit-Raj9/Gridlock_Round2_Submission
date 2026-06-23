"""Voice intent routing buckets (orchestrator.detect_voice_intent)."""
from __future__ import annotations

import pytest

from backend.voice.orchestrator import detect_voice_intent


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("What's the situation right now?", "read"),
        ("Give me a status brief", "read"),
        ("What's happening on screen?", "read"),
        ("Open incidents", "navigate"),
        ("Go to forecast page", "navigate"),
        ("Show surge", "navigate"),
        ("Toggle risk layer", "ui_control"),
        ("Close actions drawer", "ui_control"),
        ("Scrub to 6 pm", "ui_control"),
        ("What's the forecast for evening?", "query"),
        ("Where should I deploy units?", "query"),
        ("Approve the first action", "mutate"),
        ("Acknowledge top incident", "mutate"),
        ("", "clarify"),
        ("umm hello there", "clarify"),
    ],
)
def test_detect_voice_intent_buckets(text, expected):
    assert detect_voice_intent(text) == expected


def test_detect_voice_intent_confirm_when_pending():
    assert detect_voice_intent("yes confirm", has_pending=True) == "confirm"
    assert detect_voice_intent("go ahead", has_pending=True) == "confirm"
    assert detect_voice_intent("approve the first action", has_pending=False) == "mutate"
