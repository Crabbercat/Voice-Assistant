import json
import time
import numpy as np
import sounddevice as sd

from pathlib import Path
from scipy.io.wavfile import write
from app.core.config import settings

ROOT = Path("test_audio_samples/stt_benchmark")

COMMANDS = [
    "bật quạt",
    "tắt quạt",
    "quạt cấp một",
    "quạt cấp hai",
    "quạt cấp ba",
    "quạt mức ba",
    "bật quạt cấp ba",
    "trời nóng quá",
    "trời lạnh quá",
    "đừng bật quạt",
    "đừng tắt quạt",
    "tôi đang học bài"
]

DEVICE = settings.SMART_VOICE_MIC_DEVICE

info = sd.query_devices(DEVICE, "input")
sample_rate = int(info["default_samplerate"])

ROOT.mkdir(parents=True, exist_ok=True)

manifest_path = ROOT / "manifest.json"

if manifest_path.exists():
    raise SystemExit("Dataset already exists")

manifest = []

print("Microphone:", info["name"])
print("Sample rate:", sample_rate)

index = 0

for repeat in range(1, 4):
    for text in COMMANDS:
        index += 1

        print()
        print(f"Sample {index}/36")
        print("Repeat:", repeat)
        print("Text:", text)

        input("Press Enter when ready...")

        time.sleep(0.5)

        print("Speak now", flush=True)

        audio = sd.rec(
            int(sample_rate * 3.5),
            samplerate=sample_rate,
            channels=1,
            dtype="float32",
            device=DEVICE,
            blocking=True
        ).reshape(-1)

        filename = f"{index:03d}.wav"

        pcm = (
            np.clip(audio, -1, 1) * 32767
        ).astype(np.int16)

        write(ROOT / filename, sample_rate, pcm)

        manifest.append({
            "file": filename,
            "text": text,
            "repeat": repeat
        })

        manifest_path.write_text(
            json.dumps(
                manifest,
                ensure_ascii=False,
                indent=2
            ),
            encoding="utf-8"
        )

        print("Saved:", filename)
        print("Peak:", round(
            float(np.max(np.abs(audio))), 4
        ))

print("Dataset completed:", len(manifest))
