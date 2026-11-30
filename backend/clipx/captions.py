"""Build word-by-word highlighted captions as ASS subtitles (burned in by ffmpeg)."""
from __future__ import annotations
from .models import Segment, Word

# ASS colours are &HAABBGGRR
STYLES = {
    "bold": dict(font="Arial", size=0.062, primary="&H00FFFFFF", active="&H0000E5FF", outline="&H00000000",
                 outline_w=0.006, bold=1, upper=True),
    "minimal": dict(font="Arial", size=0.045, primary="&H00FFFFFF", active="&H00FFFFFF", outline="&H80000000",
                    outline_w=0.003, bold=0, upper=False),
    "neon": dict(font="Arial", size=0.058, primary="&H00FFFFFF", active="&H00FF5CFF", outline="&H00FF8800",
                 outline_w=0.007, bold=1, upper=True),
}
ASPECTS = {"9:16": (1080, 1920), "1:1": (1080, 1080), "16:9": (1920, 1080), "4:5": (1080, 1350)}


def _ts(t: float) -> str:
    t = max(0.0, t)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def _esc(text: str) -> str:
    return text.replace("\\", "").replace("{", "(").replace("}", ")").replace("\n", " ")


def clip_words(segments: list[Segment], start: float, end: float) -> list[Word]:
    """Words inside [start, end], re-timed relative to clip start. Falls back to even
    spacing within a segment if the transcriber gave no word timestamps."""
    out: list[Word] = []
    for seg in segments:
        if seg.end <= start or seg.start >= end:
            continue
        words = seg.words
        if not words:
            toks = seg.text.split()
            if not toks:
                continue
            step = (seg.end - seg.start) / len(toks)
            words = [Word(seg.start + i * step, seg.start + (i + 1) * step, t) for i, t in enumerate(toks)]
        for w in words:
            if w.end > start and w.start < end:
                out.append(Word(max(w.start, start) - start, min(w.end, end) - start, w.text))
    return out


def group_words(words: list[Word], max_words: int = 3, max_gap: float = 0.8) -> list[list[Word]]:
    groups: list[list[Word]] = []
    cur: list[Word] = []
    for w in words:
        if cur and (len(cur) >= max_words or w.start - cur[-1].end > max_gap
                    or cur[-1].text.endswith((".", "?", "!"))):
            groups.append(cur)
            cur = []
        cur.append(w)
    if cur:
        groups.append(cur)
    return groups


def build_ass(words: list[Word], style: str = "bold", aspect: str = "9:16") -> str:
    st = STYLES.get(style, STYLES["bold"])
    w, h = ASPECTS.get(aspect, ASPECTS["9:16"])
    size = int(h * st["size"]) if aspect != "16:9" else int(h * st["size"] * 1.15)
    outline = max(1, int(h * st["outline_w"]))
    margin_v = int(h * (0.22 if aspect in ("9:16", "4:5") else 0.08))
    head = (
        "[Script Info]\nScriptType: v4.00+\n"
        f"PlayResX: {w}\nPlayResY: {h}\nWrapStyle: 0\nScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Default,{st['font']},{size},{st['primary']},{st['primary']},{st['outline']},&H64000000,"
        f"{st['bold']},0,0,0,100,100,0,0,1,{outline},2,2,60,60,{margin_v},1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    lines = []
    for grp in group_words(words):
        for i, active in enumerate(grp):
            start = active.start
            end = grp[i + 1].start if i + 1 < len(grp) else max(active.end, active.start + 0.15)
            parts = []
            for j, wd in enumerate(grp):
                t = _esc(wd.text.upper() if st["upper"] else wd.text)
                if j == i:
                    parts.append(f"{{\\c{st['active']}\\fscx110\\fscy110}}{t}{{\\c{st['primary']}\\fscx100\\fscy100}}")
                else:
                    parts.append(t)
            lines.append(f"Dialogue: 0,{_ts(start)},{_ts(end)},Default,,0,0,0,,{' '.join(parts)}")
    return head + "\n".join(lines) + "\n"
