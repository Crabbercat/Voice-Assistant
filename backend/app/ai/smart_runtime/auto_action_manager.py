from .smart_action_manager import SmartAssistant, ActionManager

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
    "quạt cấp một": "FAN_LEVEL_1",
    "quạt cấp hai": "FAN_LEVEL_2",
    "quạt cấp ba": "FAN_LEVEL_3",
    "quạt cấp 1": "FAN_LEVEL_1",
    "quạt cấp 2": "FAN_LEVEL_2",
    "quạt cấp 3": "FAN_LEVEL_3",
    "mở cửa": "DOOR_OPEN",
    "đóng cửa": "DOOR_CLOSE"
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

        if text not in DIRECT_INTENTS:
            return super().process(text)

        intent = DIRECT_INTENTS[text]

        try:
            action = self.actions.run(intent)

            device = action.get("device")

            if device == "door":
                self.context.reset()

            elif device:
                self.context.update(device)

            return {
                "text": text,
                "intent": intent,
                "accepted": True,
                "source": "direct_command",
                "context": self.context.get_device(),
                "execution": "executed",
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
