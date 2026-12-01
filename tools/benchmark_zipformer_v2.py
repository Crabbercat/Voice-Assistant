import csv
import json
import math
import time
import re
import unicodedata
import numpy as np
import sherpa_onnx

from pathlib import Path
from scipy.io.wavfile import read
from scipy.signal import butter, sosfilt, resample_poly

ROOT = Path("test_audio_samples/stt_benchmark")

MODEL = Path(
    "models/sherpa/"
    "sherpa-onnx-zipformer-vi-30M-int8-2026-02-09"
)

HOTWORDS = "hardware/configs/smart_voice_hotwords.txt"

manifest = json.loads(
    (ROOT / "manifest.json").read_text(
        encoding="utf-8"
    )
)

CONFIGS = [
    ("E", 2.0, 8, True, 1.0),
    ("G", 2.5, 8, True, 1.0),
    ("H", 3.0, 8, True, 1.0),
    ("I", 2.0, 8, True, 2.0),
    ("J", 2.5, 8, True, 2.0),
    ("K", 2.5, 4, True, 1.0)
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


def preprocess(filename, use_filter, gain):
    rate, audio = read(ROOT / filename)

    audio = audio.astype(np.float32) / 32768.0

    divisor = math.gcd(rate, 16000)

    audio = resample_poly(
        audio,
        16000 // divisor,
        rate // divisor
    )

    if use_filter:
        audio = sosfilt(sos, audio)

    audio = np.clip(audio * gain, -1, 1)

    return np.ascontiguousarray(
        audio,
        dtype=np.float32
    )


def create_model(score, beam):
    return sherpa_onnx.OfflineRecognizer.from_transducer(
        encoder=str(MODEL / "encoder.int8.onnx"),
        decoder=str(MODEL / "decoder.onnx"),
        joiner=str(MODEL / "joiner.int8.onnx"),
        tokens=str(MODEL / "tokens.txt"),
        num_threads=3,
        sample_rate=16000,
        feature_dim=80,
        decoding_method="modified_beam_search",
        max_active_paths=beam,
        modeling_unit="bpe",
        bpe_vocab=str(MODEL / "bpe.vocab"),
        hotwords_file=HOTWORDS,
        hotwords_score=score,
        provider="cpu",
        debug=False
    )


def recognize(model, audio):
    start = time.perf_counter()

    stream = model.create_stream()

    stream.accept_waveform(16000, audio)

    model.decode_stream(stream)

    elapsed = (
        time.perf_counter() - start
    ) * 1000

    return normalize(
        stream.result.text
    ), elapsed


results = []
summary = []

for name, score, beam, use_filter, gain in CONFIGS:
    print()
    print("=" * 50)
    print("Configuration:", name)
    print("Hotwords:", score)
    print("Beam:", beam)
    print("Filter:", use_filter)
    print("Gain:", gain)

    model = create_model(score, beam)

    correct = 0
    errors = 0
    total_words = 0
    durations = []

    warmup = preprocess(
        manifest[0]["file"],
        use_filter,
        gain
    )

    recognize(model, warmup)

    for item in manifest:
        expected = normalize(item["text"])

        audio = preprocess(
            item["file"],
            use_filter,
            gain
        )

        predicted, elapsed = recognize(
            model, audio
        )

        passed = expected == predicted

        correct += int(passed)

        ref_words = expected.split()
        hyp_words = predicted.split()

        errors += edit_distance(
            ref_words, hyp_words
        )

        total_words += len(ref_words)

        durations.append(elapsed)

        results.append({
            "config": name,
            "file": item["file"],
            "expected": expected,
            "predicted": predicted,
            "correct": int(passed),
            "latency_ms": round(elapsed, 2)
        })

        print(
            "PASS" if passed else "FAIL",
            "|", expected,
            "|", predicted,
            "|", round(elapsed, 2), "ms"
        )

    accuracy = correct / len(manifest) * 100
    wer = errors / total_words * 100

    result = {
        "config": name,
        "hotwords": score,
        "beam": beam,
        "filter": use_filter,
        "gain": gain,
        "correct": correct,
        "total": len(manifest),
        "accuracy": round(accuracy, 2),
        "wer": round(wer, 2),
        "avg_ms": round(
            float(np.mean(durations)), 2
        )
    }

    summary.append(result)

    print(json.dumps(
        result,
        ensure_ascii=False,
        indent=2
    ))

    del model

for filename, rows in [
    ("benchmark_results_v2.csv", results),
    ("benchmark_summary_v2.csv", summary)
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
print("=" * 50)
print("FINAL RESULTS")

for item in sorted(
    summary,
    key=lambda x: x["wer"]
):
    print(
        item["config"],
        "| Accuracy:", item["accuracy"],
        "| WER:", item["wer"],
        "| Latency:", item["avg_ms"], "ms"
    )
