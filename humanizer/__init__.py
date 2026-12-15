"""Piano MIDI Humanizer package tailored for Pop Piano expression."""

from .presets import POP_PRESETS, get_preset, list_presets
from .midi_io import NoteEvent, ParsedMidi, parse_midi_bytes, apply_velocities_to_midi_bytes
from .engine import HumanizeOptions, HumanizeResult, humanize_notes
from .sample_midi import create_sample_pop_piano_midi

__all__ = [
    "POP_PRESETS",
    "get_preset",
    "list_presets",
    "NoteEvent",
    "ParsedMidi",
    "parse_midi_bytes",
    "apply_velocities_to_midi_bytes",
    "HumanizeOptions",
    "HumanizeResult",
    "humanize_notes",
    "create_sample_pop_piano_midi",
]
