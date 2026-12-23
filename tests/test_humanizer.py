"""Unit and integration tests for Pop Piano MIDI Humanizer."""

from __future__ import annotations

import base64
import io
import json
import math
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

import mido
import numpy as np
import requests

from app import create_server, create_server_on_free_port, is_same_app_running
from humanizer.ai_director import AiConfig, analyze_sections_locally, analyze_sections_with_ai
from humanizer.engine import HumanizeOptions, humanize_notes
from humanizer.midi_io import (
    apply_full_edits_to_midi_bytes,
    apply_humanization_to_midi_bytes,
    apply_velocities_to_midi_bytes,
    parse_midi_bytes,
)
from humanizer.pedal import generate_auto_pedal
from humanizer.presets import POP_PRESETS
from humanizer.sample_midi import create_sample_pop_piano_midi
from humanizer.sf2_renderer import get_soundfont, render_midi_with_sf2


class TestMidiIoAndEngine(unittest.TestCase):
    def setUp(self) -> None:
        self.sample_bytes = create_sample_pop_piano_midi(flat_velocity=90)
        self.parsed = parse_midi_bytes(self.sample_bytes)

    def test_sample_midi_parses_with_expected_metadata(self) -> None:
        self.assertGreater(len(self.parsed.notes), 80)
        self.assertAlmostEqual(self.parsed.bpm, 76.0, places=1)
        self.assertEqual(self.parsed.time_signature, "4/4")
        self.assertEqual(self.parsed.total_bars, 8)
        self.assertTrue(all(n.velocity == 90 for n in self.parsed.notes))

    def test_humanize_separates_melody_above_inner_accompaniment(self) -> None:
        sections = analyze_sections_locally(self.parsed).sections
        result = humanize_notes(
            self.parsed.notes,
            HumanizeOptions(preset_id="pop_ballad", seed=42, sections=sections),
        )
        self.assertEqual(len(result.velocities), len(self.parsed.notes))
        self.assertTrue(all(1 <= v <= 127 for v in result.velocities))
        self.assertGreater(result.stats["melody_avg"], result.stats["inner_avg"])
        self.assertGreater(result.stats["humanized_std"], 5.0)

    def test_all_pop_presets_produce_valid_distinct_outputs(self) -> None:
        means = {}
        for preset_id in POP_PRESETS:
            res = humanize_notes(self.parsed.notes, HumanizeOptions(preset_id=preset_id, seed=7))
            self.assertEqual(len(res.velocities), len(self.parsed.notes))
            self.assertGreaterEqual(min(res.velocities), 1)
            self.assertLessEqual(max(res.velocities), 127)
            means[preset_id] = res.stats["humanized_avg"]
        # Pop chorus should generally be louder than pop ballad
        self.assertGreater(means["pop_chorus"], means["pop_ballad"])

    def test_pure_accompaniment_auto_detection_and_soft_voicing(self) -> None:
        # Build a pure Pop Piano accompaniment MIDI (bass + repeating 8th-note arpeggios, no solo melody)
        tpb = 480
        mid = mido.MidiFile(type=0, ticks_per_beat=tpb)
        track = mido.MidiTrack()
        mid.tracks.append(track)
        track.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(80), time=0))

        events = []
        pattern = [48, 55, 60, 64, 60, 55, 60, 64]
        for bar in range(4):
            for step, pitch in enumerate(pattern):
                s_tick = int((bar * 4.0 + step * 0.5) * tpb)
                e_tick = int((bar * 4.0 + step * 0.5 + 0.45) * tpb)
                events.append((s_tick, mido.Message("note_on", note=pitch, velocity=90, time=0)))
                events.append((e_tick, mido.Message("note_off", note=pitch, velocity=0, time=0)))
        events.sort(key=lambda item: (item[0], 0 if item[1].type == "note_off" else 1))
        last = 0
        for tick, msg in events:
            track.append(msg.copy(time=tick - last))
            last = tick
        track.append(mido.MetaMessage("end_of_track", time=0))

        buf = io.BytesIO()
        mid.save(file=buf)
        parsed_accomp = parse_midi_bytes(buf.getvalue())

        auto_res = humanize_notes(parsed_accomp.notes, HumanizeOptions(preset_id="pop_ballad", texture_mode="auto"))
        solo_res = humanize_notes(parsed_accomp.notes, HumanizeOptions(preset_id="pop_ballad", texture_mode="solo"))
        self.assertEqual(auto_res.stats["effective_texture"], "accomp")
        self.assertEqual(solo_res.stats["effective_texture"], "solo")
        # In pure accompaniment mode, top arpeggio notes stay gentler than solo melody mode
        self.assertLess(auto_res.stats["melody_avg"], solo_res.stats["melody_avg"])

    def test_skyline_suppresses_middle_ostinato_dots_and_expressiveness_scales_contrast(self) -> None:
        # Build a piece with a high sustained melody (C5-G5) AND pulsing middle ostinato dots (C4-E4)
        tpb = 480
        mid = mido.MidiFile(type=0, ticks_per_beat=tpb)
        track = mido.MidiTrack()
        mid.tracks.append(track)
        track.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(80), time=0))

        events = []
        # Sustained high melody + bass across 4 bars
        for bar in range(4):
            b0 = bar * 4.0
            mel_pitch = 72 + (bar % 3) * 2
            events.append((int(b0 * tpb), mido.Message("note_on", note=mel_pitch, velocity=80, time=0)))
            events.append((int((b0 + 3.5) * tpb), mido.Message("note_off", note=mel_pitch, velocity=0, time=0)))
            events.append((int(b0 * tpb), mido.Message("note_on", note=48, velocity=80, time=0)))
            events.append((int((b0 + 3.5) * tpb), mido.Message("note_off", note=48, velocity=0, time=0)))
            # Rapid pulsing inner accompaniment ostinato (C4/E4/G4) in middle register
            for step in range(16):
                p = 60 if step % 2 == 0 else 64
                s = int((b0 + step * 0.25) * tpb)
                e = int((b0 + step * 0.25 + 0.18) * tpb)
                events.append((s, mido.Message("note_on", note=p, velocity=80, time=0)))
                events.append((e, mido.Message("note_off", note=p, velocity=0, time=0)))

        events.sort(key=lambda item: (item[0], 0 if item[1].type == "note_off" else 1))
        last = 0
        for tick, msg in events:
            track.append(msg.copy(time=tick - last))
            last = tick
        track.append(mido.MetaMessage("end_of_track", time=0))

        buf = io.BytesIO()
        mid.save(file=buf)
        parsed = parse_midi_bytes(buf.getvalue())

        low_exp = humanize_notes(parsed.notes, HumanizeOptions(preset_id="pop_ballad", expressiveness=0.7))
        high_exp = humanize_notes(parsed.notes, HumanizeOptions(preset_id="pop_ballad", expressiveness=1.7))

        # Middle pulsing dots (pitch 60/64) must NOT be misclassified as melody!
        misclassified_dots = [
            d for n, d in zip(parsed.notes, high_exp.details) if n.pitch in (60, 64) and d.role == "melody"
        ]
        self.assertEqual(len(misclassified_dots), 0)
        self.assertGreater(high_exp.stats["humanized_std"], low_exp.stats["humanized_std"])

    def test_ornamental_arpeggio_run_suppressed_and_octave_melody_preserved(self) -> None:
        tpb = 480
        mid = mido.MidiFile(type=0, ticks_per_beat=tpb)
        track = mido.MidiTrack()
        mid.tracks.append(track)
        track.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(80), time=0))

        events = []

        def add(pitch: int, sb: float, dur: float) -> None:
            events.append((int(sb * tpb), mido.Message("note_on", note=pitch, velocity=85, time=0)))
            events.append((int((sb + dur) * tpb), mido.Message("note_off", note=pitch, velocity=0, time=0)))

        # Bars 0-1: sustained melody around E5 (76) + ornamental run shooting up to C7 (96) and back
        add(76, 0.0, 2.0)
        add(74, 2.0, 1.0)
        add(72, 3.0, 1.0)
        run_pitches = [72, 76, 79, 84, 88, 91, 96, 91, 88, 84, 79, 76]
        for idx, rp in enumerate(run_pitches):
            add(rp, 4.0 + idx * 0.16, 0.14)
        add(76, 6.0, 2.0)

        # Bars 2-3: Octave melody C5 (72) + C6 (84) with bass
        for bar_b in (8.0, 9.0, 10.0, 11.0, 12.0, 14.0):
            add(84, bar_b, 0.85)
            add(72, bar_b, 0.85)
            add(48, bar_b, 0.9)

        events.sort(key=lambda item: (item[0], 0 if item[1].type == "note_off" else 1))
        last = 0
        for tick, msg in events:
            track.append(msg.copy(time=tick - last))
            last = tick
        track.append(mido.MetaMessage("end_of_track", time=0))

        buf = io.BytesIO()
        mid.save(file=buf)
        parsed = parse_midi_bytes(buf.getvalue())
        res = humanize_notes(parsed.notes, HumanizeOptions(preset_id="pop_ballad"))

        # High peak note of the rapid ornamental run (pitch 96) should be suppressed to inner
        run_peak = [d for n, d in zip(parsed.notes, res.details) if n.pitch == 96]
        self.assertEqual(len(run_peak), 1)
        self.assertEqual(run_peak[0].role, "inner")

        # Octave twin C5 (72) paired with C6 (84) in bars 2-3 should be preserved as melody
        oct_lowers = [
            d for n, d in zip(parsed.notes, res.details) if n.start_beat >= 8.0 and n.pitch == 72
        ]
        self.assertGreater(len(oct_lowers), 0)
        self.assertTrue(all(d.role == "melody" for d in oct_lowers))

    def test_eighth_note_after_high_peak_stays_melody(self) -> None:
        tpb = 480
        mid = mido.MidiFile(type=0, ticks_per_beat=tpb)
        track = mido.MidiTrack()
        mid.tracks.append(track)
        track.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(80), time=0))

        events = []

        def add(pitch: int, sb: float, dur: float) -> None:
            events.append((int(sb * tpb), mido.Message("note_on", note=pitch, velocity=85, time=0)))
            events.append((int((sb + dur) * tpb), mido.Message("note_off", note=pitch, velocity=0, time=0)))

        for bar in range(3):
            b0 = bar * 4.0
            add(79, b0 + 0.0, 0.45)  # high peak G5
            add(67, b0 + 0.5, 0.45)  # 8th note G4 immediately following peak
            add(71, b0 + 1.0, 1.0)   # B4
            add(71, b0 + 2.0, 1.5)   # B4
            add(48, b0 + 0.0, 3.5)   # Bass C3

        events.sort(key=lambda item: (item[0], 0 if item[1].type == "note_off" else 1))
        last = 0
        for tick, msg in events:
            track.append(msg.copy(time=tick - last))
            last = tick
        track.append(mido.MetaMessage("end_of_track", time=0))

        buf = io.BytesIO()
        mid.save(file=buf)
        parsed = parse_midi_bytes(buf.getvalue())
        res = humanize_notes(parsed.notes, HumanizeOptions(preset_id="pop_ballad"))

        eighth_g4 = [d for n, d in zip(parsed.notes, res.details) if n.pitch == 67]
        self.assertEqual(len(eighth_g4), 3)
        self.assertTrue(all(d.role == "melody" for d in eighth_g4))

    def test_short_bell_notes_do_not_split_continuous_melody(self) -> None:
        # Pattern matching user screenshot: short E5 bell accents + continuous G4/F#4 melodic motif
        tpb = 480
        mid = mido.MidiFile(type=0, ticks_per_beat=tpb)
        track = mido.MidiTrack()
        mid.tracks.append(track)
        track.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(82), time=0))

        events = []

        def add(pitch: int, sb: float, dur: float) -> None:
            events.append((int(sb * tpb), mido.Message("note_on", note=pitch, velocity=85, time=0)))
            events.append((int((sb + dur) * tpb), mido.Message("note_off", note=pitch, velocity=0, time=0)))

        for bar in range(4):
            b0 = bar * 4.0
            add(48, b0 + 0.0, 2.0)  # Bass C3
            add(55, b0 + 2.0, 2.0)  # Bass G3
            for step in range(8):
                sb = b0 + step * 0.5
                if step % 3 == 1:
                    add(76, sb, 0.25)  # brief E5 bell accent
                else:
                    add(67 if step % 2 == 0 else 66, sb, 0.42)  # continuous G4 / F#4 motif

        events.sort(key=lambda item: (item[0], 0 if item[1].type == "note_off" else 1))
        last = 0
        for tick, msg in events:
            track.append(msg.copy(time=tick - last))
            last = tick
        track.append(mido.MetaMessage("end_of_track", time=0))

        buf = io.BytesIO()
        mid.save(file=buf)
        parsed = parse_midi_bytes(buf.getvalue())
        res = humanize_notes(parsed.notes, HumanizeOptions(preset_id="pop_ballad"))

        motif_roles = [d.role for n, d in zip(parsed.notes, res.details) if n.pitch in (66, 67, 76)]
        self.assertGreater(len(motif_roles), 20)
        self.assertTrue(all(r == "melody" for r in motif_roles))

    def test_prechorus_phrase_pushes_forward_instead_of_dropping(self) -> None:
        # Phrase 0 (gentle verse/pre-chorus) -> rest -> Phrase 1 (dense high chorus)
        tpb = 480
        mid = mido.MidiFile(type=0, ticks_per_beat=tpb)
        track = mido.MidiTrack()
        mid.tracks.append(track)
        track.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(82), time=0))

        events = []

        def add(pitch: int, sb: float, dur: float) -> None:
            events.append((int(sb * tpb), mido.Message("note_on", note=pitch, velocity=85, time=0)))
            events.append((int((sb + dur) * tpb), mido.Message("note_off", note=pitch, velocity=0, time=0)))

        # Phrase 0: bars 0-3 (gentle ascending buildup, ends at beat 14.0 -> 2-beat breath rest)
        for step in range(14):
            add(64 + (step // 4), step * 1.0, 0.9)
            add(48, step * 1.0, 0.9)

        # Phrase 1: bars 4-7 (dense high chorus)
        for bar in range(4, 8):
            b0 = bar * 4.0
            for step in range(8):
                add(79, b0 + step * 0.5, 0.45)
                add(67, b0 + step * 0.5, 0.45)
                add(55, b0 + step * 0.5, 0.45)

        events.sort(key=lambda item: (item[0], 0 if item[1].type == "note_off" else 1))
        last = 0
        for tick, msg in events:
            track.append(msg.copy(time=tick - last))
            last = tick
        track.append(mido.MetaMessage("end_of_track", time=0))

        buf = io.BytesIO()
        mid.save(file=buf)
        parsed = parse_midi_bytes(buf.getvalue())
        sections = analyze_sections_locally(parsed).sections
        res = humanize_notes(
            parsed.notes, HumanizeOptions(preset_id="pop_ballad", expressiveness=1.3, sections=sections)
        )

        p0_mel = [d.new_velocity for n, d in zip(parsed.notes, res.details) if d.phrase_id == 0 and d.role == "melody"]
        self.assertGreater(len(p0_mel), 6)
        # End of pre-chorus phrase pushes higher than its start instead of collapsing weak
        self.assertGreater(sum(p0_mel[-3:]) / 3.0, sum(p0_mel[:3]) / 3.0)

    def test_legato_16th_melody_motif_stays_unbroken_and_chorus_keeps_headroom(self) -> None:
        tpb = 480
        mid = mido.MidiFile(type=0, ticks_per_beat=tpb)
        track = mido.MidiTrack()
        mid.tracks.append(track)
        track.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(84), time=0))

        events = []

        def add(pitch: int, sb: float, dur: float) -> None:
            events.append((int(sb * tpb), mido.Message("note_on", note=pitch, velocity=85, time=0)))
            events.append((int((sb + dur) * tpb), mido.Message("note_off", note=pitch, velocity=0, time=0)))

        # Bars 0-3: slightly legato 16th-note zig-zag motif (67 <-> 64) with brief 72 bell hits + bass + inner pulse
        for bar in range(4):
            b0 = bar * 4.0
            add(48, b0, 2.0)
            add(43, b0 + 2.0, 2.0)
            add(60, b0, 1.8)
            add(60, b0 + 2.0, 1.8)
            for step in range(16):
                sb = b0 + step * 0.25
                if step % 4 == 2:
                    add(74, sb, 0.24)
                else:
                    add(67 if step % 2 == 0 else 64, sb, 0.27)  # slight 0.02-beat legato overlap

        events.sort(key=lambda item: (item[0], 0 if item[1].type == "note_off" else 1))
        last = 0
        for tick, msg in events:
            track.append(msg.copy(time=tick - last))
            last = tick
        track.append(mido.MetaMessage("end_of_track", time=0))

        buf = io.BytesIO()
        mid.save(file=buf)
        parsed = parse_midi_bytes(buf.getvalue())
        res = humanize_notes(parsed.notes, HumanizeOptions(preset_id="pop_chorus"))

        top_motif = [d.role for n, d in zip(parsed.notes, res.details) if n.pitch in (64, 67, 74)]
        self.assertGreater(len(top_motif), 40)
        self.assertTrue(all(r == "melody" for r in top_motif))
        # Melody maintains clear headroom above inner accompaniment even in Pop Chorus
        self.assertGreaterEqual(res.stats["melody_avg"] - res.stats["inner_avg"], 12.0)

    def test_balanced_mode_avoids_aggressive_melody_cliff(self) -> None:
        from humanizer.midi_io import NoteEvent

        notes = []
        idx = 0
        tpb = 480
        sec_per_beat = 0.5
        for bar in range(4):
            for step in range(16):
                beat = bar * 4.0 + step * 0.25
                tick = int(round(beat * tpb))
                sec = beat * sec_per_beat
                beat_in_bar = step * 0.25
                # Bass on beats 0 and 2
                if step in (0, 8):
                    notes.append(
                        NoteEvent(
                            index=idx,
                            track=0,
                            msg_index=idx,
                            channel=0,
                            pitch=48,
                            velocity=80,
                            start_tick=tick,
                            end_tick=tick + 480,
                            start_sec=sec,
                            end_sec=sec + 0.5,
                            start_beat=beat,
                            duration_beats=1.0,
                            bar_index=bar,
                            beat_in_bar=beat_in_bar,
                            beats_per_bar=4.0,
                        )
                    )
                    idx += 1
                # Constant inner 16th-note pulse
                inner_pitch = 60 if step % 2 == 0 else 64
                notes.append(
                    NoteEvent(
                        index=idx,
                        track=0,
                        msg_index=idx,
                        channel=0,
                        pitch=inner_pitch,
                        velocity=80,
                        start_tick=tick,
                        end_tick=tick + 110,
                        start_sec=sec,
                        end_sec=sec + 0.11,
                        start_beat=beat,
                        duration_beats=0.23,
                        bar_index=bar,
                        beat_in_bar=beat_in_bar,
                        beats_per_bar=4.0,
                    )
                )
                idx += 1
                # Sparse top melody notes on quarter beats
                if step % 4 == 0:
                    notes.append(
                        NoteEvent(
                            index=idx,
                            track=0,
                            msg_index=idx,
                            channel=0,
                            pitch=76 if (step // 4) % 2 == 0 else 79,
                            velocity=80,
                            start_tick=tick,
                            end_tick=tick + 420,
                            start_sec=sec,
                            end_sec=sec + 0.44,
                            start_beat=beat,
                            duration_beats=0.88,
                            bar_index=bar,
                            beat_in_bar=beat_in_bar,
                            beats_per_bar=4.0,
                        )
                    )
                    idx += 1

        solo_res = humanize_notes(
            notes,
            HumanizeOptions(preset_id="pop_ballad", texture_mode="solo", seed=42),
        )
        balanced_res = humanize_notes(
            notes,
            HumanizeOptions(preset_id="pop_ballad", texture_mode="balanced", seed=42),
        )
        accomp_res = humanize_notes(
            notes,
            HumanizeOptions(preset_id="pop_ballad", texture_mode="accomp", seed=42),
        )

        self.assertEqual(balanced_res.stats["effective_texture"], "balanced")
        self.assertEqual(balanced_res.stats["texture_mode"], "balanced")
        self.assertGreater(float(balanced_res.stats["humanized_std"]), 4.0)

        solo_gap = float(solo_res.stats["melody_avg"]) - float(solo_res.stats["inner_avg"])
        balanced_gap = float(balanced_res.stats["melody_avg"]) - float(balanced_res.stats["inner_avg"])
        accomp_gap = float(accomp_res.stats["melody_avg"]) - float(accomp_res.stats["inner_avg"])
        self.assertLess(balanced_gap, solo_gap - 15.0)
        self.assertLess(accomp_gap, solo_gap - 12.0)

        # Compare simultaneous chord top vs inner at identical quarter-beat timestamps:
        # balanced mode adds virtually no artificial top-note spike
        bal_same_beat_diffs = []
        for idx_b, n_b in enumerate(notes):
            if balanced_res.details[idx_b].role == "melody":
                for idx_i, n_i in enumerate(notes):
                    if balanced_res.details[idx_i].role == "inner" and abs(n_i.start_beat - n_b.start_beat) < 0.05:
                        bal_same_beat_diffs.append(balanced_res.velocities[idx_b] - balanced_res.velocities[idx_i])
        self.assertGreater(len(bal_same_beat_diffs), 0)
        self.assertLessEqual(abs(sum(bal_same_beat_diffs) / len(bal_same_beat_diffs)), 4.0)

    def test_simultaneous_chord_keeps_same_phrase_and_accomp_no_top_spike(self) -> None:
        from humanizer.midi_io import NoteEvent

        # Bars 0-2 continuous motion, then a 1.5-beat melody gap before a 3-note chord at beat 12.0
        notes = []
        idx = 0
        tpb = 480
        for step in range(10):
            beat = float(step)
            p = 72 if step < 8 else 60
            notes.append(
                NoteEvent(
                    index=idx,
                    track=0,
                    msg_index=idx,
                    channel=0,
                    pitch=p,
                    velocity=60,
                    start_tick=int(beat * tpb),
                    end_tick=int((beat + 0.8) * tpb),
                    start_sec=beat * 0.5,
                    end_sec=(beat + 0.8) * 0.5,
                    start_beat=beat,
                    duration_beats=0.8,
                    bar_index=int(beat // 4),
                    beat_in_bar=beat % 4.0,
                    beats_per_bar=4.0,
                )
            )
            idx += 1

        # 3-note simultaneous chord at beat 12.0 (bar 3, beat 0)
        chord_indices = []
        for pitch in (60, 64, 72):
            chord_indices.append(idx)
            notes.append(
                NoteEvent(
                    index=idx,
                    track=0,
                    msg_index=idx,
                    channel=0,
                    pitch=pitch,
                    velocity=60,
                    start_tick=int(12.0 * tpb),
                    end_tick=int(13.0 * tpb),
                    start_sec=6.0,
                    end_sec=6.5,
                    start_beat=12.0,
                    duration_beats=1.0,
                    bar_index=3,
                    beat_in_bar=0.0,
                    beats_per_bar=4.0,
                )
            )
            idx += 1

        accomp_res = humanize_notes(notes, HumanizeOptions(preset_id="pop_ballad", texture_mode="accomp", seed=42))
        balanced_res = humanize_notes(notes, HumanizeOptions(preset_id="pop_ballad", texture_mode="balanced", seed=42))

        self.assertEqual(accomp_res.stats["engine_version"], 4)
        chord_phrases = {accomp_res.details[i].phrase_id for i in chord_indices}
        self.assertEqual(len(chord_phrases), 1)

        accomp_chord_vels = [accomp_res.velocities[i] for i in chord_indices]
        self.assertLessEqual(max(accomp_chord_vels) - min(accomp_chord_vels), 8)

        bal_chord_vels = [balanced_res.velocities[i] for i in chord_indices]
        self.assertLessEqual(max(bal_chord_vels) - min(bal_chord_vels), 6)

    def test_lossless_write_back_preserves_pedals_tempo_and_ticks(self) -> None:
        res = humanize_notes(self.parsed.notes, HumanizeOptions(preset_id="pop_acg"))
        out_bytes = apply_velocities_to_midi_bytes(self.sample_bytes, self.parsed.notes, res.velocities)

        orig_mid = mido.MidiFile(file=io.BytesIO(self.sample_bytes))
        new_mid = mido.MidiFile(file=io.BytesIO(out_bytes))

        self.assertEqual(len(orig_mid.tracks), len(new_mid.tracks))
        self.assertEqual(orig_mid.ticks_per_beat, new_mid.ticks_per_beat)

        orig_cc64 = [m for t in orig_mid.tracks for m in t if m.type == "control_change" and m.control == 64]
        new_cc64 = [m for t in new_mid.tracks for m in t if m.type == "control_change" and m.control == 64]
        self.assertEqual(len(orig_cc64), len(new_cc64))
        self.assertGreater(len(new_cc64), 0)

        re_parsed = parse_midi_bytes(out_bytes)
        self.assertEqual(len(re_parsed.notes), len(self.parsed.notes))
        self.assertEqual([n.start_tick for n in re_parsed.notes], [n.start_tick for n in self.parsed.notes])
        self.assertEqual([n.velocity for n in re_parsed.notes], res.velocities)


class TestExpression(unittest.TestCase):
    """Two-hand pattern: a 16th-note figure over a left-hand note, in G major."""

    @staticmethod
    def _notes(figure, bars=8, lead_velocity=80):
        from humanizer.midi_io import NoteEvent

        notes = []

        def add(track, pitch, beat, duration):
            notes.append(
                NoteEvent(
                    index=len(notes),
                    track=track,
                    msg_index=len(notes),
                    channel=0,
                    pitch=pitch,
                    velocity=lead_velocity,
                    start_tick=int(beat * 480),
                    end_tick=int((beat + duration) * 480),
                    start_sec=beat * 0.8,
                    end_sec=(beat + duration) * 0.8,
                    start_beat=beat,
                    duration_beats=duration,
                    bar_index=int(beat // 4),
                    beat_in_bar=beat % 4.0,
                    beats_per_bar=4.0,
                )
            )

        for bar in range(bars):
            for beat in range(4):
                if beat % 2 == 0:
                    add(1, 48, bar * 4 + beat, 1.9)
                for step, pitch in enumerate(figure):
                    add(0, pitch, bar * 4 + beat + 0.25 * step, 0.2)
        return notes

    def _figure_means(self, figure, **options):
        notes = self._notes(figure)
        res = humanize_notes(notes, HumanizeOptions(texture_mode="solo", human_jitter=0.0, **options))
        return [
            sum(v for n, v in zip(notes, res.velocities) if n.track == 0 and n.pitch == p) / 32.0
            for p in figure
        ]

    def test_falling_figure_accents_first_note_then_fades(self) -> None:
        do, ti, sol = self._figure_means([67, 66, 62])
        self.assertGreater(do - ti, 10.0)
        self.assertGreater(ti, sol)

    def test_rising_figure_grows(self) -> None:
        ti, do, sol = self._figure_means([66, 67, 74])
        self.assertGreater(do - ti, 6.0)
        self.assertGreater(sol - do, 6.0)

    def test_chosen_section_levels_create_contrast(self) -> None:
        from humanizer.engine import SectionDirective

        notes = self._notes([67, 66, 62])
        sections = [
            SectionDirective(0, 3, level="p", dynamic_curve="steady"),
            SectionDirective(4, 7, level="ff", dynamic_curve="steady"),
        ]
        res = humanize_notes(notes, HumanizeOptions(texture_mode="solo", sections=sections))
        soft = [v for n, v in zip(notes, res.velocities) if n.bar_index < 4]
        loud = [v for n, v in zip(notes, res.velocities) if n.bar_index >= 4]
        self.assertGreater(sum(loud) / len(loud) - sum(soft) / len(soft), 35.0)
        self.assertEqual([s["level"] for s in res.stats["section_levels"]], ["p", "ff"])

    def test_left_hand_stays_under_melody_when_soft(self) -> None:
        from humanizer.engine import SectionDirective

        notes = self._notes([67, 66, 62])
        sections = [SectionDirective(0, 7, level="p", dynamic_curve="steady")]
        res = humanize_notes(
            notes, HumanizeOptions(texture_mode="solo", human_jitter=0.0, bass_boost=30.0, sections=sections)
        )
        for note, velocity in zip(notes, res.velocities):
            if note.track == 1:
                around = [
                    v
                    for n, v in zip(notes, res.velocities)
                    if n.track == 0 and abs(n.start_beat - note.start_beat) <= 1.0
                ]
                self.assertGreater(sum(around) / len(around) - velocity, 10.0)


class TestAiDirector(unittest.TestCase):
    def setUp(self) -> None:
        self.sample_bytes = create_sample_pop_piano_midi(flat_velocity=90)
        self.parsed = parse_midi_bytes(self.sample_bytes)

    def test_ai_director_mocked_llm_response(self) -> None:
        mock_payload = {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "overall_comment": "前四小节温柔铺垫，后四小节副歌抬升。",
                                "recommended_preset": "pop_ballad",
                                "sections": [
                                    {
                                        "start_bar": 1,
                                        "end_bar": 4,
                                        "label": "主歌",
                                        "energy_offset": -4,
                                        "dynamic_curve": "arch",
                                        "intensity": 1.0,
                                        "notes": "轻柔诉说",
                                    },
                                    {
                                        "start_bar": 5,
                                        "end_bar": 8,
                                        "label": "副歌",
                                        "energy_offset": 6,
                                        "dynamic_curve": "climax",
                                        "intensity": 1.2,
                                        "notes": "情绪推高",
                                    },
                                ],
                            }
                        )
                    }
                }
            ]
        }

        class FakeResp:
            def raise_for_status(self) -> None:
                return None

            def json(self):
                return mock_payload

        with patch("humanizer.ai_director.requests.post", return_value=FakeResp()):
            res = analyze_sections_with_ai(
                self.parsed,
                "pop_ballad",
                AiConfig(base_url="https://api.example.com/v1", api_key="test-key", model="test-model"),
            )
        self.assertEqual(res.mode, "llm")
        self.assertEqual(len(res.sections), 2)
        self.assertEqual(res.sections[0].start_bar, 0)
        self.assertEqual(res.sections[1].end_bar, 7)
        self.assertIsNone(res.warning)

    def test_ai_director_falls_back_gracefully_on_network_error(self) -> None:
        with patch("humanizer.ai_director.requests.post", side_effect=RuntimeError("offline")):
            res = analyze_sections_with_ai(
                self.parsed,
                "pop_ballad",
                AiConfig(base_url="https://api.example.com/v1", api_key="test-key", model="test-model"),
            )
        self.assertEqual(res.mode, "local_heuristic")
        self.assertTrue(res.warning)
        self.assertGreater(len(res.sections), 0)


