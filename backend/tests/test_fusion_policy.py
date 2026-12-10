import pytest

from app.ai.smart_runtime.fusion_policy import SLEEP_WORDS, decide


@pytest.mark.parametrize("phrase", sorted(SLEEP_WORDS))
def test_sleep_phrases_are_session_control_commands(phrase: str) -> None:
    result = decide(
        zip_text=phrase,
        vosk_text=phrase,
        confidence=1.0,
        direct={},
        predict=lambda _: {},
    )

    assert result == (phrase, "SESSION_CONTROL", None)
