"""Sparse phrases supply real intervals even when no phrase has eight beats."""

import json
from pathlib import Path

import numpy as np
import pytest

from src.core.beat_this_tracker import BeatThisGridError, analyze_beat_this_grid
from src.core.telknet_beat_grid_v12 import (
    MAX_FIXED_TEMPO_PHASE_ERROR_BEATS,
    _fit_sparse_observed_period,
    normalize_beat_grid,
)
from src.core.telknet_tempo_map import (
    MAX_VARIABLE_TEMPO_PHASE_ERROR_BEATS,
    tempo_map_max_phase_error,
)


@pytest.mark.parametrize("mode", ["fixed_auto", "fixed_manual", "adaptive"])
def test_three_short_phrases_establish_tempo_without_counting_silence(mode):
    beats = [start + i * 0.5 for start in (0.1, 20.1, 40.1) for i in range(4)]
    info = analyze_beat_this_grid(
        beats, [], tempo_mode=mode, manual_bpm=100 if mode == "fixed_manual" else None
    )
    assert info.bpm == pytest.approx(100 if mode == "fixed_manual" else 120)
    if mode == "fixed_manual":
        assert info.source_bpm == pytest.approx(120)


@pytest.mark.parametrize("bpm", [83.7, 113.3, 128.4, 157.2])
def test_quantized_short_phrases_pool_observations_without_median_selection_bias(bpm):
    period = 60 / bpm
    # Vary frame phase and gap length independently; gaps have no known ordinal.
    beats = np.concatenate(
        [
            np.round((start + np.arange(5) * period) / 0.02) * 0.02
            for start in (0.17, 20.33, 57.59, 103.81, 155.23, 213.49, 267.73, 303.91)
        ]
    )
    fitted = _fit_sparse_observed_period(beats, float(np.median(np.diff(beats))))
    assert 60 / fitted == pytest.approx(bpm, rel=0.004)


def test_long_silences_cannot_replace_missing_interval_evidence():
    beats = [start + i * 0.5 for start in (0.1, 80.1) for i in range(4)]
    with pytest.raises(RuntimeError, match="observed beat intervals"):
        _fit_sparse_observed_period(beats, 0.5)


def test_inconsistent_short_phrase_tempos_still_fail():
    beats = [start + offset for start in (0.0, 20.0, 40.0) for offset in (0.0, 0.4, 1.0, 1.4)]
    with pytest.raises(RuntimeError, match="consistent tempo"):
        _fit_sparse_observed_period(beats, 0.5)


def _rubato_with_pause():
    # Two continuous tempo ramps on final0's 20 ms frame grid, separated by silence.
    periods = np.linspace(0.40, 0.56, 48)
    beats = np.r_[0.0, np.cumsum(periods), 57.6, 57.6 + np.cumsum(periods[::-1])]
    return (np.round(beats / 0.02) * 0.02).tolist()


def test_long_gap_does_not_require_constant_tempo_inside_a_rubato_phrase():
    beats = _rubato_with_pause()
    grid = normalize_beat_grid(beats)
    assert grid.raw_beat_times == tuple(beats)
    assert grid.missing_beats_interpolated == 71
    assert grid.beat_times[:49] == pytest.approx(beats[:49])
    assert grid.beat_times[-49:] == pytest.approx(beats[-49:])

    info = analyze_beat_this_grid(beats, [], tempo_mode="adaptive")
    assert info.fixed_tempo_reliable is False and info.tempo_warning
    assert info.bpm == pytest.approx(125.0)
    assert info.time_signature is None
    assert info.tempo_map[0][1] > 135
    assert min(bpm for _, bpm in info.tempo_map) < 110
    assert info.tempo_map[-1][1] > 135
    assert tempo_map_max_phase_error(info.beat_times, info.tempo_map) <= (
        MAX_VARIABLE_TEMPO_PHASE_ERROR_BEATS + 1e-8
    )


@pytest.mark.parametrize("mode", ["fixed_auto", "fixed_manual"])
def test_rubato_with_gap_preserves_explicit_fixed_output(mode):
    manual = 100.0 if mode == "fixed_manual" else None
    info = analyze_beat_this_grid(_rubato_with_pause(), [], tempo_mode=mode, manual_bpm=manual)
    assert info.fixed_tempo_reliable is False and info.tempo_warning
    assert info.tempo_map == []
    assert info.bpm == pytest.approx(manual or 125.0)
    if manual is None:
        assert info.source_bpm is None
    else:
        assert info.source_bpm == pytest.approx(125.0)