def _build_minimal_test_sf2(path: Path) -> None:
    """Create a tiny valid stereo SoundFont 2 (.sf2) file for offline tests."""
    sr = 44100
    n_samples = 44100  # 1.0s decaying sine tone at C4 (MIDI 60)
    t = np.arange(n_samples, dtype=np.float64) / sr
    tone = (np.sin(2.0 * math.pi * 261.63 * t) * np.exp(-2.2 * t) * 16000.0).astype("<i2")
    smpl_bytes = tone.tobytes()

    def _chunk(cid: bytes, data: bytes) -> bytes:
        pad = b"\x00" if len(data) % 2 else b""
        return cid + struct.pack("<I", len(data)) + data + pad

    def _list(ltype: bytes, body: bytes) -> bytes:
        return _chunk(b"LIST", ltype + body)

    info_list = _list(b"INFO", _chunk(b"ifil", struct.pack("<HH", 2, 1)) + _chunk(b"INAM", b"TestPiano\x00"))
    sdta_list = _list(b"sdta", _chunk(b"smpl", smpl_bytes))

    # phdr: 1 preset + EOP
    phdr = struct.pack("<20sHHHIII", b"TestPiano\x00", 0, 0, 0, 0, 0, 0)
    phdr += struct.pack("<20sHHHIII", b"EOP\x00", 0, 0, 1, 0, 0, 0)
    pbag = struct.pack("<HH", 0, 0) + struct.pack("<HH", 1, 0)
    pmod = b"\x00" * 10
    pgen = struct.pack("<Hh", 41, 0) + struct.pack("<Hh", 0, 0)

    inst = struct.pack("<20sH", b"PianoInst\x00", 0) + struct.pack("<20sH", b"EOI\x00", 2)
    ibag = struct.pack("<HH", 0, 0) + struct.pack("<HH", 4, 0) + struct.pack("<HH", 8, 0)
    imod = b"\x00" * 10
    igen = (
        # Zone 0 (Left)
        struct.pack("<HH", 43, (127 << 8) | 0)
        + struct.pack("<Hh", 17, -500)
        + struct.pack("<Hh", 38, -600)
        + struct.pack("<Hh", 53, 0)
        # Zone 1 (Right)
        + struct.pack("<HH", 43, (127 << 8) | 0)
        + struct.pack("<Hh", 17, 500)
        + struct.pack("<Hh", 38, -600)
        + struct.pack("<Hh", 53, 0)
        # Terminal
        + struct.pack("<Hh", 0, 0)
    )
    shdr = struct.pack("<20sIIIIIBbHH", b"C4Sine\x00", 0, n_samples, 0, 0, sr, 60, 0, 0, 1)
    shdr += struct.pack("<20sIIIIIBbHH", b"EOS\x00", 0, 0, 0, 0, 0, 0, 0, 0, 0)

    pdta_body = (
        _chunk(b"phdr", phdr)
        + _chunk(b"pbag", pbag)
        + _chunk(b"pmod", pmod)
        + _chunk(b"pgen", pgen)
        + _chunk(b"inst", inst)
        + _chunk(b"ibag", ibag)
        + _chunk(b"imod", imod)
        + _chunk(b"igen", igen)
        + _chunk(b"shdr", shdr)
    )
    pdta_list = _list(b"pdta", pdta_body)
    riff_body = b"sfbk" + info_list + sdta_list + pdta_list
    path.write_bytes(b"RIFF" + struct.pack("<I", len(riff_body)) + riff_body)


