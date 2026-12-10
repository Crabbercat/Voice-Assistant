from .smart_action_manager import SmartAssistant, ActionManager
from app.ai.tts.service import voice_response_service

DIRECT_INTENTS = {
    "bật quạt": "FAN_ON",
    "tắt quạt": "FAN_OFF",
    "bật đèn": "LIGHT_ON",
    "tắt đèn": "LIGHT_OFF",
    "bật đèn phòng khách": "LIGHT_ON",
    "tắt đèn phòng khách": "LIGHT_OFF",
    "bật đèn phòng ngủ": "BED_LIGHT_ON",
    "tắt đèn phòng ngủ": "BED_LIGHT_OFF",
    "bật đèn ngủ": "BED_LIGHT_ON",
    "tắt đèn ngủ": "BED_LIGHT_OFF",
    "bật cả hai": "ALL_LIGHTS_ON",
    "bật cả hai đèn": "ALL_LIGHTS_ON",
    "tắt cả hai": "ALL_LIGHTS_OFF",
    "tắt cả hai đèn": "ALL_LIGHTS_OFF",
    "bật tất cả": "ALL_DEVICES_ON",
    "bật tất cả thiết bị": "ALL_DEVICES_ON",
    "tắt tất cả": "ALL_DEVICES_OFF",
    "tắt tất cả thiết bị": "ALL_DEVICES_OFF",
    "tắt tắt cả": "ALL_DEVICES_OFF",
    "quạt cấp một": "FAN_LEVEL_1",
    "quạt cấp hai": "FAN_LEVEL_2",
    "quạt cấp ba": "FAN_LEVEL_3",
    "quạt cấp 1": "FAN_LEVEL_1",
    "quạt cấp 2": "FAN_LEVEL_2",
    "quạt cấp 3": "FAN_LEVEL_3",
    "mở cửa": "DOOR_OPEN",
    "đóng cửa": "DOOR_CLOSE",
    "nhiệt độ": "TEMPERATURE",
    "độ ẩm": "HUMIDITY",
    "thông tin cảm biến": "SENSORS_SUMMARY",
}


DIRECT_INTENTS.update({
    "bật quạt cấp một": "FAN_LEVEL_1",
    "cho quạt chạy cấp một": "FAN_LEVEL_1",
    "quạt mức một": "FAN_LEVEL_1",

    "bật quạt cấp hai": "FAN_LEVEL_2",
    "cho quạt chạy cấp hai": "FAN_LEVEL_2",
    "quạt mức hai": "FAN_LEVEL_2",

    "bật quạt cấp ba": "FAN_LEVEL_3",
    "cho quạt chạy cấp ba": "FAN_LEVEL_3",
    "quạt mức ba": "FAN_LEVEL_3"
})


