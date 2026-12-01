import time
from dataclasses import dataclass

from .fusion_policy import decide


CONFIRM_WORDS = {
    "xác nhận"
}

CANCEL_WORDS = {
    "hủy",
    "huỷ",
    "hủy lệnh",
    "huỷ lệnh",
    "không xác nhận",
    "không đồng ý"
}

CONFIRMABLE_INTENTS = {
    "FAN_ON",
    "FAN_OFF",
    "FAN_LEVEL_1",
    "FAN_LEVEL_2",
    "FAN_LEVEL_3"
}


@dataclass(frozen=True)
class PendingCommand:
    text: str
    intent: str
    session_id: int
    created_at: float
    expires_at: float


class ClarificationManager:
    def __init__(
        self,
        timeout=12.0,
        confidence=0.95,
        confirm_confidence=0.85,
        clock=time.monotonic
    ):
        self.timeout = timeout
        self.confidence = confidence
        self.confirm_confidence = confirm_confidence
        self.clock = clock
        self.pending = None

    def reset(self):
        self.pending = None

    @staticmethod
    def reject(reason):
        return "", "REJECTED", reason

    def decide(self, session_id, queued_at, **kwargs):
        now = self.clock()

        z = kwargs["zip_text"]
        v = kwargs["vosk_text"]
        confidence = kwargs["confidence"]
        direct = kwargs["direct"]

        if self.pending is not None:
            if (
                self.pending.session_id != session_id
                or now >= self.pending.expires_at
            ):
                self.reset()

        if any(
            phrase in text
            for phrase in CANCEL_WORDS
            for text in (z, v)
        ):
            self.reset()

            return self.reject("Confirmation cancelled")

        if z in CONFIRM_WORDS or v in CONFIRM_WORDS:
            pending = self.pending
            self.reset()

            if pending is None:
                return self.reject(
                    "No pending command"
                )

            if queued_at <= pending.created_at:
                return self.reject(
                    "Stale confirmation"
                )

            if (
                z not in CONFIRM_WORDS
                or v not in CONFIRM_WORDS
                or not confidence >= self.confirm_confidence
            ):
                return self.reject(
                    "Uncertain confirmation"
                )

            if direct.get(pending.text) != pending.intent:
                return self.reject(
                    "Pending command changed"
                )

            print("Confirmed:", pending.text)

            return (
                pending.text,
                "VOSK_CONFIRMED",
                None
            )

        self.reset()

        text, method, reason = decide(**kwargs)

        if text:
            return text, method, reason

        if kwargs.get("mode", "strict") != "strict":
            return text, method, reason

        if reason != "Insufficient agreement":
            return text, method, reason

        intent = direct.get(v)

        if intent not in CONFIRMABLE_INTENTS:
            return text, method, reason

        threshold = max(
            self.confidence,
            kwargs.get("fallback_threshold", 0.90)
        )

        if not confidence >= threshold:
            return text, method, reason

        if {
            "đèn", "cửa", "khóa",
            "phòng", "khách", "ngủ"
        }.intersection(z.split()):
            return self.reject(
                "Conflicting device"
            )

        self.pending = PendingCommand(
            text=v,
            intent=intent,
            session_id=session_id,
            created_at=now,
            expires_at=now + self.timeout
        )

        prompt = (
            f"Bạn có muốn thực hiện lệnh '{v}' không? "
            "Hãy nói xác nhận hoặc hủy lệnh."
        )

        print("Clarification:", prompt)
        print("Confirmation timeout:", self.timeout)

        return (
            "",
            "CONFIRM_REQUIRED",
            prompt
        )
