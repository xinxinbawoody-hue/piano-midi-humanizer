"""Generate a flat-velocity Pop Piano demo MIDI for instant before/after testing."""

from __future__ import annotations

import io
from typing import List, Tuple

import mido


def create_sample_pop_piano_midi(flat_velocity: int = 90, include_pedal: bool = True) -> bytes:
    """Create an 8-bar Pop Ballad piano piece (I-V-vi-IV) with flat robotic velocity."""
    tpb = 480
    mid = mido.MidiFile(type=1, ticks_per_beat=tpb)

    meta_track = mido.MidiTrack()
    rh_track = mido.MidiTrack()
    lh_track = mido.MidiTrack()
    mid.tracks.extend([meta_track, rh_track, lh_track])

    meta_track.append(mido.MetaMessage("track_name", name="Tempo & Meter", time=0))
    meta_track.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(76), time=0))
    meta_track.append(mido.MetaMessage("time_signature", numerator=4, denominator=4, time=0))
    meta_track.append(mido.MetaMessage("end_of_track", time=0))

    rh_track.append(mido.MetaMessage("track_name", name="Piano Right Hand", time=0))
    rh_track.append(mido.Message("program_change", program=0, channel=0, time=0))
    lh_track.append(mido.MetaMessage("track_name", name="Piano Left Hand", time=0))
    lh_track.append(mido.Message("program_change", program=0, channel=0, time=0))

    # Build event lists as (abs_tick, mido.Message)
    rh_events: List[Tuple[int, mido.Message]] = []
    lh_events: List[Tuple[int, mido.Message]] = []

    def add_note(
        events: List[Tuple[int, mido.Message]],
        pitch: int,
        start_beat: float,
        dur_beats: float,
    ) -> None:
        s_tick = int(round(start_beat * tpb))
        e_tick = int(round((start_beat + dur_beats) * tpb))
        events.append((s_tick, mido.Message("note_on", note=pitch, velocity=flat_velocity, channel=0, time=0)))
        events.append((e_tick, mido.Message("note_off", note=pitch, velocity=0, channel=0, time=0)))

    # 8 bars in C major: C -> G/B -> Am -> F -> C -> G -> F -> G
    # Left hand flowing 8th-note arpeggios + sustain pedal
    bars_lh = [
        [48, 55, 60, 64, 60, 55, 60, 64],  # C
        [47, 55, 59, 62, 59, 55, 59, 62],  # G/B
        [45, 52, 57, 60, 57, 52, 57, 60],  # Am
        [41, 48, 53, 57, 53, 48, 53, 57],  # F
        [48, 55, 60, 64, 67, 64, 60, 55],  # C (wider swell)
        [43, 50, 55, 59, 62, 59, 55, 50],  # G
        [41, 48, 53, 57, 60, 57, 53, 48],  # F
        [43, 50, 55, 59, 62, 67, 62, 59],  # G turnaround
    ]

    for bar_idx, pattern in enumerate(bars_lh):
        bar_beat = bar_idx * 4.0
        if include_pedal:
            # Sustain pedal down at bar start, lift slightly before next bar
            lh_events.append((int(bar_beat * tpb), mido.Message("control_change", control=64, value=127, channel=0, time=0)))
            lh_events.append((int((bar_beat + 3.85) * tpb), mido.Message("control_change", control=64, value=0, channel=0, time=0)))
        for step, pitch in enumerate(pattern):
            add_note(lh_events, pitch, bar_beat + step * 0.5, 0.48)

    # Right hand singing pop melody + occasional warm chord support
    # (pitch, start_beat, duration_beats)
    rh_melody = [
        # Phrase 1 (bars 0-3): gentle verse feel
        (76, 0.0, 1.0), (74, 1.0, 0.5), (72, 1.5, 1.5), (74, 3.0, 1.0),
        (74, 4.0, 1.5), (72, 5.5, 0.5), (71, 6.0, 1.5), (67, 7.5, 0.5),
        (72, 8.0, 1.0), (74, 9.0, 0.5), (76, 9.5, 1.5), (74, 11.0, 0.5), (72, 11.5, 0.5),
        (69, 12.0, 2.5), (72, 15.0, 0.5), (74, 15.5, 0.5),
        # Phrase 2 (bars 4-7): emotional lift & cadence
        (76, 16.0, 0.75), (79, 16.75, 0.75), (79, 17.5, 1.5), (76, 19.0, 0.5), (74, 19.5, 0.5),
        (74, 20.0, 1.5), (76, 21.5, 0.5), (74, 22.0, 1.0), (71, 23.0, 1.0),
        (72, 24.0, 1.0), (74, 25.0, 0.5), (76, 25.5, 1.0), (79, 26.5, 1.5),
        (74, 28.0, 2.0), (72, 30.0, 2.0),
    ]
    for pitch, sb, dur in rh_melody:
        add_note(rh_events, pitch, sb, dur)

    # Add light right-hand chord hits on strong bars (4-7) to test chord voicing separation
    rh_chords = [
        (16.0, [67, 72], 1.5),
        (20.0, [67, 71], 1.5),
        (24.0, [65, 69], 1.5),
        (28.0, [67, 71], 2.0),
    ]
    for sb, pitches, dur in rh_chords:
        for p in pitches:
            add_note(rh_events, p, sb, dur)

    def finalize_track(track: mido.MidiTrack, events: List[Tuple[int, mido.Message]]) -> None:
        # Sort note_off before note_on at identical tick
        events.sort(key=lambda item: (item[0], 0 if item[1].type == "note_off" else 1))
        last_tick = 0
        for abs_tick, msg in events:
            delta = max(0, abs_tick - last_tick)
            track.append(msg.copy(time=delta))
            last_tick = abs_tick
        track.append(mido.MetaMessage("end_of_track", time=0))

    finalize_track(rh_track, rh_events)
    finalize_track(lh_track, lh_events)

    out = io.BytesIO()
    mid.save(file=out)
    return out.getvalue()
