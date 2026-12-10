import json
from unittest.mock import MagicMock
from urllib.request import Request

from app.core.config import settings
from app.services import thingsboard_service as thingsboard_module
from app.services.thingsboard_service import ThingsBoardTelemetryService


def test_build_telemetry_includes_sample_sensors(monkeypatch) -> None:
    monkeypatch.setattr(settings, "THINGSBOARD_SAMPLE_DATA", True)
    monkeypatch.setattr(
        thingsboard_module.device_service,
        "get_devices",
        lambda: [
            {"device_id": "light", "is_on": True},
            {"device_id": "light_bed", "is_on": False},
            {
                "device_id": "fan",
                "is_on": True,
                "speed_level": 2,
                "speed_percent": 66,
            },
            {"device_id": "door", "is_on": False},
        ],
    )
    monkeypatch.setattr(
        thingsboard_module,
        "read_temperature_humidity",
        lambda: (None, None),
    )
    monkeypatch.setattr(thingsboard_module.time, "time", lambda: 60)

    telemetry = ThingsBoardTelemetryService().build_telemetry()

    assert telemetry["living_room_light_is_on"] is True
    assert telemetry["bedroom_light_is_on"] is False
    assert telemetry["fan_speed_level"] == 2
    assert telemetry["door_is_open"] is False
    assert telemetry["temperature_c"] == 25.3
    assert telemetry["humidity_percent"] == 58.7


def test_publish_posts_json_to_device_telemetry_endpoint(monkeypatch) -> None:
    monkeypatch.setattr(settings, "THINGSBOARD_URL", "http://localhost:8080/")
    monkeypatch.setattr(settings, "THINGSBOARD_DEVICE_TOKEN", "sample-token")
    monkeypatch.setattr(
        thingsboard_module,
        "read_temperature_humidity",
        lambda: (None, None),
    )
    monkeypatch.setattr(
        ThingsBoardTelemetryService,
        "build_telemetry",
        lambda self: {"fan_is_on": True},
    )
    response = MagicMock()
    response.status = 200
    response.__enter__.return_value = response
    posted_requests = []

    def capture_request(request, timeout):
        posted_requests.append((request, timeout))
        return response

    monkeypatch.setattr(
        thingsboard_module,
        "urlopen",
        capture_request,
    )

    ThingsBoardTelemetryService().publish_current_telemetry()

    request, timeout = posted_requests[0]
    assert isinstance(request, Request)
    assert request.full_url == (
        "http://localhost:8080/api/v1/sample-token/telemetry"
    )
    assert timeout == 5
    assert json.loads(request.data) == {"fan_is_on": True}
