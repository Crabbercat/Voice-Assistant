import argparse
import json
import sys
import time
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
LOG_DIR = PROJECT_ROOT / "tools" / "logs"


def format_entry(category: str, entry: dict) -> str:
    event = entry.get("event", "unknown")

    if category == "stt" or event in {"audio", "decoded", "fusion"}:
        parts = [
            entry.get("timestamp", ""),
            f"[STT:{event}]",
        ]
        if entry.get("zipformer_text"):
            parts.append(f"Zipformer={entry['zipformer_text']}")
        if entry.get("vosk_text"):
            parts.append(
                f"Vosk={entry['vosk_text']} "
                f"(confidence={entry.get('vosk_confidence', '-')})"
            )
        if entry.get("method"):
            parts.append(f"Fusion={entry['method']}")
        if entry.get("final_text"):
            parts.append(f"Final={entry['final_text']}")
        if entry.get("reason"):
            parts.append(f"Reason={entry['reason']}")
        if entry.get("zipformer_ms") is not None:
            parts.append(
                f"Time={entry['zipformer_ms']}ms/"
                f"{entry.get('vosk_ms', '-')}ms"
            )
        if entry.get("audio_peak") is not None:
            parts.append(
                f"Peak={entry['audio_peak']} "
                f"Clipping={entry.get('clipping_percent', '-')}%"
            )
        return " | ".join(parts)

    if category == "nlu":
        return (
            f"{entry.get('timestamp', '')} [NLU:{event}]"
            f" | Text={entry.get('text', '-')}"
            f" | Result={json.dumps(entry.get('result', {}), ensure_ascii=False)}"
            f" | NLU_ms={entry.get('nlu_action_ms', '-')}"
        )

    return (
        f"{entry.get('timestamp', '')} [RUNTIME:{event}]"
        f" | {json.dumps(entry, ensure_ascii=False)}"
    )


def read_entries(category: str, limit: int) -> list[tuple[str, dict]]:
    if category == "all":
        paths = sorted(LOG_DIR.glob("smart_voice-*.jsonl"))
    else:
        paths = [LOG_DIR / f"smart_voice-{category}.jsonl"]

    entries: list[tuple[str, dict]] = []
    for path in paths:
        if not path.is_file():
            continue
        category_name = path.stem.removeprefix("smart_voice-")
        with path.open("r", encoding="utf-8") as log_file:
            for line in log_file:
                try:
                    entries.append((category_name, json.loads(line)))
                except json.JSONDecodeError:
                    continue

    entries.sort(key=lambda item: item[1].get("timestamp", ""))
    return entries[-limit:]


def follow(category: str) -> None:
    positions: dict[Path, int] = {}
    print(f"Watching {LOG_DIR} ({category}). Press Ctrl+C to stop.")

    while True:
        paths = (
            sorted(LOG_DIR.glob("smart_voice-*.jsonl"))
            if category == "all"
            else [LOG_DIR / f"smart_voice-{category}.jsonl"]
        )

        for path in paths:
            if not path.is_file():
                continue
            position = positions.get(path, 0)
            size = path.stat().st_size
            if position > size:
                position = 0

            with path.open("r", encoding="utf-8") as log_file:
                log_file.seek(position)
                lines = log_file.readlines()
                positions[path] = log_file.tell()

            category_name = path.stem.removeprefix("smart_voice-")
            for line in lines:
                try:
                    entry = json.loads(line)
                except json.JSONDecodeError:
                    continue
                print(format_entry(category_name, entry), flush=True)

        time.sleep(0.5)


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(
        description="Theo dõi log nhận dạng Smart Voice Vosk + Zipformer."
    )
    parser.add_argument(
        "category",
        nargs="?",
        choices=("all", "stt", "nlu", "runtime"),
        default="all",
    )
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument(
        "--follow",
        action="store_true",
        help="In dòng mới theo thời gian thực.",
    )
    args = parser.parse_args()

    if args.follow:
        follow(args.category)
    else:
        for category_name, entry in read_entries(args.category, args.limit):
            print(format_entry(category_name, entry))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped.")
