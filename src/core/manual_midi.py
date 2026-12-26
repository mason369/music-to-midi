"""Direct transcription routes for standalone audio files and GUI probes."""

from __future__ import annotations


from src.models.data_models import (
    Config,
    MultiInstrumentModel,
    MuscriptorModel,
    ProcessingMode,
)
from src.models.muscriptor_instruments import validate_muscriptor_instruments

# Keep the original route id as the Large compatibility route so existing
# result directories and saved track state remain valid.
MIDI_ROUTE_MUSCRIPTOR = MultiInstrumentModel.MUSCRIPTOR.value
MIDI_ROUTE_MUSCRIPTOR_MEDIUM = (
    f"{MultiInstrumentModel.MUSCRIPTOR.value}:{MuscriptorModel.MEDIUM.value}"
)
MIDI_ROUTE_MUSCRIPTOR_SMALL = (
    f"{MultiInstrumentModel.MUSCRIPTOR.value}:{MuscriptorModel.SMALL.value}"
)
MIDI_ROUTE_PIANO_TRANSKUN = ProcessingMode.PIANO_TRANSKUN.value
MIDI_ROUTE_PIANO_TRANSKUN_V2_AUG = ProcessingMode.PIANO_TRANSKUN_V2_AUG.value
MIDI_ROUTE_PIANO_ARIA_AMT = ProcessingMode.PIANO_ARIA_AMT.value
MIDI_ROUTE_PIANO_BYTEDANCE_PEDAL = ProcessingMode.PIANO_BYTEDANCE_PEDAL.value

MUSCRIPTOR_MANUAL_ROUTES = (
    MIDI_ROUTE_MUSCRIPTOR,
    MIDI_ROUTE_MUSCRIPTOR_MEDIUM,
    MIDI_ROUTE_MUSCRIPTOR_SMALL,
)

MANUAL_MIDI_ROUTES = (
    *MUSCRIPTOR_MANUAL_ROUTES,
    ProcessingMode.DETTATO.value,
    MIDI_ROUTE_PIANO_TRANSKUN,
    MIDI_ROUTE_PIANO_TRANSKUN_V2_AUG,
    MIDI_ROUTE_PIANO_ARIA_AMT,
    MIDI_ROUTE_PIANO_BYTEDANCE_PEDAL,
)


def is_muscriptor_midi_route(route: str) -> bool:
    return str(route) in MUSCRIPTOR_MANUAL_ROUTES


def muscriptor_model_for_route(route: str) -> str:
    normalized = str(route)
    if normalized == MIDI_ROUTE_MUSCRIPTOR:
        return MuscriptorModel.LARGE.value
    if normalized == MIDI_ROUTE_MUSCRIPTOR_MEDIUM:
        return MuscriptorModel.MEDIUM.value
    if normalized == MIDI_ROUTE_MUSCRIPTOR_SMALL:
        return MuscriptorModel.SMALL.value
    raise ValueError(f"Not a MuScriptor MIDI route: {normalized!r}")


def _validate_manual_midi_route(route: str) -> str:
    normalized = str(route)
    if normalized not in MANUAL_MIDI_ROUTES:
        raise ValueError(f"Unsupported manual MIDI route: {normalized!r}")
    return normalized


def build_manual_midi_config(
    base_config: Config,
    route: str,
    *,
    muscriptor_instruments: list[str] | None = None,
) -> Config:
    """Build an isolated direct-transcription config for one selected WAV."""
    selected_route = _validate_manual_midi_route(route)
    config = Config.from_dict(base_config.to_dict())
    # A selection belongs only to the clicked MuScriptor route. Never leak a
    # previous direct-job constraint into a piano backend.
    config.muscriptor_instruments = []

    if is_muscriptor_midi_route(selected_route):
        config.processing_mode = ProcessingMode.SMART.value
        config.transcription_backend = MultiInstrumentModel.MUSCRIPTOR.value
        config.multi_instrument_model = MultiInstrumentModel.MUSCRIPTOR.value
        config.muscriptor_model = muscriptor_model_for_route(selected_route)
        config.muscriptor_instruments = validate_muscriptor_instruments(
            muscriptor_instruments or []
        )
    else:
        config.processing_mode = selected_route
        config.transcription_backend = (
            MultiInstrumentModel.DETTATO.value if selected_route == ProcessingMode.DETTATO.value
            else MultiInstrumentModel.MUSCRIPTOR.value
        )

    config.validate()
    return config