class AutoActions(ActionManager):
    def set_all_devices(self, is_on):
        if self.execute:
            expected_fan_level = 2 if is_on else 0
            operations = [
                (
                    "light",
                    "/devices/light/state",
                    {"is_on": is_on},
                ),
                (
                    "light_bed",
                    "/devices/light_bed/state",
                    {"is_on": is_on},
                ),
                (
                    "fan",
                    "/devices/fan/speed",
                    {"level": expected_fan_level},
                ),
            ]
            results = []
            for device_id, path, payload in operations:
                try:
                    result = self.request(
                        path,
                        payload,
                        suppress_voice_response=True,
                    )
                    succeeded = (
                        result.get("speed_level") == expected_fan_level
                        if device_id == "fan"
                        else result.get("is_on") is is_on
                    )
                    results.append(
                        {
                            "device_id": device_id,
                            "success": succeeded,
                            "device": result,
                            "error": None
                            if succeeded
                            else "Device did not reach the requested state.",
                        }
                    )
                except Exception as error:
                    results.append(
                        {
                            "device_id": device_id,
                            "success": False,
                            "device": None,
                            "error": str(error),
                        }
                    )

            voice_response_service.respond_to_bulk_operation(
                is_on=is_on,
                results=results,
            )
            if not all(result["success"] for result in results):
                failures = [
                    f"{result['device_id']}: {result['error']}"
                    for result in results
                    if not result["success"]
                ]
                raise RuntimeError(
                    "One or more system devices failed: "
                    + "; ".join(failures)
                )

        return {
            "device": "all_devices",
            "devices": ["light", "light_bed", "fan"],
            "excluded_devices": ["door"],
            "is_on": is_on,
            "fan_level": 2 if is_on else 0,
        }

    def set_both_lights(self, is_on):
        if self.execute:
            light_result = self.request(
                "/devices/light/state",
                {"is_on": is_on}
            )
            bed_light_result = self.request(
                "/devices/light_bed/state",
                {"is_on": is_on}
            )

            if (
                light_result.get("is_on") is not is_on
                or bed_light_result.get("is_on") is not is_on
            ):
                raise RuntimeError("One or both light states mismatch")

        return {
            "device": "lights",
            "devices": ["light", "light_bed"],
            "is_on": is_on,
        }

    def set_door(self, is_open):
        if self.execute:
            result = self.request(
                "/devices/door/state",
                {"is_on": is_open}
            )

            if result.get("is_on") is not is_open:
                raise RuntimeError("Door state mismatch")

        return {
            "device": "door",
            "is_on": is_open,
            "state": "OPEN" if is_open else "CLOSED"
        }

    def run(self, intent):
        if intent == "ALL_DEVICES_ON":
            return self.set_all_devices(True)

        if intent == "ALL_DEVICES_OFF":
            return self.set_all_devices(False)

        if intent == "ALL_LIGHTS_ON":
            return self.set_both_lights(True)

        if intent == "ALL_LIGHTS_OFF":
            return self.set_both_lights(False)

        if intent == "SENSORS_SUMMARY":
            dashboard = self.request("/dashboard")
            sensors = dashboard.get("sensors", {})
            temperature = sensors.get("temperature")
            humidity = sensors.get("humidity")

            action = {
                "sensor": "temperature_humidity",
                "temperature": temperature,
                "humidity": humidity,
                "available": (
                    temperature is not None
                    and humidity is not None
                ),
                "temperature_unit": "C",
                "humidity_unit": "%",
            }
            voice_response_service.respond_to_sensor("summary")
            return action

        if intent == "TEMPERATURE":
            dashboard = self.request("/dashboard")
            value = dashboard.get("sensors", {}).get("temperature")
            action = {
                "sensor": "temperature",
                "value": value,
                "available": value is not None,
                "unit": "C",
            }
            voice_response_service.respond_to_sensor("temperature")
            return action

        if intent == "HUMIDITY":
            dashboard = self.request("/dashboard")
            value = dashboard.get("sensors", {}).get("humidity")
            action = {
                "sensor": "humidity",
                "value": value,
                "available": value is not None,
                "unit": "%",
            }
            voice_response_service.respond_to_sensor("humidity")
            return action

        if intent in {
            "FAN_LEVEL_1",
            "FAN_LEVEL_2",
            "FAN_LEVEL_3"
        }:
            return self.set_fan_level(
                int(intent[-1])
            )

        if intent == "DOOR_OPEN":
            return self.set_door(True)

        if intent == "DOOR_CLOSE":
            return self.set_door(False)

        return super().run(intent)


class AutoAssistant(SmartAssistant):
    def __init__(self, nlu):
        super().__init__(nlu, execute=True)

        self.actions = AutoActions(
            execute=True
        )

    def process(self, text):
        text = self.nlu.normalize(text)

        intent = DIRECT_INTENTS.get(text)

        if "bật tất cả" in text:
            intent = "ALL_DEVICES_ON"
        elif "tắt tất cả" in text or "tắt tắt cả" in text:
            intent = "ALL_DEVICES_OFF"
        elif "thông tin cảm biến" in text:
            intent = "SENSORS_SUMMARY"
        elif "nhiệt độ" in text and "độ ẩm" in text:
            intent = "SENSORS_SUMMARY"
        elif "nhiệt độ" in text:
            intent = "TEMPERATURE"
        elif "độ ẩm" in text:
            intent = "HUMIDITY"

        if intent is None:
            return super().process(text)

        try:
            action = self.actions.run(intent)

            device = action.get("device")

            if device == "door":
                self.context.reset()

            elif device:
                self.context.update(device)

            is_sensor = "sensor" in action
            accepted = action.get("available", True) if is_sensor else True

            return {
                "text": text,
                "intent": intent,
                "accepted": accepted,
                "source": "direct_command",
                "context": self.context.get_device(),
                "execution": (
                    "sensor_read"
                    if is_sensor
                    else "executed"
                ),
                "action": action
            }

        except Exception as error:
            self.context.reset()

            return {
                "text": text,
                "intent": intent,
                "accepted": False,
                "execution": "failed_or_unverified",
                "error": str(error)
            }
