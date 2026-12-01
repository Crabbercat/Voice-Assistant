import csv
import json
import math
import re
import time
import unicodedata

import numpy as np

from pathlib import Path
from scipy.io.wavfile import read
from scipy.signal import butter, sosfilt, resample_poly
from vosk import Model, KaldiRecognizer, SetLogLevel
from app.ai.smart_runtime.auto_action_manager import DIRECT_INTENTS

SetLogLevel(-1)

ROOT = Path("test_audio_samples/stt_benchmark")

manifest = json.loads(
    (ROOT / "manifest.json").read_text(
        encoding="utf-8"
    )
)

grammar = [
    text for text in DIRECT_INTENTS
    if not any(
        word.isdigit() for word in text.split()
    )
    and text not in {"mở cửa", "đóng cửa"}
]

grammar.extend([
    "đừng bật quạt",
    "đừng tắt quạt",
    "đừng bật đèn",
    "đừng tắt đèn",
    "không được bật quạt",
    "không được tắt quạt",
    "không được bật đèn",
    "không được tắt đèn",
    "trời nóng quá",
    "trời lạnh quá",
    "dừng quạt",
    "[unk]"
])

grammar = list(dict.fromkeys(grammar))

model = Model(
    "models/vosk/vosk-model-small-vn-0.4"
)

CONFIGS = [
    ("V1", True, 1.0),
    ("V2", True, 2.0),
    ("V3", True, 4.0),
    ("V4", False, 1.0)
]

sos = butter(
    4,
    [80, 7000],
    btype="bandpass",
    fs=16000,
    output="sos"
)


def normalize(text):
    text = unicodedata.normalize("NFC", text)
    text = text.lower().strip()
    text = re.sub(r"[^\w\s]", " ", text)
    return " ".join(text.split())


def edit_distance(a, b):
    row = list(range(len(b) + 1))

    for i, x in enumerate(a, 1):
        next_row = [i]

        for j, y in enumerate(b, 1):
            next_row.append(min(
                row[j] + 1,
                next_row[j - 1] + 1,
                row[j - 1] + int(x != y)
            ))

        row = next_row

    return row[-1]


def preprocess(filename, gain):
    rate, audio = read(ROOT / filename)

    audio = audio.astype(np.float32) / 32768.0

    divisor = math.gcd(rate, 16000)

    audio = resample_poly(
        audio,
        16000 // divisor,
        rate // divisor
    )

    audio = sosfilt(sos, audio)

    audio = np.clip(audio * gain, -1, 1)

    return np.ascontiguousarray(
        audio, dtype=np.float32
    )


def recognize(audio, use_grammar):
    start = time.perf_counter()

    if use_grammar:
        recognizer = KaldiRecognizer(
            model,
            16000,
            json.dumps(
                grammar,
                ensure_ascii=False
            )
        )
    else:
        recognizer = KaldiRecognizer(model, 16000)

    recognizer.SetWords(True)

    pcm = (audio * 32767).astype(np.int16)

    results = []

    for i in range(0, len(pcm), 4000):
        block = pcm[i:i + 4000].tobytes()

        if recognizer.AcceptWaveform(block):
            results.append(
                json.loads(recognizer.Result())
            )

    results.append(
        json.loads(recognizer.FinalResult())
    )

    text = " ".join(
        x.get("text", "") for x in results
    )

    words = [
        word
        for result in results
        for word in result.get("result", [])
    ]

    confidence = min(
        (word.get("conf", 0.0) for word in words),
        default=0.0
    )

    elapsed = (
        time.perf_counter() - start
    ) * 1000

    return normalize(text), confidence, elapsed


results = []
summary = []

for name, use_grammar, gain in CONFIGS:
    print()
    print("=" * 50)
    print("Config:", name)
    print("Grammar:", use_grammar)
    print("Gain:", gain)

    correct = 0
    errors = 0
    total_words = 0
    durations = []

    recognize(
        preprocess(manifest[0]["file"], gain),
        use_grammar
    )

    for item in manifest:
        expected = normalize(item["text"])

        audio = preprocess(
            item["file"], gain
        )

        predicted, confidence, elapsed = recognize(
            audio, use_grammar
        )

        passed = expected == predicted

        correct += int(passed)

        errors += edit_distance(
            expected.split(),
            predicted.split()
        )

        total_words += len(expected.split())

        durations.append(elapsed)

        results.append({
            "config": name,
            "file": item["file"],
            "expected": expected,
            "predicted": predicted,
            "confidence": round(confidence, 4),
            "correct": int(passed),
            "latency_ms": round(elapsed, 2)
        })

        print(
            "PASS" if passed else "FAIL",
            "|", expected,
            "|", predicted,
            "| Confidence:", round(confidence, 4),
            "|", round(elapsed, 2), "ms"
        )

    summary.append({
        "config": name,
        "grammar": use_grammar,
        "gain": gain,
        "correct": correct,
        "total": len(manifest),
        "accuracy": round(
            correct / len(manifest) * 100, 2
        ),
        "wer": round(
            errors / total_words * 100, 2
        ),
        "avg_ms": round(
            float(np.mean(durations)), 2
        )
    })

for filename, rows in [
    ("benchmark_vosk_results.csv", results),
    ("benchmark_vosk_summary.csv", summary)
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
print("FINAL RESULTS")

for item in summary:
    print(item)