class TestAutoPedalAndSf2(unittest.TestCase):
    def test_auto_pedal_smart_replace_and_remove_writeback(self) -> None:
        dry_bytes = create_sample_pop_piano_midi(flat_velocity=90, include_pedal=False)
        parsed_dry = parse_midi_bytes(dry_bytes)
        self.assertEqual(len(parsed_dry.pedals), 0)

        ped_res = generate_auto_pedal(
            parsed_dry.notes,
            parsed_dry.ticks_per_beat,
            parsed_dry.bpm,
            preset_id="pop_ballad",
            existing_pedals=parsed_dry.pedals,
            pedal_mode="smart",
        )
        self.assertEqual(ped_res.applied_mode, "generated")
        self.assertGreaterEqual(len(ped_res.segments), 8)

        vel_res = humanize_notes(parsed_dry.notes, HumanizeOptions(preset_id="pop_ballad"))
        out_bytes = apply_humanization_to_midi_bytes(
            dry_bytes,
            parsed_dry.notes,
            vel_res.velocities,
            pedal_segments=ped_res.segments,
            replace_pedals=True,
        )
        re_parsed = parse_midi_bytes(out_bytes)
        self.assertEqual(len(re_parsed.pedals), len(ped_res.segments))
        self.assertEqual(len(re_parsed.notes), len(parsed_dry.notes))

        # Test remove mode strips pedals cleanly
        rem_res = generate_auto_pedal(
            re_parsed.notes,
            re_parsed.ticks_per_beat,
            re_parsed.bpm,
            preset_id="pop_ballad",
            existing_pedals=re_parsed.pedals,
            pedal_mode="remove",
        )
        stripped = apply_humanization_to_midi_bytes(
            out_bytes,
            re_parsed.notes,
            vel_res.velocities,
            pedal_segments=rem_res.segments,
            replace_pedals=True,
        )
        self.assertEqual(len(parse_midi_bytes(stripped).pedals), 0)

    def test_sf2_renderer_produces_stereo_wav_and_extends_sustain_with_pedal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sf2_path = Path(tmp) / "tiny_piano.sf2"
            _build_minimal_test_sf2(sf2_path)
            sf = get_soundfont(str(sf2_path))
            self.assertEqual(sf.preset_name, "TestPiano")
            self.assertEqual(len(sf.zones), 2)

            dry_bytes = create_sample_pop_piano_midi(flat_velocity=90, include_pedal=False)
            parsed = parse_midi_bytes(dry_bytes)
            short_notes = parsed.notes[:4]
            vels = [95] * len(short_notes)

            wav_no_pedal = render_midi_with_sf2(short_notes, vels, [], str(sf2_path))
            with wave.open(io.BytesIO(wav_no_pedal), "rb") as wf:
                self.assertEqual(wf.getnchannels(), 2)
                self.assertEqual(wf.getframerate(), 44100)
                frames_no_pedal = wf.getnframes()

            pedal_seg = generate_auto_pedal(
                short_notes, parsed.ticks_per_beat, parsed.bpm, "pop_ballad", [], "replace"
            ).segments
            # Stretch pedal beyond short note end to verify sustain extension
            pedal_seg[0].end_sec = short_notes[-1].end_sec + 1.2
            wav_with_pedal = render_midi_with_sf2(short_notes, vels, pedal_seg, str(sf2_path))
            with wave.open(io.BytesIO(wav_with_pedal), "rb") as wf:
                frames_with_pedal = wf.getnframes()

            self.assertGreater(frames_with_pedal, frames_no_pedal)

    def test_full_manual_note_and_velocity_writeback(self) -> None:
        raw = create_sample_pop_piano_midi(flat_velocity=90, include_pedal=False)
        parsed = parse_midi_bytes(raw)
        orig_count = len(parsed.notes)

        edited = [n.to_dict() for n in parsed.notes]
        # Delete the last note, tweak first note's pitch/velocity/duration, and add a new note
        edited.pop()
        edited[0]["pitch"] = 81
        edited[0]["velocity"] = 115
        edited[0]["end_sec"] = edited[0]["start_sec"] + 1.25
        edited.append(
            {
                "track": 1,
                "channel": 0,
                "pitch": 84,
                "velocity": 102,
                "start_sec": 1.0,
                "end_sec": 1.5,
            }
        )

        ped_seg = generate_auto_pedal(
            parsed.notes, parsed.ticks_per_beat, parsed.bpm, "pop_ballad", [], "replace"
        ).segments
        out_bytes = apply_full_edits_to_midi_bytes(
            raw,
            edited_notes=edited,
            pedal_segments=[s.to_dict() for s in ped_seg],
            replace_pedals=True,
        )
        re_parsed = parse_midi_bytes(out_bytes)
        self.assertEqual(len(re_parsed.notes), orig_count)
        self.assertAlmostEqual(re_parsed.bpm, 76.0, places=1)
        self.assertEqual(len(re_parsed.pedals), len(ped_seg))
        self.assertTrue(any(n.pitch == 81 and n.velocity == 115 for n in re_parsed.notes))
        self.assertTrue(any(n.pitch == 84 and n.velocity == 102 for n in re_parsed.notes))


