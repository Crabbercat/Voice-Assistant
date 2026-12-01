import csv
from pathlib import Path

root = Path("test_audio_samples/stt_benchmark")

with open(root / "benchmark_results_v2.csv", encoding="utf-8") as f:
    zip_rows = {
        row["file"]: row
        for row in csv.DictReader(f)
        if row["config"] == "H"
    }

with open(root / "benchmark_vosk_results.csv", encoding="utf-8") as f:
    vosk_rows = list(csv.DictReader(f))

assert zip_rows, "Zipformer H results not found"

for config in ["V1", "V2", "V3", "V4"]:
    both = 0
    zip_only = 0
    vosk_only = 0
    neither = 0

    selected = {
        row["file"]: row
        for row in vosk_rows
        if row["config"] == config
    }

    assert zip_rows.keys() == selected.keys()

    for filename, z in zip_rows.items():
        v = selected[filename]

        assert z["expected"] == v["expected"]

        a = int(z["correct"])
        b = int(v["correct"])

        if a and b:
            both += 1
        elif a:
            zip_only += 1
        elif b:
            vosk_only += 1
        else:
            neither += 1

    total = both + zip_only + vosk_only + neither
    coverage = (total - neither) / total * 100

    print("=" * 40)
    print("Configuration: H +", config)
    print("Both correct:", both)
    print("Zipformer only:", zip_only)
    print("Vosk only:", vosk_only)
    print("Neither correct:", neither)
    print("Total:", total)
    print("Oracle accuracy:", round(coverage, 2), "%")
