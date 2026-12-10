from app.ai.command.normalizer import normalize_text
from app.ai.command.processor import CommandProcessor
from app.ai.smart_runtime.auto_action_manager import AutoAssistant
from app.core.config import Settings
from pathlib import Path


def test_normalize_vietnamese_text() -> None:
    assert normalize_text("  BẬT đèn phòng khách!  ") == "bat den phong khach"


def test_normalize_english_contractions_for_negation() -> None:
    assert normalize_text("Don't turn on the light!") == "do not turn on the light"


def test_recognizes_supported_command_with_accents() -> None:
    result = CommandProcessor().process("Bật đèn phòng khách")

    assert result["accepted"] is True
    assert result["intent"] == "LIGHT_ON"
    assert result["device_id"] == "light"


def test_recognizes_english_command_and_room() -> None:
    result = CommandProcessor().process("Turn on the living room light")

    assert result["accepted"] is True
    assert result["intent"] == "LIGHT_ON"
    assert result["device_id"] == "light"
    assert result["target"] == "living_room"


def test_negation_is_rejected_before_matching() -> None:
    result = CommandProcessor().process("Không bật đèn phòng khách")

    assert result["accepted"] is False
    assert result["reason"] == "NEGATION_DETECTED"


def test_english_negation_is_rejected_before_matching() -> None:
    result = CommandProcessor().process("Don't turn on the living room light")

    assert result["accepted"] is False
    assert result["reason"] == "NEGATION_DETECTED"


def test_local_env_enables_smart_voice_execution() -> None:
    project_root = Path(__file__).resolve().parents[2]
    settings = Settings(_env_file=project_root / "backend" / ".env")

    assert settings.SMART_VOICE_DRY_RUN is False
    assert settings.MOCK_HARDWARE is True


def test_smart_voice_direct_command_calls_device_when_execution_is_enabled() -> None:
    class FakeNLU:
        @staticmethod
        def normalize(text: str) -> str:
            return text

        @staticmethod
        def predict(text: str) -> dict:
            return {
                "intent": "UNKNOWN",
                "method": "test",
                "similarity": 0,
                "margin": 0,
                "accepted": False,
            }

    assistant = AutoAssistant(FakeNLU())
    assistant.actions.execute = True
    requests: list[tuple[str, dict[str, object]]] = []

    def fake_request(path: str, payload: dict[str, object] | None = None):
        requests.append((path, payload or {}))
        if path == "/devices/fan/speed":
            return {"speed_level": payload["level"]} if payload else {"speed_level": 2}
        return {"is_on": payload["is_on"]}

    assistant.actions.request = fake_request
    result = assistant.process("bật quạt cấp ba")

    assert result["execution"] == "executed"
    assert requests == [
        ("/devices/fan/speed", {"level": 3}),
    ]


def test_smart_voice_direct_sensor_commands_read_dashboard() -> None:
    class FakeNLU:
        @staticmethod
        def normalize(text: str) -> str:
            return text.lower()

        @staticmethod
        def predict(text: str) -> dict:
            return {
                "intent": "UNKNOWN",
                "method": "test",
                "similarity": 0,
                "margin": 0,
                "accepted": False,
            }

    assistant = AutoAssistant(FakeNLU())
    requests: list[str] = []
    spoken_sensors: list[str] = []

    import app.ai.smart_runtime.auto_action_manager as auto_module

    original_speak = auto_module.voice_response_service.respond_to_sensor
    auto_module.voice_response_service.respond_to_sensor = (
        lambda sensor: spoken_sensors.append(sensor)
    )

    def fake_request(path: str, payload: dict[str, object] | None = None):
        requests.append(path)
        return {
            "sensors": {
                "temperature": 28.5,
                "humidity": 75,
            }
        }

    assistant.actions.request = fake_request

    try:
        temperature = assistant.process("nhiệt độ hiện tại bao nhiêu")
        humidity = assistant.process("độ ẩm hiện tại bao nhiêu")
        summary = assistant.process("cho tôi thông tin cảm biến")
    finally:
        auto_module.voice_response_service.respond_to_sensor = original_speak

    assert temperature["intent"] == "TEMPERATURE"
    assert temperature["action"]["value"] == 28.5
    assert temperature["execution"] == "sensor_read"

    assert humidity["intent"] == "HUMIDITY"
    assert humidity["action"]["value"] == 75
    assert humidity["execution"] == "sensor_read"

    assert summary["intent"] == "SENSORS_SUMMARY"
    assert summary["action"]["temperature"] == 28.5
    assert summary["action"]["humidity"] == 75
    assert summary["execution"] == "sensor_read"
    assert requests == ["/dashboard", "/dashboard", "/dashboard"]
    assert spoken_sensors == ["temperature", "humidity", "summary"]


def test_smart_voice_both_lights_commands_control_two_lights() -> None:
    class FakeNLU:
        @staticmethod
        def normalize(text: str) -> str:
            return text

    assistant = AutoAssistant(FakeNLU())
    assistant.actions.execute = True
    requests: list[tuple[str, dict[str, object]]] = []

    def fake_request(path: str, payload: dict[str, object] | None = None):
        requests.append((path, payload or {}))
        return {"is_on": payload["is_on"]}

    assistant.actions.request = fake_request

    turned_on = assistant.process("bật cả hai đèn")
    turned_off = assistant.process("tắt cả hai đèn")

    assert turned_on["intent"] == "ALL_LIGHTS_ON"
    assert turned_on["action"]["devices"] == ["light", "light_bed"]
    assert turned_on["execution"] == "executed"

    assert turned_off["intent"] == "ALL_LIGHTS_OFF"
    assert turned_off["action"]["is_on"] is False
    assert turned_off["execution"] == "executed"

    assert requests == [
        ("/devices/light/state", {"is_on": True}),
        ("/devices/light_bed/state", {"is_on": True}),
        ("/devices/light/state", {"is_on": False}),
        ("/devices/light_bed/state", {"is_on": False}),
    ]
