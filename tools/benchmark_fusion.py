import csv
import re

from pathlib import Path

ROOT = Path("test_audio_samples/stt_benchmark")

DIRECT = {
    "bật quạt": "FAN_ON",
    "tắt quạt": "FAN_OFF",
    "bật cái quạt": "FAN_ON",
    "tắt cái quạt": "FAN_OFF",
    "dừng quạt": "FAN_OFF"
}

LEVELS = {
    "một": 1,
    "hai": 2,
    "ba": 3,
    "1": 1,
    "2": 2,
    "3": 3
}

for word, level in LEVELS.items():
    for phrase in [
        f"quạt cấp {word}",
        f"quạt mức {word}",
        f"bật quạt cấp {word}",
        f"cho quạt chạy cấp {word}"
    ]:
        DIRECT[phrase] = f"FAN_LEVEL_{level}"

SEMANTIC = {
    "trời nóng quá": "FAN_ON",
    "trời lạnh quá": "FAN_OFF"
}

COMMANDS = {**DIRECT, **SEMANTIC}

NEGATIVE = (
    "đừng",
    "chớ",
    "không được",
    "không bật",
    "không tắt",
    "không muốn bật",
    "không muốn tắt"
)


def read_config(filename, config):
    with open(ROOT / filename, encoding="utf-8") as f:
        return {
            row["file"]: row
            for row in csv.DictReader(f)
            if row["config"] == config
        }


def is_negative(text):
    return any(word in text for word in NEGATIVE)


def get_intent(text):
    if is_negative(text):
        return "REJECT"

    return COMMANDS.get(text, "REJECT")


def get_level(text):
    match = re.search(
        r"\b(?:cấp|mức)\s+(một|hai|ba|1|2|3)$",
        text
    )

    if match:
        return LEVELS[match.group(1)]

    return None


def fusion(zip_text, vosk_text, confidence, strict):
    if not zip_text:
        return "REJECT"

    if is_negative(zip_text) or is_negative(vosk_text):
        return "REJECT"

    zi = COMMANDS.get(zip_text)
    vi = COMMANDS.get(vosk_text)

    if zi:
        if vi and confidence >= 0.85 and zi != vi:
            return "REJECT"

        return zi

    if vosk_text not in DIRECT:
        return "REJECT"

    if confidence < 0.90:
        return "REJECT"

    if not strict:
        return vi

    if {"đèn", "cửa"}.intersection(zip_text.split()):
        return "REJECT"

    if vi.startswith("FAN_LEVEL_"):
        level = get_level(zip_text)

        if level is None:
            return "REJECT"

        if zip_text.startswith("tắt "):
            return "REJECT"

        if vi == f"FAN_LEVEL_{level}":
            return vi

        return "REJECT"

    if vi == "FAN_ON" and zip_text.startswith("bật "):
        return vi

    if vi == "FAN_OFF" and zip_text.startswith("tắt "):
        return vi

    return "REJECT"


zip_rows = read_config(
    "benchmark_results_v2.csv", "H"
)

vosk_rows = read_config(
    "benchmark_vosk_results.csv", "V2"
)

assert zip_rows, "Zipformer results not found"
assert zip_rows.keys() == vosk_rows.keys()
assert len(zip_rows) == 36

print("=" * 60)
print("BOTH STT MODELS INCORRECT")

for filename, z in zip_rows.items():
    v = vosk_rows[filename]

    assert z["expected"] == v["expected"]

    if z["correct"] == "0" and v["correct"] == "0":
        print("File:", filename)
        print("Expected:", z["expected"])
        print("Zipformer:", z["predicted"])
        print("Vosk:", v["predicted"])
        print("Confidence:", v["confidence"])
        print("-" * 40)

MODES = [
    "ZIPFORMER",
    "VOSK",
    "HYBRID_WIDE",
    "HYBRID_STRICT"
]

summary = []
details = []

for mode in MODES:
    correct = 0
    positive = 0
    positive_correct = 0
    wrong_action = 0
    missed = 0
    negative = 0
    false_activation = 0

    print()
    print("=" * 60)
    print("Mode:", mode)

    for filename, z in zip_rows.items():
        v = vosk_rows[filename]

        expected = get_intent(z["expected"])

        zip_text = z["predicted"]
        vosk_text = v["predicted"]
        confidence = float(v["confidence"])

        if mode == "ZIPFORMER":
            predicted = get_intent(zip_text)

        elif mode == "VOSK":
            predicted = get_intent(vosk_text)

        else:
            predicted = fusion(
                zip_text,
                vosk_text,
                confidence,
                strict=mode == "HYBRID_STRICT"
            )

        passed = expected == predicted
        correct += int(passed)

        if expected == "REJECT":
            negative += 1

            if predicted != "REJECT":
                false_activation += 1

        else:
            positive += 1

            if passed:
                positive_correct += 1

            elif predicted == "REJECT":
                missed += 1

            else:
                wrong_action += 1

        details.append({
            "mode": mode,
            "file": filename,
            "text": z["expected"],
            "zipformer": zip_text,
            "vosk": vosk_text,
            "confidence": confidence,
            "expected": expected,
            "predicted": predicted,
            "correct": int(passed)
        })

        if not passed:
            print(
                "FAIL",
                "|", filename,
                "|", z["expected"],
                "|", predicted,
                "| Expected:", expected
            )

    total = len(zip_rows)

    result = {
        "mode": mode,
        "correct": correct,
        "total": total,
        "intent_accuracy": round(
            correct / total * 100, 2
        ),
        "command_accuracy": round(
            positive_correct / positive * 100, 2
        ),
        "missed_commands": missed,
        "wrong_actions": wrong_action,
        "false_activations": false_activation,
        "rejection_accuracy": round(
            (negative - false_activation)
            / negative * 100, 2
        )
    }

    summary.append(result)

    print(result)

for filename, rows in [
    ("benchmark_fusion_summary.csv", summary),
    ("benchmark_fusion_results.csv", details)
]:
    with open(
        ROOT / filename,
        "w",
        encoding="utf-8",
        newline=""
    ) as f:
        writer = csv.DictWriter(
            f,
            fieldnames=list(rows[0].keys())
        )
        writer.writeheader()
        writer.writerows(rows)

print()
print("=" * 60)
print("FINAL RESULTS")

for row in summary:
    print(row)