@pytest.mark.parametrize("period", [0.4444, 0.5])
def test_near_constant_clock_is_calibrated_even_when_fixed_tempo_is_unreliable(period):
    # Rounding 444.4 ms to 440 ms drifts by four beats. At 500 ms the
    # clock meets the 40 ms gate but still has measurable local variation.
    ordinals = np.r_[0:130, 145:400]
    times = 0.1 + ordinals * period + 0.04 * np.sin(2 * np.pi * ordinals / 90)
    beats = (np.round(times / 0.02) * 0.02).tolist()
    auto = analyze_beat_this_grid(beats, [], tempo_mode="fixed_auto")
    assert auto.bpm == pytest.approx(60 / period, abs=0.01)
    assert auto.fixed_tempo_reliable is False
    assert auto.tempo_map == []
    assert tempo_map_max_phase_error(auto.beat_times, [(0.0, auto.bpm)]) <= (
        MAX_FIXED_TEMPO_PHASE_ERROR_BEATS
    )
    manual = analyze_beat_this_grid(beats, [], tempo_mode="fixed_manual", manual_bpm=97.5)
    assert manual.source_bpm == auto.bpm
    assert manual.bpm == 97.5
    adaptive = analyze_beat_this_grid(beats, [], tempo_mode="adaptive")
    assert adaptive.bpm == auto.bpm
    assert adaptive.tempo_map
    assert tempo_map_max_phase_error(adaptive.beat_times, adaptive.tempo_map) <= (
        MAX_VARIABLE_TEMPO_PHASE_ERROR_BEATS + 1e-8
    )


@pytest.mark.parametrize("period", [0.21, 1.9])
def test_local_tempo_outside_reviewed_range_fails_even_when_mean_is_valid(period):
    times = np.cumsum(period * np.linspace(0.87, 1.13, 96))
    times[48:] += 16 * period
    beats = (np.round(times / 0.02) * 0.02).tolist()
    with pytest.raises(BeatThisGridError, match="consistent tempo"):
        analyze_beat_this_grid(beats, [], tempo_mode="adaptive")


def test_long_erratic_phrases_cannot_pass_as_expressive_timing():
    intervals = np.tile([0.38, 0.62, 0.5], 16)
    beats = np.r_[0.0, np.cumsum(intervals), 60.0, 60.0 + np.cumsum(intervals)]
    with pytest.raises(BeatThisGridError, match="consistent tempo"):
        analyze_beat_this_grid(beats, [], tempo_mode="adaptive")


def test_short_erratic_phrases_still_contribute_to_local_error():
    erratic = np.array([0.0, 0.38, 1.0, 1.38, 2.0, 2.38])
    beats = np.r_[np.arange(80) * 0.5, np.concatenate([60 + 10 * i + erratic for i in range(6)])]
    with pytest.raises(BeatThisGridError, match="consistent tempo"):
        analyze_beat_this_grid(beats, [], tempo_mode="adaptive")


def test_one_coherent_run_cannot_validate_many_isolated_detections():
    beats = _rubato_with_pause()[:49]
    # Each pair is separated from the next by an ambiguous 1.5-beat interval.
    beats.extend(60 + 1.2 * pair + offset for pair in range(40) for offset in (0.0, 0.48))
    with pytest.raises(BeatThisGridError, match="consistent tempo"):
        analyze_beat_this_grid(beats, [], tempo_mode="adaptive")


@pytest.mark.parametrize("second_period", [0.52, 0.55, 0.6])
def test_observed_tempo_changes_across_a_gap_remain_supported(second_period):
    beats = [
        start + i * period
        for start, period in ((0.0, 0.5), (60.0, second_period))
        for i in range(30)
    ]
    info = analyze_beat_this_grid(beats, [])
    assert 60 / second_period <= info.bpm <= 120
    assert info.fixed_tempo_reliable is False
    assert info.tempo_warning


def test_real_sparse_piano_detection_retains_its_uncertainty():
    # Real final0 output from a 241 s piano recording gated to 3 s / 12 s.
    # The ungated recording measured 121.9195 BPM; this is not human beat truth.
    beats = json.loads((Path(__file__).parent / "fixtures/sparse_piano_phrases.json").read_text())
    info = analyze_beat_this_grid(beats, [])
    assert len(beats) == 146
    assert info.bpm == pytest.approx(121.9195, abs=0.7)
    assert info.fixed_tempo_reliable is False
    assert info.tempo_warning
