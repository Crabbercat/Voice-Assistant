#!/usr/bin/env bash

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

cd "$ROOT"

VOSK_DIR="models/vosk/vosk-model-small-vn-0.4"

ZIP_NAME="sherpa-onnx-zipformer-vi-30M-int8-2026-02-09"

ZIP_DIR="models/sherpa/$ZIP_NAME"

NLU_DIR="models/nlu"

mkdir -p models/vosk "$ZIP_DIR" "$NLU_DIR/onnx"

download() {
    local url="$1"
    local destination="$2"

    if [ -s "$destination" ]; then
        echo "Exists: $destination"
        return
    fi

    mkdir -p "$(dirname "$destination")"

    curl --fail --location --retry 3 \
        "$url" \
        -o "${destination}.part"

    mv "${destination}.part" "$destination"
}

echo "========================================"
echo "Setting up Vosk"
echo "========================================"

if [ ! -s "$VOSK_DIR/am/final.mdl" ]; then
    TEMP_DIR="$(mktemp -d)"
    trap 'rm -rf "$TEMP_DIR"' EXIT

    download \
        "https://alphacephei.com/vosk/models/vosk-model-small-vn-0.4.zip" \
        "$TEMP_DIR/vosk.zip"

    unzip -q -n "$TEMP_DIR/vosk.zip" -d models/vosk
else
    echo "Vosk model already exists"
fi

test -s "$VOSK_DIR/am/final.mdl"

echo "========================================"
echo "Setting up Zipformer"
echo "========================================"

ZIP_URL="https://huggingface.co/csukuangfj2/$ZIP_NAME/resolve/main"

for file in \
    encoder.int8.onnx \
    decoder.onnx \
    joiner.int8.onnx \
    tokens.txt \
    bpe.model
do
    download "$ZIP_URL/$file" "$ZIP_DIR/$file"
done

if [ ! -s "$ZIP_DIR/bpe.vocab" ]; then
    python - "$ZIP_DIR" <<'PY'
import sys
from pathlib import Path
import sentencepiece as spm

directory = Path(sys.argv[1])

sp = spm.SentencePieceProcessor(
    model_file=str(directory / "bpe.model")
)

lines = [
    f"{sp.id_to_piece(i)}\t{sp.get_score(i)}"
    for i in range(sp.get_piece_size())
]

(directory / "bpe.vocab").write_text(
    "\n".join(lines) + "\n",
    encoding="utf-8"
)

print("BPE vocabulary created")
PY
else
    echo "BPE vocabulary already exists"
fi

test -s hardware/configs/smart_voice_hotwords.txt

echo "========================================"
echo "Setting up MiniLM"
echo "========================================"

NLU_REPO="sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

NLU_REV="86741b4e3f5cb7765a600d3a3d55a0f6a6cb443d"

NLU_URL="https://huggingface.co/$NLU_REPO/resolve/$NLU_REV"

download \
    "$NLU_URL/tokenizer.json" \
    "$NLU_DIR/tokenizer.json"

download \
    "$NLU_URL/onnx/model_qint8_arm64.onnx" \
    "$NLU_DIR/onnx/model_qint8_arm64.onnx"

echo "========================================"
echo "Model setup completed"
echo "========================================"

du -sh "$VOSK_DIR"
du -sh "$ZIP_DIR"
du -sh "$NLU_DIR"
