from app.core.config import settings
import json
import re
import time

from urllib.request import Request, urlopen

BASE_URL = (settings.SMART_VOICE_API_URL or f"http://127.0.0.1:{settings.PORT}").rstrip("/")
CONTEXT_TIMEOUT = settings.SMART_VOICE_CONTEXT_TIMEOUT


class ContextManager:
    def __init__(self):
        self.reset()

    def reset(self):
        self.device = None
        self.updated_at = 0.0

    def update(self, device):
        self.device = device
        self.updated_at = time.monotonic()

    def get_device(self):
        if time.monotonic() - self.updated_at > CONTEXT_TIMEOUT:
            self.reset()

        return self.device

    def resolve(self, text):
        patterns = {
            "OFF": r"(tắt|dừng|ngắt)( nó)?( đi)?",
            "ON": r"(bật|mở)( nó)?( lại)?( đi)?",
            "INCREASE": r"(tăng|nhanh|mạnh)( lên| hơn)?( một chút| chút nữa)?",
            "DECREASE": r"(giảm|chậm|nhẹ)( xuống| lại| hơn)?( một chút)?"
        }

        operation = None

        if re.fullmatch(
            r"mạnh quá( giảm xuống( một chút)?)?",
            text
        ):
            operation = "DECREASE"

        elif re.fullmatch(
            r"yếu quá( tăng lên( một chút)?)?",
            text
        ):
            operation = "INCREASE"

        else:
            for name, pattern in patterns.items():
                if re.fullmatch(pattern, text):
                    operation = name
                    break

        if operation is None:
            return None

        device = self.get_device()

        if device == "fan":
            return "FAN_" + operation

        if device == "light" and operation in {"ON", "OFF"}:
            return "LIGHT_" + operation

        if device == "light_bed" and operation in {"ON", "OFF"}:
            return "BED_LIGHT_" + operation

        return "UNKNOWN"


class ActionManager:
    def __init__(self, execute=False):
        self.execute = execute
        self.fan_level = 0

        self.light_states = {
            "light": False,
            "light_bed": False
        }

    def request(self, path, payload=None, suppress_voice_response=False):
        data = None

        if payload is not None:
            data = json.dumps(payload).encode("utf-8")

        headers = {"Content-Type": "application/json"}
        if suppress_voice_response:
            headers["X-Suppress-Voice-Response"] = "true"

        request = Request(
            BASE_URL + path,
            data=data,
            headers=headers,
            method="POST" if payload is not None else "GET"
        )

        with urlopen(request, timeout=5) as response:
            return json.loads(response.read())

    def get_fan_level(self):
        if not self.execute:
            return self.fan_level

        result = self.request("/devices/fan/speed")
        level = result.get("speed_level")

        if type(level) is not int or level not in range(4):
            raise ValueError("Invalid fan speed")

        return level

    def set_fan_level(self, level):
        if self.execute:
            result = self.request(
                "/devices/fan/speed",
                {"level": level}
            )

            if result.get("speed_level") != level:
                raise RuntimeError("Fan state mismatch")

        self.fan_level = level

        return {
            "device": "fan",
            "speed_level": level,
            "is_on": level > 0
        }

    def set_light(self, device, is_on):
        if device not in self.light_states:
            raise ValueError("Unsupported device")

        if self.execute:
            result = self.request(
                f"/devices/{device}/state",
                {"is_on": is_on}
            )

            if result.get("is_on") is not is_on:
                raise RuntimeError("Light state mismatch")

        self.light_states[device] = is_on

        return {
            "device": device,
            "is_on": is_on
        }

    def run(self, intent):
        if intent == "FAN_ON":
            current = self.get_fan_level()
            return self.set_fan_level(current or 2)

        if intent == "FAN_OFF":
            return self.set_fan_level(0)

        if intent == "FAN_INCREASE":
            current = self.get_fan_level()
            return self.set_fan_level(min(current + 1, 3))

        if intent == "FAN_DECREASE":
            current = self.get_fan_level()
            level = max(current - 1, 1) if current else 0
            return self.set_fan_level(level)

        if intent == "LIGHT_ON":
            return self.set_light("light", True)

        if intent == "LIGHT_OFF":
            return self.set_light("light", False)

        if intent == "BED_LIGHT_ON":
            return self.set_light("light_bed", True)

        if intent == "BED_LIGHT_OFF":
            return self.set_light("light_bed", False)

        if intent in {"TEMPERATURE", "HUMIDITY"}:
            sensor = intent.lower()
            dashboard = self.request("/dashboard")
            value = dashboard.get("sensors", {}).get(sensor)

            return {
                "sensor": sensor,
                "value": value,
                "available": value is not None,
                "unit": "C" if sensor == "temperature" else "%"
            }

        raise ValueError("Unsupported intent")


class SmartAssistant:
    def __init__(self, nlu, execute=False):
        self.nlu = nlu
        self.context = ContextManager()
        self.actions = ActionManager(execute)

    def reset(self):
        self.context.reset()

    def reject(self, text, reason):
        self.context.reset()

        return {
            "text": text,
            "intent": "UNKNOWN",
            "accepted": False,
            "reason": reason
        }

    def process(self, text):
        text = self.nlu.normalize(text)

        blocked = [
            "đừng",
            "không được",
            "không bật",
            "không tắt",
            "không tăng",
            "không giảm",
            "chớ",
            "hôm qua",
            "ngày mai",
            "ngoài đường"
        ]

        if any(x in text for x in blocked):
            return self.reject(text, "BLOCKED_REQUEST")

        if "cửa" in text.split():
            return self.reject(text, "DOOR_CONFIRMATION_REQUIRED")

        if "độ ấm" in text:
            return self.reject(text, "AMBIGUOUS_SENSOR")

        intent = self.context.resolve(text)

        source = "context"
        similarity = None
        margin = None

        if intent is None:
            result = self.nlu.predict(text)

            intent = result["intent"]
            source = result["method"]
            similarity = result["similarity"]
            margin = result["margin"]

            if not result["accepted"]:
                return self.reject(text, "UNCERTAIN_INTENT")

            if intent in {"FAN_INCREASE", "FAN_DECREASE"}:
                if not {"quạt", "gió"}.intersection(text.split()):
                    return self.reject(text, "AMBIGUOUS_DEVICE")

        if intent in {"UNKNOWN", "SLEEP"}:
            return self.reject(text, "UNSUPPORTED_OR_UNCERTAIN")

        try:
            action = self.actions.run(intent)

            if "device" in action:
                self.context.update(action["device"])
            else:
                self.context.reset()

            return {
                "text": text,
                "intent": intent,
                "accepted": True,
                "source": source,
                "similarity": similarity,
                "margin": margin,
                "context": self.context.get_device(),
                "execution": (
                    "executed" if self.actions.execute
                    else "dry_run"
                ) if "device" in action else "sensor_read",
                "action": action
            }

        except Exception as error:
            self.context.reset()

            return {
                "text": text,
                "intent": intent,
                "accepted": False,
                "error": str(error)
            }
