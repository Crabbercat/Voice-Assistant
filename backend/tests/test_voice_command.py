import pytest

from app.ai.command.normalizer import normalize_text
from app.ai.command.processor import CommandProcessor
import app.ai.smart_runtime.auto_action_manager as auto_module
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


def test_smart_voice_all_devices_excludes_door_and_plays_one_summary(
    monkeypatch,
) -> None:
    class FakeNLU:
        @staticmethod
        def normalize(text: str) -> str:
            return text

    assistant = AutoAssistant(FakeNLU())
    assistant.actions.execute = True
    requests: list[tuple[str, dict[str, object]]] = []
    events: list[tuple[str, object]] = []
    bulk_calls: list[tuple[bool, list[dict[str, object]]]] = []

    def fake_request(
        path: str,
        payload: dict[str, object] | None = None,
        suppress_voice_response: bool = False,
    ):
        requests.append((path, payload or {}))
        events.append(("request", path))
        assert suppress_voice_response is True
        if path == "/devices/fan/speed":
            return {"speed_level": payload["level"]}
        return {"is_on": payload["is_on"]}

    def record_bulk_response(
        *,
        is_on: bool,
        results: list[dict[str, object]],
    ) -> None:
        bulk_calls.append((is_on, results))
        events.append(("bulk_response", is_on))

    monkeypatch.setattr(
        auto_module.voice_response_service,
        "respond_to_bulk_operation",
        record_bulk_response,
    )
    assistant.actions.request = fake_request

    turned_on = assistant.process("bật tất cả thiết bị")
    turned_off = assistant.process("tắt tất cả thiết bị")

    assert turned_on["intent"] == "ALL_DEVICES_ON"
    assert turned_on["action"]["devices"] == ["light", "light_bed", "fan"]
    assert turned_on["action"]["excluded_devices"] == ["door"]
    assert turned_on["action"]["fan_level"] == 2

    assert turned_off["intent"] == "ALL_DEVICES_OFF"
    assert turned_off["action"]["fan_level"] == 0

    assert requests == [
        ("/devices/light/state", {"is_on": True}),
        ("/devices/light_bed/state", {"is_on": True}),
        ("/devices/fan/speed", {"level": 2}),
        ("/devices/light/state", {"is_on": False}),
        ("/devices/light_bed/state", {"is_on": False}),
        ("/devices/fan/speed", {"level": 0}),
    ]
    assert all("/door/" not in path for path, _ in requests)
    assert [is_on for is_on, _ in bulk_calls] == [True, False]
    assert all(
        all(result["success"] for result in results)
        for _, results in bulk_calls
    )
    assert events == [
        ("request", "/devices/light/state"),
        ("request", "/devices/light_bed/state"),
        ("request", "/devices/fan/speed"),
        ("bulk_response", True),
        ("request", "/devices/light/state"),
        ("request", "/devices/light_bed/state"),
        ("request", "/devices/fan/speed"),
        ("bulk_response", False),
    ]


def test_smart_voice_bulk_failure_waits_for_all_devices(monkeypatch) -> None:
    class FakeNLU:
        @staticmethod
        def normalize(text: str) -> str:
            return text

    assistant = AutoAssistant(FakeNLU())
    assistant.actions.execute = True
    events: list[tuple[str, object]] = []
    summary_results: list[dict[str, object]] = []

    def fake_request(
        path: str,
        payload: dict[str, object] | None = None,
        suppress_voice_response: bool = False,
    ):
        events.append(("request", path))
        assert suppress_voice_response is True
        if path == "/devices/light/state":
            raise OSError("Light controller unavailable.")
        if path == "/devices/fan/speed":
            return {"speed_level": payload["level"]}
        return {"is_on": payload["is_on"]}

    def record_bulk_response(
        *,
        is_on: bool,
        results: list[dict[str, object]],
    ) -> None:
        summary_results.extend(results)
        events.append(("bulk_response", is_on))

    monkeypatch.setattr(
        auto_module.voice_response_service,
        "respond_to_bulk_operation",
        record_bulk_response,
    )
    assistant.actions.request = fake_request

    with pytest.raises(RuntimeError, match="light.*Light controller unavailable"):
        assistant.actions.set_all_devices(True)

    assert events == [
        ("request", "/devices/light/state"),
        ("request", "/devices/light_bed/state"),
        ("request", "/devices/fan/speed"),
        ("bulk_response", True),
    ]
    assert [result["success"] for result in summary_results] == [
        False,
        True,
        True,
    ]
