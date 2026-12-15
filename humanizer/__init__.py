"""Piano MIDI Humanizer package tailored for Pop Piano expression."""

from .presets import POP_PRESETS, get_preset, list_presets
from .midi_io import (
    NoteEvent,
    ParsedMidi,
    PedalSegment,
    parse_midi_bytes,
    apply_velocities_to_midi_bytes,
    apply_humanization_to_midi_bytes,
    apply_full_edits_to_midi_bytes,
)
from .engine import HumanizeOptions, HumanizeResult, humanize_notes
from .pedal import PedalGenerationResult, generate_auto_pedal
from .sf2_renderer import DEFAULT_SF2_PATH, Sf2SoundFont, get_soundfont, render_midi_with_sf2
from .sample_midi import create_sample_pop_piano_midi

__all__ = [
    "POP_PRESETS",
    "get_preset",
    "list_presets",
    "NoteEvent",
    "ParsedMidi",
    "PedalSegment",
    "parse_midi_bytes",
    "apply_velocities_to_midi_bytes",
    "apply_humanization_to_midi_bytes",
    "apply_full_edits_to_midi_bytes",
    "HumanizeOptions",
    "HumanizeResult",
    "humanize_notes",
    "PedalGenerationResult",
    "generate_auto_pedal",
    "DEFAULT_SF2_PATH",
    "Sf2SoundFont",
    "get_soundfont",
    "render_midi_with_sf2",
    "create_sample_pop_piano_midi",
]
