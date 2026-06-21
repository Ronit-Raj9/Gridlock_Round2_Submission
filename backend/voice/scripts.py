"""Templated spoken-alert scripts — never raw model output for TTS."""
from __future__ import annotations


def assignment_script(corridor_name: str, units: int, language: str = "en-IN") -> str:
    """Short assignment read-back for field officers."""
    if language == "kn-IN":
        return (
            f"ನಿಯೋಜನೆ: {corridor_name}. "
            f"{units} ಅಧಿಕಾರಿಗಳನ್ನು ಮುಂಚೂತಿಯಾಗಿ ನಿಯೋಜಿಸಿ."
        )
    if language == "hi-IN":
        return (
            f"नियुक्ति: {corridor_name}. "
            f"{units} अधिकारी पहले से तैनात करें."
        )
    return (
        f"Assignment: {corridor_name}. "
        f"Pre-position {units} officers. Review before dispatch."
    )


def alert_script(corridor_name: str, tier: str, language: str = "en-IN") -> str:
    """Critical/actionable alert TTS line."""
    if language == "kn-IN":
        return f"{tier} ಎಚ್ಚರಿಕೆ: {corridor_name} ನಲ್ಲಿ ಸಂಚಾರ ಸ್ಥಿತಿ ಹೆಚ್ಚಾಗುತ್ತಿದೆ."
    if language == "hi-IN":
        return f"{tier} चेतावनी: {corridor_name} पर भीड़ बढ़ रही है।"
    return f"{tier} alert: congestion forming on {corridor_name}. Acknowledge when ready."