"""SoundFont monitoring audio from native chord intervals, independent of MIDI exports."""

from __future__ import annotations

import math
import statistics
import tempfile
from pathlib import Path

import mido
import numpy as np
import soundfile as sf

from src.core.midi_chords import MidiChord, read_chord_record
from src.core.muscriptor_result_assets import render_midi_audio_export
from src.i18n.translator import t

CHORD_SAMPLE_RATE = 44_100
CHORD_MAX_VOLUME = 200
CHORD_DEFAULT_VOLUME = 100
_MONITOR_RMS = 10 ** (-18 / 20)
_MONITOR_PEAK = 0.475
_EDGE_FRAMES = 220


def chord_midi(chords: tuple[MidiChord, ...], frames: int, offset: float = 0.0, *, bpm=None):
    """Use native intervals. Monitoring uses frame ticks, files use musical ticks."""
    if frames <= 0 or not math.isfinite(offset):
        raise ValueError("Chord monitoring requires a positive duration and finite offset")
    events = []
    intervals = []
    previous_end = 0.0
    for chord in chords:
        if (
            not math.isfinite(chord.start)
            or not math.isfinite(chord.end)
            or chord.start < previous_end - 1e-9
            or chord.end <= chord.start
        ):
            raise ValueError("Chord intervals must be finite, ordered and non-overlapping")
        previous_end = chord.end
        start = max(0, round((chord.start + offset) * CHORD_SAMPLE_RATE))
        end = min(frames, round((chord.end + offset) * CHORD_SAMPLE_RATE))
        if not chord.pitches or start >= end:
            continue
        intervals.append((start, end))
        for pitch in chord.pitches:
            events.append((start, 1, mido.Message("note_on", note=pitch, velocity=82)))
            events.append((end, 0, mido.Message("note_off", note=pitch, velocity=0)))
    tempo = 500_000 if bpm is None else mido.bpm2tempo(bpm)
    midi = mido.MidiFile(ticks_per_beat=22_050 if bpm is None else 960)

    def tick(frame):
        if bpm is None:
            return frame
        return round(mido.second2tick(frame / CHORD_SAMPLE_RATE, midi.ticks_per_beat, tempo))

    track = mido.MidiTrack(
        [mido.MetaMessage("set_tempo", tempo=tempo), mido.Message("program_change", program=0)]
    )
    if bpm is not None:
        track.name = "Tsumugi-Chords"
    midi.tracks.append(track)
    previous = 0
    for frame, _, message in sorted(events, key=lambda event: (event[0], event[1])):
        current = tick(frame)
        track.append(message.copy(time=current - previous))
        previous = current
    track.append(mido.MetaMessage("end_of_track", time=tick(frames) - previous))
    return midi, intervals


def _chord_grid_times(times, frame_seconds):
    # SheetSage2's sub-frame offset can place the first beat up to one
    # frame before sample zero. Only the piano-roll grid starts at zero.
    grid = list(times)
    if grid and -frame_seconds <= grid[0] < 0:
        grid[0] = 0.0
    if any(not math.isfinite(value) or value < 0 for value in grid) or any(
        right <= left for left, right in zip(grid, grid[1:])
    ):
        raise ValueError(t("muscriptor_result.errors.beats"))
    return grid


def write_chord_midi(record, destination, *, cancel_check=lambda: False):
    """Save the model's native voicings and intervals as a standalone MIDI."""
    from src.models.data_models import BeatInfo
    from src.utils.midi_output import (
        publish_midi_output,
        remove_temporary_midi,
        unique_midi_temp_path,
    )

    chords = read_chord_record(record)
    beats = record["beats"]
    gaps = [end - start for start, end in zip(beats, beats[1:])]
    if any(not math.isfinite(gap) or gap <= 0 for gap in gaps):
        raise ValueError(t("muscriptor_result.errors.beats"))
    beat_info = None
    if gaps:
        frame_seconds = float(record["frame_seconds"])
        beat_info = BeatInfo(
            60 / statistics.median(gaps),
            _chord_grid_times(beats, frame_seconds),
            _chord_grid_times(record["downbeats"] or (), frame_seconds),
        )
    frames = max(1, round(record["duration"] * CHORD_SAMPLE_RATE))
    midi, _ = chord_midi(chords, frames, bpm=beat_info.bpm if beat_info else 120)
    temporary = unique_midi_temp_path(destination, "chords")
    try:
        midi.save(temporary)
        if cancel_check():
            raise InterruptedError("Chord conversion cancelled")
        publish_midi_output(temporary, destination, "Tsumugi-Chords")
    finally:
        remove_temporary_midi(temporary)
    notes = sum(message.type == "note_on" for message in midi.tracks[0])
    return beat_info, notes


def render_chord_pcm(
    chords: tuple[MidiChord, ...],
    frames: int,
    cache: Path,
    *,
    offset: float = 0.0,
    selection=None,
    cancel_check=None,
) -> np.ndarray:
    """Render stereo PCM at 100%; leave headroom for the full 200% control range."""
    cancelled = cancel_check or (lambda: False)

    def checkpoint():
        if cancelled():
            raise InterruptedError("Chord audio rendering cancelled")

    checkpoint()
    midi, intervals = chord_midi(chords, frames, offset)
    samples = np.zeros((frames, 2), dtype="float32")
    if not intervals:
        samples.setflags(write=False)
        return samples
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="chord-render-", dir=cache) as directory:
        source = Path(directory) / "chords.mid"
        wave = Path(directory) / "chords.wav"
        midi.save(source)
        render_midi_audio_export(
            source, wave, "pcm16_44100", cancel_check=cancelled, soundfont_selection=selection
        )
        checkpoint()
        with sf.SoundFile(wave) as audio:
            if audio.samplerate != CHORD_SAMPLE_RATE or audio.channels not in (1, 2):
                raise RuntimeError("Chord renderer returned an unsupported PCM format")
            for start, end in intervals:
                checkpoint()
                if end > audio.frames:
                    raise RuntimeError("Chord renderer truncated a native chord interval")
                audio.seek(start)
                block = audio.read(end - start, dtype="float32", always_2d=True)
                edge = min(_EDGE_FRAMES, len(block) // 2)
                if edge:
                    fade = np.linspace(0, 1, edge, dtype="float32")[:, None]
                    block[:edge] *= fade
                    block[-edge:] *= fade[::-1]
                samples[start:end] = block
    if not np.isfinite(samples).all():
        raise RuntimeError("Chord renderer returned non-finite audio")
    peak = float(np.max(np.abs(samples)))
    active_frames = sum(end - start for start, end in intervals)
    energy = sum(
        float(np.einsum("ij,ij->", block, block, dtype="float64"))
        for block in np.array_split(samples, max(1, frames // CHORD_SAMPLE_RATE))
    )
    rms = math.sqrt(energy / (active_frames * 2))
    if rms <= 1e-8 or peak <= 1e-8:
        raise RuntimeError("SoundFont produced silent chord monitoring audio")
    samples *= min(_MONITOR_RMS / rms, _MONITOR_PEAK / peak)
    checkpoint()
    samples.setflags(write=False)
    return samples
