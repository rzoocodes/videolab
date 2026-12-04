"""Exact word timings for subtitles: CTC forced alignment (the WhisperX method).

Whisper decides WHAT was said; its own word times are estimates (often 0.2-0.5 s off, worse under game
music). A small English wav2vec2 CTC model (facebook/wav2vec2-base-960h, ~360 MB, downloaded once) then
pins every letter of those words to the audio frames (20 ms) with a Viterbi pass, so each word gets its
real start/end. Runs only during the subtitle step; words it can't align keep Whisper's times.
"""
from __future__ import annotations

import re

import numpy as np

MODEL = "facebook/wav2vec2-base-960h"
SR = 16000
FRAME = 0.02          # wav2vec2: one emission per 20 ms
PAD = 0.4             # audio around each chunk (Whisper's times can be this far off)
MAX_SHIFT = 1.2       # an aligned word further than this from Whisper's estimate = alignment failure
MIN_HEARD = 0.15      # mean letter probability below this = the word isn't audible to the aligner

_M: dict = {}


def _model():
    if not _M:
        import torch
        from transformers import Wav2Vec2CTCTokenizer, Wav2Vec2ForCTC
        from transformers.utils import logging as hf_logging

        hf_logging.set_verbosity_error()
        m = Wav2Vec2ForCTC.from_pretrained(MODEL).eval()
        _M.update(model=m, vocab=Wav2Vec2CTCTokenizer.from_pretrained(MODEL).get_vocab(), torch=torch)
    return _M


def _norm(word: str) -> str:
    return re.sub(r"[^A-Z']", "", word.upper().replace("’", "'"))


def _emissions(audio: np.ndarray) -> np.ndarray:
    m = _model()
    torch = m["torch"]
    x = (audio - audio.mean()) / np.sqrt(audio.var() + 1e-7)
    with torch.inference_mode():
        logits = m["model"](torch.from_numpy(x.astype(np.float32))[None]).logits[0]
        return torch.log_softmax(logits, -1).numpy()


def _viterbi(em: np.ndarray, tokens: list[int], blank: int) -> list[tuple[int, int]] | None:
    """CTC forced alignment (torchaudio tutorial algorithm): trellis over frames x tokens, then backtrack.
    Returns (token index, frame) points; a token's frames = the frames whose point carries its index."""
    T, J = em.shape[0], len(tokens)
    if T <= J:
        return None
    tok = np.array(tokens)
    tr = np.zeros((T, J), dtype=np.float64)
    tr[1:, 0] = np.cumsum(em[1:, blank])
    tr[0, 1:] = -np.inf
    tr[-J + 1:, 0] = np.inf
    for t in range(T - 1):
        tr[t + 1, 1:] = np.maximum(tr[t, 1:] + em[t, blank], tr[t, :-1] + em[t, tok[1:]])
    # backtrack: going from state (t, j) back to (t-1, j-1) means token j was EMITTED at frame t-1.
    # Only emission frames are returned (silence/blank frames belong to no word).
    t, j = T - 1, J - 1
    emits = []
    while j > 0:
        if t <= 0:
            return None
        stayed = tr[t - 1, j] + em[t - 1, blank]
        changed = tr[t - 1, j - 1] + em[t - 1, tok[j]]
        t -= 1
        if changed > stayed:
            emits.append((j, t))
            j -= 1
    return emits[::-1]


def _align_chunk(audio: np.ndarray, words: list[dict], t0: float) -> None:
    """Align `words` (in place) inside `audio`, which starts at t0 seconds."""
    vocab = _M["vocab"]
    blank, sep = vocab["<pad>"], vocab["|"]
    tokens, owner = [], []           # token ids, and which word each token belongs to (-1 = separator)
    idx = [i for i, w in enumerate(words) if _norm(w["word"])]
    for i in idx:
        tokens.append(sep)
        owner.append(-1)
        for ch in _norm(words[i]["word"]):
            if ch in vocab:
                tokens.append(vocab[ch])
                owner.append(i)
    if len(tokens) <= 1:
        return
    em = _emissions(audio)
    path = _viterbi(em, tokens, blank)
    if not path:
        return
    span: dict[int, list[int]] = {}
    for j, t in path:
        if owner[j] >= 0:
            span.setdefault(owner[j], []).append(t)
    for i, frames in span.items():
        # extend each letter over the frames where the model still hears it (CTC emits a letter on one
        # frame, the sound lasts longer): grow the end while that letter stays likely
        last = max(frames)
        tok_last = tokens[max(j for j, t in path if t == last)]
        while last + 1 < len(em) and np.exp(em[last + 1, tok_last]) > 0.3:
            last += 1
        s, e = t0 + min(frames) * FRAME, t0 + (last + 1) * FRAME
        heard = float(np.mean([np.exp(em[t, tokens[j]]) for j, t in path if owner[j] == i]))
        w = words[i]
        if heard < MIN_HEARD:  # the model doesn't hear this word (very quiet / whisper's guess): don't trust
            continue
        if abs(s - w["start"]) <= MAX_SHIFT and e > s:
            w["start"], w["end"], w["aligned"] = round(s, 3), round(e, 3), True


def align_words(audio: np.ndarray, words: list[dict], log=print) -> list[dict]:
    """Return `words` with exact start/end times (16 kHz mono float audio of the same file)."""
    if not words:
        return words
    _model()
    words = [dict(w) for w in words]
    # chunks of continuous speech (≤ 12 s) so each Viterbi pass is small and errors can't spread
    chunks, cur = [], [0]
    for i in range(1, len(words)):
        if words[i]["start"] - words[i - 1]["end"] > 1.5 or words[i]["end"] - words[cur[0]]["start"] > 12:
            chunks.append(cur)
            cur = []
        cur.append(i)
    chunks.append(cur)
    dur = len(audio) / SR
    for ch in chunks:
        a = max(0.0, words[ch[0]]["start"] - PAD)
        b = min(dur, words[ch[-1]]["end"] + PAD)
        part = [words[i] for i in ch]
        _align_chunk(audio[int(a * SR): int(b * SR)], part, a)
        for i, w in zip(ch, part):
            words[i] = w
    # words that couldn't be aligned (numbers, failures): fit between their aligned neighbours
    for i, w in enumerate(words):
        if not w.get("aligned"):
            lo = words[i - 1]["end"] if i else 0.0
            nxt = next((x for x in words[i + 1:] if x.get("aligned")), None)
            hi = nxt["start"] if nxt else w["end"]
            # placed right before the next heard word (a subtitle must never appear early)
            s = max(lo, min(w["start"], hi - 0.05), hi - 0.2)
            w["start"], w["end"] = round(s, 3), round(max(s + 0.05, hi - 0.01), 3)
    n = sum(bool(w.get("aligned")) for w in words)
    log(f"    aligned {n}/{len(words)} words to the audio")
    return words
