"""
core/adapter.py — Platform adapter dispatcher.

Selects the extraction backend at runtime via FINANZIQ_BACKEND env var.
If not set, auto-detects with Ollama as the preferred local-first choice.

Auto-detection priority (local → cloud):
  1. ollama on PATH               → ollama  (100% local, no PII leaves machine)
  2. GEMINI_API_KEY or agy        → antigravity  (free tier)
  3. ANTHROPIC_API_KEY or claude  → claude

Override:
  FINANZIQ_BACKEND=claude|antigravity|ollama

Fallback (optional):
  FINANZIQ_FALLBACK=antigravity   (recommended — free Gemini tier)
  FINANZIQ_FALLBACK=claude        (highest quality, paid)
  When set, a failed extraction (validation_ok=False) is retried with this
  backend. Only the failing receipt is sent to the fallback — all others
  stay local.

Supported backends: claude | antigravity | ollama
"""

import importlib
import os
import shutil
import sys
from pathlib import Path

# Ensure project root is on sys.path so platforms.* resolves correctly
_ROOT = Path(__file__).parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

_SUPPORTED = {"claude", "antigravity", "ollama"}


def _auto_detect() -> str:
    """Infer best available backend — local-first priority."""
    if shutil.which("ollama"):
        return "ollama"
    if os.environ.get("GEMINI_API_KEY") or shutil.which("agy"):
        return "antigravity"
    if os.environ.get("ANTHROPIC_API_KEY") or shutil.which("claude"):
        return "claude"
    raise RuntimeError(
        "No extraction backend detected. Set one of:\n"
        "  FINANZIQ_BACKEND=ollama        (+ ollama serve + ollama pull qwen2.5vl:7b)\n"
        "  FINANZIQ_BACKEND=claude        (+ ANTHROPIC_API_KEY or Claude Code CLI)\n"
        "  FINANZIQ_BACKEND=antigravity   (+ GEMINI_API_KEY from aistudio.google.com)"
    )


def get_adapter():
    """Return the platform adapter module for the active backend.

    The returned module exposes:
        extract_image(image_path, prompt)       -> str
        extract_pdf_text(text, prompt)          -> str
        extract_pdf_batch(texts, batch_prompt)  -> list[dict]
    """
    backend = os.environ.get("FINANZIQ_BACKEND", "").strip().lower()
    if not backend:
        backend = _auto_detect()

    if backend not in _SUPPORTED:
        raise ValueError(
            f"Unknown backend '{backend}'. Supported: {', '.join(sorted(_SUPPORTED))}"
        )

    return importlib.import_module(f"platforms.{backend}.adapter")


def get_fallback_adapter():
    """Return the fallback adapter and its name, or (None, None) if not configured.

    Set FINANZIQ_FALLBACK=antigravity (free Gemini tier, recommended) or claude
    to enable automatic retry of failed extractions with a cloud backend.
    The fallback fires only when validation_ok=False — a signal the primary
    backend struggled with the scan. Only the failing receipt is sent to the
    fallback; all others stay local.
    """
    fallback = os.environ.get("FINANZIQ_FALLBACK", "").strip().lower()
    if not fallback:
        return None, None
    if fallback not in _SUPPORTED:
        raise ValueError(
            f"Unknown fallback backend '{fallback}'. Supported: {', '.join(sorted(_SUPPORTED))}"
        )
    return importlib.import_module(f"platforms.{fallback}.adapter"), fallback
