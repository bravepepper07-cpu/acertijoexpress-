#!/usr/bin/env bash
# Descarga los modelos de voz (gratuitos) desde releases publicos de GitHub.
set -euo pipefail
DIR="${YTF_MODELS:-./models}"
mkdir -p "$DIR"
base=https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0
[ -f "$DIR/kokoro-v1.0.onnx" ] || curl -sSL -o "$DIR/kokoro-v1.0.onnx" "$base/kokoro-v1.0.onnx"
[ -f "$DIR/voices-v1.0.bin" ] || curl -sSL -o "$DIR/voices-v1.0.bin" "$base/voices-v1.0.bin"
ls -la "$DIR"
