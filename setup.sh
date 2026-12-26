#!/usr/bin/env bash
set -euo pipefail

# One-command installer / recovery script for Math Video Studio
# Usage:
#   ./setup.sh            # Install with VieNeu-TTS GPU (NVIDIA CUDA) + Gradio UI
#   ./setup.sh --cpu      # Install lightweight CPU-only mode (ONNX VieNeu + Gradio UI)
#   ./setup.sh --minimal  # Core CLI only (no VieNeu local model, uses edge-tts/silent)

MODE="gpu"
for arg in "$@"; do
  case "$arg" in
    --cpu) MODE="cpu" ;;
    --minimal) MODE="minimal" ;;
    -h|--help)
      echo "Usage: ./setup.sh [--gpu | --cpu | --minimal]"
      exit 0
      ;;
    *)
      echo "Unknown option: $arg (use --gpu, --cpu, or --minimal)"
      exit 1
      ;;
  esac
done

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

echo "=== Math Video Studio Setup (mode: $MODE) ==="

# 1. Check required system binaries
missing=()
for cmd in uv node npm ffmpeg ffprobe pdftoppm; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    missing+=("$cmd")
  fi
done
if [ ${#missing[@]} -gt 0 ]; then
  echo "WARNING: Missing system tools: ${missing[*]}"
  echo "  Install hints:"
  echo "    Arch/CachyOS : sudo pacman -S uv nodejs npm ffmpeg poppler noto-fonts"
  echo "    Ubuntu/Debian: sudo apt install nodejs npm ffmpeg poppler-utils fonts-noto libcairo2-dev libpango1.0-dev pkg-config"
  echo "    uv           : curl -LsSf https://astral.sh/uv/install.sh | sh"
fi

# 2. Create Python 3.12 virtual environment
echo ">>> Creating .venv (Python 3.12)..."
uv venv --python 3.12 .venv

# 3. Install Python dependencies
if [ "$MODE" = "gpu" ]; then
  echo ">>> Installing core + Gradio + VieNeu-TTS (CUDA)..."
  uv pip install --python .venv/bin/python -e ".[app,vieneu-gpu]"
elif [ "$MODE" = "cpu" ]; then
  echo ">>> Installing core + Gradio + VieNeu-TTS (CPU/ONNX)..."
  uv pip install --python .venv/bin/python -e ".[app,vieneu-cpu]"
else
  echo ">>> Installing minimal core + Gradio..."
  uv pip install --python .venv/bin/python -e ".[app]"
fi

# 4. Install local MathJax (offline LaTeX -> SVG, no TeX Live needed)
echo ">>> Installing MathJax SVG engine..."
npm install --no-audit --no-fund

# 5. Ensure launchers are executable and link global `mvs` command
chmod +x "$ROOT/run_studio.sh" "$ROOT/run_app.sh" "$ROOT/setup.sh"
mkdir -p "$HOME/.local/bin"
ln -sfn "$ROOT/run_studio.sh" "$HOME/.local/bin/mvs"

echo ""
echo "=== Setup Complete! ==="
echo "Next steps:"
echo "  1. Check environment : mvs status"
echo "  2. Launch web UI     : mvs app   (or ./run_app.sh)"
if [ "$MODE" != "minimal" ]; then
  echo "  3. First VieNeu run downloads model weights (~0.5-1 GB) from HuggingFace."
  echo "     Run once with internet (unset HF_HUB_OFFLINE), e.g.:"
  echo "     HF_HUB_OFFLINE=0 mvs voices"
fi