class TestWebServerAndCli(unittest.TestCase):
    def test_running_app_is_detected_and_busy_port_is_skipped(self) -> None:
        first = create_server("127.0.0.1", 0)
        port = first.server_address[1]
        self.assertFalse(is_same_app_running("127.0.0.1", 1))
        threading.Thread(target=first.serve_forever, daemon=True).start()
        try:
            self.assertTrue(is_same_app_running("127.0.0.1", port))
            second = create_server_on_free_port("127.0.0.1", port)
            try:
                self.assertNotEqual(second.server_address[1], port)
            finally:
                second.server_close()
        finally:
            first.shutdown()
            first.server_close()

    def test_http_endpoints_end_to_end(self) -> None:
        server = create_server("127.0.0.1", 0)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base = f"http://127.0.0.1:{port}"
            r_home = requests.get(f"{base}/", timeout=5)
            self.assertEqual(r_home.status_code, 200)
            self.assertIn("流行钢琴 MIDI 力度拟人化工作台", r_home.text)

            r_presets = requests.get(f"{base}/api/presets", timeout=5)
            self.assertEqual(r_presets.status_code, 200)
            self.assertEqual(len(r_presets.json()["presets"]), len(POP_PRESETS))

            r_sample = requests.get(f"{base}/api/sample", timeout=5)
            self.assertEqual(r_sample.status_code, 200)
            sample_data = r_sample.json()
            self.assertGreater(len(sample_data["notes"]), 80)

            r_hum = requests.post(
                f"{base}/api/humanize",
                json={
                    "filename": "test.mid",
                    "midi_base64": sample_data["original_midi_base64"],
                    "options": {"preset_id": "pop_rnb", "melody_boost": 18},
                    "use_ai": False,
                },
                timeout=5,
            )
            self.assertEqual(r_hum.status_code, 200)
            hum_data = r_hum.json()
            out_bytes = base64.b64decode(hum_data["humanized_midi_base64"])
            parsed_out = parse_midi_bytes(out_bytes)
            self.assertEqual(len(parsed_out.notes), len(sample_data["notes"]))
            self.assertGreater(len(hum_data["pedal_info"]["segments"]), 0)

            with tempfile.TemporaryDirectory() as tmp:
                sf2_path = Path(tmp) / "api_test.sf2"
                _build_minimal_test_sf2(sf2_path)
                r_insp = requests.post(
                    f"{base}/api/sf2/inspect",
                    json={"path": str(sf2_path)},
                    timeout=5,
                )
                self.assertEqual(r_insp.status_code, 200)
                self.assertTrue(r_insp.json()["available"])

                r_render = requests.post(
                    f"{base}/api/render",
                    json={
                        "sf2_path": str(sf2_path),
                        "notes": [
                            {
                                "pitch": n["pitch"],
                                "start_sec": n["start_sec"],
                                "end_sec": n["end_sec"],
                                "velocity": n["new_velocity"],
                            }
                            for n in hum_data["notes"][:6]
                        ],
                        "pedals": hum_data["pedal_info"]["segments"][:2],
                    },
                    timeout=10,
                )
                self.assertEqual(r_render.status_code, 200)
                self.assertEqual(r_render.headers.get("Content-Type"), "audio/wav")
                self.assertTrue(r_render.content.startswith(b"RIFF"))

            r_commit = requests.post(
                f"{base}/api/commit_edits",
                json={
                    "midi_base64": sample_data["original_midi_base64"],
                    "notes": [
                        {
                            "track": n["track"],
                            "channel": n["channel"],
                            "pitch": n["pitch"] + (2 if i == 0 else 0),
                            "velocity": 108 if i == 0 else n["new_velocity"],
                            "start_sec": n["start_sec"],
                            "end_sec": n["end_sec"],
                        }
                        for i, n in enumerate(hum_data["notes"][:-1])
                    ],
                    "pedals": hum_data["pedal_info"]["segments"],
                    "replace_pedals": True,
                },
                timeout=5,
            )
            self.assertEqual(r_commit.status_code, 200)
            committed_bytes = base64.b64decode(r_commit.json()["humanized_midi_base64"])
            self.assertEqual(len(parse_midi_bytes(committed_bytes).notes), len(hum_data["notes"]) - 1)
        finally:
            server.shutdown()
            server.server_close()

    def test_cli_processes_single_file(self) -> None:
        root_dir = Path(__file__).resolve().parent.parent
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            in_mid = tmp_path / "flat_demo.mid"
            out_mid = tmp_path / "flat_demo_out.mid"
            in_mid.write_bytes(create_sample_pop_piano_midi(flat_velocity=90))

            proc = subprocess.run(
                [sys.executable, str(root_dir / "cli.py"), str(in_mid), "-o", str(out_mid), "-p", "pop_ballad"],
                cwd=str(root_dir),
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            self.assertTrue(out_mid.exists())
            parsed_out = parse_midi_bytes(out_mid.read_bytes())
            velocities = [n.velocity for n in parsed_out.notes]
            self.assertGreater(max(velocities) - min(velocities), 15)


if __name__ == "__main__":
    unittest.main()
