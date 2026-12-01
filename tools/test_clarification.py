from app.ai.smart_runtime.clarification_manager import (
    ClarificationManager
)

from app.ai.smart_runtime.auto_action_manager import (
    DIRECT_INTENTS
)

now = [100.0]

manager = ClarificationManager(
    clock=lambda: now[0]
)


def run(z, v, confidence, sid=1, queued=None):
    if queued is None:
        queued = now[0]

    return manager.decide(
        session_id=sid,
        queued_at=queued,
        zip_text=z,
        vosk_text=v,
        confidence=confidence,
        direct=DIRECT_INTENTS,
        predict=lambda text: {
            "accepted": False,
            "intent": "UNKNOWN"
        },
        resolve_context=lambda text: None,
        mode="strict",
        conflict_threshold=0.85,
        fallback_threshold=0.90
    )


def check(name, result, expected):
    assert result[:2] == expected, (
        name,
        result,
        expected
    )

    print("PASS:", name)


check(
    "Direct command",
    run("bật quạt", "bật quạt", 0.99),
    ("bật quạt", "ZIPFORMER_DIRECT")
)

check(
    "High confidence fallback",
    run("bà cua", "bật quạt", 0.9772),
    ("", "CONFIRM_REQUIRED")
)

now[0] += 2

check(
    "Valid confirmation",
    run("xác nhận", "xác nhận", 0.98),
    ("bật quạt", "VOSK_CONFIRMED")
)

check(
    "Duplicate confirmation",
    run("xác nhận", "xác nhận", 0.99),
    ("", "REJECTED")
)

check(
    "Low confidence",
    run("bạc của", "bật quạt", 0.7743),
    ("", "REJECTED")
)

check(
    "Negative command",
    run("đừng bật quạt", "bật quạt", 0.99),
    ("", "REJECTED")
)

check(
    "Conflicting command",
    run("tắt quạt", "bật quạt", 0.99),
    ("", "REJECTED")
)

check(
    "Conflicting fan level",
    run("hoặc cấp hai", "quạt cấp ba", 0.99),
    ("", "REJECTED")
)

run("bà cua", "bật quạt", 0.99)

now[0] += 13

check(
    "Expired confirmation",
    run("xác nhận", "xác nhận", 0.99),
    ("", "REJECTED")
)

run("bà cua", "bật quạt", 0.99)

now[0] += 1

check(
    "Different session",
    run("xác nhận", "xác nhận", 0.99, sid=2),
    ("", "REJECTED")
)

run("bà cua", "bật quạt", 0.99)

now[0] += 1

check(
    "Cancellation",
    run("hủy lệnh", "hủy lệnh", 0.99),
    ("", "REJECTED")
)

assert manager.pending is None

run("bà cua", "bật quạt", 0.99)

now[0] += 1

check(
    "Uncertain confirmation",
    run("xác nhận", "bật quạt", 0.99),
    ("", "REJECTED")
)

run("bà cua", "bật quạt", 0.99)

check(
    "Stale confirmation",
    run("xác nhận", "xác nhận", 0.99, queued=now[0]-1),
    ("", "REJECTED")
)

print("=" * 40)
print("All 13 tests passed")
