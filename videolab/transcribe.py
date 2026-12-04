"""Local speech-to-text with word timestamps (faster-whisper, runs offline)."""
from __future__ import annotations

import wave
from pathlib import Path

import numpy as np


def _load_wav(wav: Path) -> np.ndarray:
    # Decode ourselves (16 kHz mono PCM written by analyze.py) instead of relying on PyAV.
    with wave.open(str(wav)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0


def _model(name: str):
    from faster_whisper import WhisperModel

    for device, compute in (("mps", "float16"), ("cpu", "int8")):
        try:
            return WhisperModel(name, device=device, compute_type=compute)
        except (ValueError, RuntimeError):
            continue
    raise RuntimeError("could not load whisper model")


def transcribe(wav: Path, model_name: str = "small", language: str | None = None) -> dict:
    model = _model(model_name)
    segments, info = model.transcribe(
        _load_wav(wav), language=language, word_timestamps=True, vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 500},
    )
    out = []
    for s in segments:
        words = [
            {"start": round(w.start, 2), "end": round(w.end, 2), "word": w.word.strip()}
            for w in (s.words or []) if w.word.strip()
        ]
        if not words:
            continue
        out.append({"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip(), "words": words})
    return {"segments": out, "language": info.language}
