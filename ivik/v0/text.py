"""Language-aware tokenization, segmentation, and adjacent-turn context framing for IVIK V0.

For conversation sources, ``extract_context`` implements a lightweight initial
heuristic: the matching turn plus the immediately preceding and/or immediately
following turn whenever that adjacent turn has a different speaker label.
This is not the role-aware ask / final-report / next-user-turn ("funes")
exchange frame evaluated in Experiment 008, and makes no claim to Experiment
008's measured effect sizes.
"""

from dataclasses import dataclass
from typing import List, Optional, Tuple
import unicodedata


def _is_cjk_char(ch: str) -> bool:
    """Return True if ch is a Han, Hiragana, Katakana, or Hangul character."""
    code = ord(ch)
    return (
        # Hangul Jamo
        0x1100 <= code <= 0x11FF
        # CJK symbols/iteration marks that are alnum (々, 〇, 〻)
        or code in (0x3005, 0x3007, 0x303B)
        # Hiragana & Katakana (including prolonged sound mark)
        or 0x3040 <= code <= 0x30FF
        # Hangul Compatibility Jamo
        or 0x3130 <= code <= 0x318F
        # Katakana Phonetic Extensions
        or 0x31F0 <= code <= 0x31FF
        # CJK Unified Ideographs Extension A
        or 0x3400 <= code <= 0x4DBF
        # CJK Unified Ideographs
        or 0x4E00 <= code <= 0x9FFF
        # Hangul Jamo Extended-A
        or 0xA960 <= code <= 0xA97F
        # Hangul Syllables
        or 0xAC00 <= code <= 0xD7AF
        # Hangul Jamo Extended-B
        or 0xD7B0 <= code <= 0xD7FF
        # CJK Compatibility Ideographs
        or 0xF900 <= code <= 0xFAFF
        # Kana Supplement / Extended-A / Small Kana Extension
        or 0x1B000 <= code <= 0x1B16F
        # CJK Unified Ideographs Extensions B-F
        or 0x20000 <= code <= 0x2EBEF
        # CJK Compatibility Ideographs Supplement
        or 0x2F800 <= code <= 0x2FA1F
        # CJK Unified Ideographs Extensions G-H
        or 0x30000 <= code <= 0x323AF
    )


def tokenize(text: str) -> List[str]:
    """Tokenize text using NFKC + casefold, single-char CJK, and alnum runs."""
    normalized = unicodedata.normalize("NFKC", text).casefold()
    tokens: List[str] = []
    buf: List[str] = []

    for ch in normalized:
        if not ch.isalnum():
            if buf:
                tokens.append("".join(buf))
                buf.clear()
            continue
        if _is_cjk_char(ch):
            if buf:
                tokens.append("".join(buf))
                buf.clear()
            tokens.append(ch)
        else:
            buf.append(ch)

    if buf:
        tokens.append("".join(buf))

    return tokens


@dataclass(frozen=True)
class Segment:
    """A retrievable segment of a source revision."""

    start_line: int
    end_line: int
    text: str
    speaker: Optional[str] = None
    turn_index: Optional[int] = None


def segment_text(text: str, kind: str) -> List[Segment]:
    """Segment revision text into document paragraphs or conversation turns."""
    lines = text.splitlines()
    segments: List[Segment] = []

    if kind == "conversation":
        turn_idx = 0
        for lineno, line in enumerate(lines, 1):
            if not line.strip():
                continue
            speaker: Optional[str] = None
            if ": " in line:
                speaker = line.split(": ", 1)[0]
            segments.append(
                Segment(
                    start_line=lineno,
                    end_line=lineno,
                    text=line,
                    speaker=speaker,
                    turn_index=turn_idx,
                )
            )
            turn_idx += 1
        return segments

    # Document: maximal runs of non-blank lines.
    run_start: Optional[int] = None
    run_lines: List[str] = []
    for lineno, line in enumerate(lines, 1):
        if line.strip():
            if run_start is None:
                run_start = lineno
            run_lines.append(line)
        else:
            if run_start is not None:
                segments.append(
                    Segment(
                        start_line=run_start,
                        end_line=lineno - 1,
                        text="\n".join(run_lines),
                    )
                )
                run_start = None
                run_lines = []

    if run_start is not None:
        segments.append(
            Segment(
                start_line=run_start,
                end_line=len(lines),
                text="\n".join(run_lines),
            )
        )

    return segments


def extract_context(
    text: str,
    kind: str,
    start_line: int,
    end_line: int,
    turn_index: Optional[int] = None,
) -> Tuple[int, int, List[Tuple[int, str]]]:
    """Return (context_start_line, context_end_line, [(lineno, line_text), ...]).

    For documents, context is the segment lines start_line..end_line.
    For conversations, context uses an adjacent-turn different-speaker heuristic:
    the hit turn plus the immediately preceding turn and immediately following
    turn when their speaker label differs from the hit turn's speaker. This
    heuristic does not infer user/assistant/tool roles and is distinct from the
    role-aware ask/report/next-user-turn frame evaluated in Experiment 008 (no
    Experiment 008 effect sizes are claimed for it).
    """
    lines = text.splitlines()

    if kind != "conversation":
        ctx_lines = [
            (lineno, lines[lineno - 1])
            for lineno in range(start_line, end_line + 1)
        ]
        return (start_line, end_line, ctx_lines)

    turns = segment_text(text, "conversation")
    idx = turn_index
    if idx is None or not (0 <= idx < len(turns)) or turns[idx].start_line != start_line:
        idx = None
        for i, seg in enumerate(turns):
            if seg.start_line == start_line:
                idx = i
                break
    if idx is None:
        ctx_lines = [(start_line, lines[start_line - 1])]
        return (start_line, start_line, ctx_lines)

    hit_turn = turns[idx]
    selected: List[Segment] = []
    if idx > 0 and turns[idx - 1].speaker != hit_turn.speaker:
        selected.append(turns[idx - 1])
    selected.append(hit_turn)
    if idx + 1 < len(turns) and turns[idx + 1].speaker != hit_turn.speaker:
        selected.append(turns[idx + 1])

    ctx_lines = [(seg.start_line, seg.text) for seg in selected]
    return (ctx_lines[0][0], ctx_lines[-1][0], ctx_lines)
