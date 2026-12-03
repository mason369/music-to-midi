"""Source-audio chord intervals, Harte labels and audition voicings."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, replace

QUALITIES = {
    "5": (0, 7),
    "maj": (0, 4, 7),
    "min": (0, 3, 7),
    "dim": (0, 3, 6),
    "aug": (0, 4, 8),
    "maj7": (0, 4, 7, 11),
    "min7": (0, 3, 7, 10),
    "7": (0, 4, 7, 10),
    "dim7": (0, 3, 6, 9),
    "hdim7": (0, 3, 6, 10),
    "minmaj7": (0, 3, 7, 11),
    "maj6": (0, 4, 7, 9),
    "min6": (0, 3, 7, 9),
    "sus2": (0, 2, 7),
    "sus4": (0, 5, 7),
}
ROOTS = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


@dataclass(frozen=True)
class MidiChord:
    start: float
    end: float
    label: str
    pitches: tuple[int, ...]
    symbol: str = ""


def chord_pitches(label: str) -> tuple[int, ...]:
    if label in {"N", "X"}:
        return ()
    match = re.fullmatch(
        r"([A-G])([#b]*)(?::([A-Za-z0-9]+)(?:\(([^()]+)\))?)?(?:/([#b]*)([1-7]))?", label
    )
    if not match or (match[3] or "maj") not in QUALITIES:
        raise ValueError(f"Unsupported chord label: {label!r}")
    root = (ROOTS[match[1]] + match[2].count("#") - match[2].count("b")) % 12
    intervals = set(QUALITIES[match[3] or "maj"])
    if match[4]:
        for token in match[4].split(","):
            degree = re.fullmatch(r"(\*?)([#b]?)([1-9]|1[0-3])", token)
            if not degree:
                raise ValueError(f"Unsupported chord degree: {token!r}")
            octave, index = divmod(int(degree[3]) - 1, 7)
            interval = 12 * octave + (0, 2, 4, 5, 7, 9, 11)[index]
            interval += degree[2].count("#") - degree[2].count("b")
            if degree[1]:
                intervals.discard(interval)
            else:
                intervals.add(interval)
    notes = {60 + root + interval for interval in intervals}
    if match[6]:
        bass = (0, 2, 4, 5, 7, 9, 11)[int(match[6]) - 1]
        bass += match[5].count("#") - match[5].count("b")
        notes.add(48 + (root + bass) % 12)
    return tuple(sorted(notes))


def read_chord_record(record: dict) -> tuple[MidiChord, ...]:
    """Reject wrong identities, gaps, truncation and fabricated model output."""
    from src.utils.tsumugi_runtime import CHECKPOINT_SHA256, SOURCE_REVISION, RECIPE_ID

    if (
        record.get("id") != "tsumugi_chords"
        or record.get("recipe") != RECIPE_ID
        or record.get("source_revision") != SOURCE_REVISION
        or record.get("checkpoint_sha256") != CHECKPOINT_SHA256
    ):
        raise ValueError("Tsumugi-Chords model identity mismatch")
    duration, step = float(record["duration"]), float(record["frame_seconds"])
    if not math.isfinite(duration) or not 0 < duration <= 14400 or step != 1 / 25:
        raise ValueError("Invalid chord duration or frame size")
    segments = record.get("segments")
    if not isinstance(segments, list) or not 0 < len(segments) <= 250000:
        raise ValueError("Missing or excessive chord segments")
    result = []
    previous = 0.0
    for segment in segments:
        start, end, label = float(segment["start"]), float(segment["end"]), segment["label"]
        if (
            not math.isfinite(start)
            or not math.isfinite(end)
            or start < 0
            or end <= start
            or not math.isclose(start, previous, abs_tol=1e-6)
            or end > duration + step
            or not isinstance(label, str)
        ):
            raise ValueError("Invalid chord interval")
        symbol = segment.get("symbol")
        if not isinstance(symbol, str) or not symbol:
            raise ValueError("Missing chord symbol")
        pitches = chord_pitches(label)
        if start < duration:
            result.append(MidiChord(start, min(end, duration), label, pitches, symbol))
        previous = end
    if not result or duration - result[-1].end > step * 1.5:
        raise ValueError("Incomplete chord prediction")
    return tuple(result)


def split_chords_at_bars(chords, reference_bpm, time_signature=(4, 4)):
    """Split display rectangles only; never quantize native chord boundaries."""
    from src.core.midi_tempo import validated_midi_bpm, validated_midi_time_signature

    bpm = validated_midi_bpm(reference_bpm, "chord reference")
    numerator, denominator = validated_midi_time_signature(time_signature)
    bar = 60.0 / bpm * 4.0 / denominator * numerator
    result = []
    for chord in chords:
        start = chord.start
        boundary = (math.floor(start / bar + 1e-9) + 1) * bar
        while boundary < chord.end - 1e-9:
            result.append(replace(chord, start=start, end=boundary))
            start, boundary = boundary, boundary + bar
        result.append(replace(chord, start=start))
    return tuple(result)
