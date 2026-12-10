import json
import logging
import math
import time
from urllib.parse import quote
from urllib.request import Request, urlopen

from app.core.config import settings
from app.devices.mock_device import read_temperature_humidity
from app.services.device_service import device_service

logger = logging.getLogger(__name__)


class ThingsBoardTelemetryService:
    def build_telemetry(self) -> dict[str, int | float | bool]:
        devices = {
            str(device["device_id"]): device
            for device in device_service.get_devices()
        }
        fan = devices.get("fan", {})
        telemetry: dict[str, int | float | bool] = {
            "living_room_light_is_on": bool(
                devices.get("light", {}).get("is_on", False)
            ),
            "bedroom_light_is_on": bool(
                devices.get("light_bed", {}).get("is_on", False)
            ),
            "fan_is_on": bool(fan.get("is_on", False)),
            "fan_speed_level": int(fan.get("speed_level", 0)),
            "fan_speed_percent": int(fan.get("speed_percent", 0)),
            "door_is_open": bool(
                devices.get("door", {}).get("is_on", False)
            ),
        }

        temperature, humidity = read_temperature_humidity()
        if (
            (temperature is None or humidity is None)
            and settings.THINGSBOARD_SAMPLE_DATA
        ):
            now = time.time()
            temperature = 24.0 + math.sin(now / 60) * 1.5
            humidity = 55.0 + math.sin(now / 90) * 6

        if temperature is not None and humidity is not None:
            telemetry["temperature_c"] = round(float(temperature), 1)
            telemetry["humidity_percent"] = round(float(humidity), 1)

        return telemetry

    def publish_current_telemetry(self) -> None:
        token = settings.THINGSBOARD_DEVICE_TOKEN
        if not token:
            raise ValueError("THINGSBOARD_DEVICE_TOKEN must be configured")

        endpoint = (
            f"{settings.THINGSBOARD_URL.rstrip('/')}/api/v1/"
            f"{quote(token, safe='')}/telemetry"
        )
        request = Request(
            endpoint,
            data=json.dumps(self.build_telemetry()).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=5) as response:
            if not 200 <= response.status < 300:
                raise RuntimeError(
                    f"ThingsBoard returned HTTP {response.status}"
                )
            logger.debug(
                "Published telemetry to ThingsBoard (HTTP %s)",
                response.status,
            )


thingsboard_service = ThingsBoardTelemetryService()
