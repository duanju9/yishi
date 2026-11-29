"""本地中文 ASR：SenseVoiceSmall（funasr）+ VAD 分段，得到带时间戳的字幕。

模型不放项目目录：Windows 下 sentencepiece / ctranslate2 对非 ASCII 路径会失败，
默认放 C:\\Users\\<user>\\yishi-models。首次运行会自动下载（约 900MB）。
"""

from __future__ import annotations

import os
import re
import wave

_MODELS = {
    "asr": os.environ.get("YISHI_ASR_MODEL", r"C:\Users\DuanJu\yishi-models\sensevoice"),
    "vad": os.environ.get("YISHI_VAD_MODEL", "fsmn-vad"),
}
_MCACHE = os.environ.get("MODELSCOPE_CACHE", r"C:\Users\DuanJu\yishi-models\cache")
os.environ.setdefault("MODELSCOPE_CACHE", _MCACHE)

_cache: dict = {}

TAG = re.compile(r"<\|[^|]*\|>")
ENDS = "。？！?!；;…"


def available() -> bool:
    try:
        import funasr  # noqa: F401
        return True
    except Exception:
        return False


def _load(kind: str):
    if kind in _cache:
        return _cache[kind]
    from funasr import AutoModel
    if kind == "asr":
        m = AutoModel(model=_MODELS["asr"], device="cpu", disable_update=True)
    else:
        m = AutoModel(model=_MODELS["vad"], device="cpu", disable_update=True,
                      max_single_segment_time=30000)
    _cache[kind] = m
    return m


def clean(text: str) -> str:
    return TAG.sub("", text or "").strip()


def read_wav(path: str):
    with wave.open(path, "rb") as fh:
        sr = fh.getframerate()
        n = fh.getnframes()
        raw = fh.readframes(n)
    import numpy as np
    data = np.frombuffer(raw, dtype=np.int16).astype("float32") / 32768.0
    return data, sr


def vad_segments(wav: str) -> list[dict]:
    m = _load("vad")
    res = m.generate(input=wav, batch_size_s=300)
    out = []
    for item in res or []:
        for seg in item.get("value") or []:
            if isinstance(seg, (list, tuple)) and len(seg) == 2:
                out.append({"start": seg[0] / 1000.0, "end": seg[1] / 1000.0})
    return out


def transcribe(wav: str, on_progress=None) -> list[dict]:
    """返回 [{start, end, text}]，时间戳来自 VAD 分段 + 逐段识别。"""
    audio, sr = read_wav(wav)
    segs = vad_segments(wav)
    if not segs:
        return _fallback(wav)

    asr = _load("asr")
    import numpy as np
    cues = []
    total = len(segs)
    for i, s in enumerate(segs):
        a = int(max(0, s["start"]) * sr)
        b = int(min(len(audio) / sr, s["end"]) * sr)
        if b - a < sr * 0.25:
            continue
        chunk = audio[a:b]
        try:
            res = asr.generate(input=chunk, language="zh", use_itn=True)
            text = clean(res[0].get("text", "")) if res else ""
        except Exception:
            text = ""
        if text:
            cues.append({"start": round(s["start"], 2), "end": round(s["end"], 2), "text": text})
        if on_progress and (i % 5 == 0 or i == total - 1):
            on_progress(int((i + 1) / total * 100))
    return _merge(cues)


def _merge(cues: list[dict], max_len: int = 42) -> list[dict]:
    """把细碎的识别片段并成句子，保留首段时间与末段时间。"""
    out: list[dict] = []
    for c in cues:
        if out and not re.search(f"[{ENDS}]", out[-1]["text"]) and len(out[-1]["text"]) < max_len:
            out[-1]["text"] += c["text"]
            out[-1]["end"] = c["end"]
        else:
            out.append(dict(c))
    return [c for c in out if len(c["text"]) >= 2]


def _fallback(wav: str) -> list[dict]:
    """VAD 失败时整段识别，按标点切句并按字数分配时间（近似，会在 UI 标注）。"""
    asr = _load("asr")
    audio, sr = read_wav(wav)
    dur = len(audio) / sr
    res = asr.generate(input=wav, language="zh", use_itn=True)
    text = clean(res[0].get("text", "")) if res else ""
    parts = [p for p in re.split(r"(?<=[。？！?!])", text) if p.strip()]
    total = sum(len(p) for p in parts) or 1
    out, t = [], 0.0
    for p in parts:
        d = dur * len(p) / total
        out.append({"start": round(t, 2), "end": round(t + d, 2), "text": p.strip()})
        t += d
    return out
