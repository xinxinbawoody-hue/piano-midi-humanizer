"""MIDI parsing and lossless velocity write-back utilities."""

from __future__ import annotations

import io
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import mido


@dataclass
class NoteEvent:
    """Represents a single MIDI note with musical timing metadata."""

    index: int
    track: int
    msg_index: int
    channel: int
    pitch: int
    velocity: int
    start_tick: int
    end_tick: int
    start_sec: float
    end_sec: float
    start_beat: float
    duration_beats: float
    bar_index: int
    beat_in_bar: float
    beats_per_bar: float

    def to_dict(self) -> Dict[str, object]:
        return {
            "index": self.index,
            "track": self.track,
            "channel": self.channel,
            "pitch": self.pitch,
            "velocity": self.velocity,
            "start_sec": round(self.start_sec, 4),
            "end_sec": round(self.end_sec, 4),
            "start_beat": round(self.start_beat, 4),
            "duration_beats": round(self.duration_beats, 4),
            "bar_index": self.bar_index,
            "beat_in_bar": round(self.beat_in_bar, 4),
            "beats_per_bar": round(self.beats_per_bar, 4),
        }


@dataclass
class PedalSegment:
    """Represents a sustain pedal (CC64) active span."""

    start_tick: int
    end_tick: int
    start_sec: float
    end_sec: float
    start_beat: float
    end_beat: float
    value: int = 127
    channel: int = 0

    def to_dict(self) -> Dict[str, object]:
        return {
            "start_tick": self.start_tick,
            "end_tick": self.end_tick,
            "start_sec": round(self.start_sec, 4),
            "end_sec": round(self.end_sec, 4),
            "start_beat": round(self.start_beat, 4),
            "end_beat": round(self.end_beat, 4),
            "value": self.value,
            "channel": self.channel,
        }


@dataclass
class TempoPoint:
    tick: int
    tempo_us: int
    sec_at_tick: float


@dataclass
class TimeSigPoint:
    tick: int
    numerator: int
    denominator: int
    beat_at_tick: float
    bar_at_tick: int

    @property
    def beats_per_bar(self) -> float:
        # In MIDI beat units (quarter notes), 6/8 equals 3.0 quarter beats.
        return float(self.numerator) * (4.0 / float(self.denominator))


@dataclass
class ParsedMidi:
    """Parsed MIDI data retaining timing maps and extracted note events."""

    ticks_per_beat: int
    track_count: int
    duration_sec: float
    total_bars: int
    bpm: float
    time_signature: str
    notes: List[NoteEvent] = field(default_factory=list)
    pedals: List[PedalSegment] = field(default_factory=list)

    def summary(self) -> Dict[str, object]:
        velocities = [n.velocity for n in self.notes]
        pitches = [n.pitch for n in self.notes]
        return {
            "ticks_per_beat": self.ticks_per_beat,
            "track_count": self.track_count,
            "note_count": len(self.notes),
            "pedal_count": len(self.pedals),
            "duration_sec": round(self.duration_sec, 2),
            "total_bars": self.total_bars,
            "bpm": round(self.bpm, 1),
            "time_signature": self.time_signature,
            "min_pitch": min(pitches) if pitches else 60,
            "max_pitch": max(pitches) if pitches else 72,
            "original_velocity_min": min(velocities) if velocities else 0,
            "original_velocity_max": max(velocities) if velocities else 0,
            "original_velocity_avg": round(sum(velocities) / len(velocities), 1) if velocities else 0.0,
        }


def _collect_meta_timelines(
    mid: mido.MidiFile,
) -> Tuple[List[TempoPoint], List[TimeSigPoint]]:
    """Build tempo and time-signature timelines across all tracks."""
    raw_tempos: List[Tuple[int, int]] = []
    raw_sigs: List[Tuple[int, int, int]] = []

    for track in mid.tracks:
        abs_tick = 0
        for msg in track:
            abs_tick += msg.time
            if msg.type == "set_tempo":
                raw_tempos.append((abs_tick, msg.tempo))
            elif msg.type == "time_signature":
                raw_sigs.append((abs_tick, msg.numerator, msg.denominator))

    raw_tempos.sort(key=lambda x: x[0])
    raw_sigs.sort(key=lambda x: x[0])

    # Default 120 BPM (500000 us/beat) at tick 0
    tempo_points: List[TempoPoint] = []
    cur_tick = 0
    cur_sec = 0.0
    cur_tempo = 500000
    tpb = max(1, mid.ticks_per_beat)

    if not raw_tempos or raw_tempos[0][0] > 0:
        tempo_points.append(TempoPoint(tick=0, tempo_us=cur_tempo, sec_at_tick=0.0))

    for tick, tempo_us in raw_tempos:
        if tick > cur_tick:
            cur_sec += mido.tick2second(tick - cur_tick, tpb, cur_tempo)
            cur_tick = tick
        cur_tempo = tempo_us
        if tempo_points and tempo_points[-1].tick == tick:
            tempo_points[-1] = TempoPoint(tick=tick, tempo_us=cur_tempo, sec_at_tick=cur_sec)
        else:
            tempo_points.append(TempoPoint(tick=tick, tempo_us=cur_tempo, sec_at_tick=cur_sec))

    # Default 4/4 at tick 0
    sig_points: List[TimeSigPoint] = []
    if not raw_sigs or raw_sigs[0][0] > 0:
        sig_points.append(
            TimeSigPoint(tick=0, numerator=4, denominator=4, beat_at_tick=0.0, bar_at_tick=0)
        )

    for tick, num, den in raw_sigs:
        beat_at_tick = tick / float(tpb)
        if sig_points:
            prev = sig_points[-1]
            if tick == prev.tick:
                sig_points[-1] = TimeSigPoint(
                    tick=tick,
                    numerator=num,
                    denominator=den,
                    beat_at_tick=beat_at_tick,
                    bar_at_tick=prev.bar_at_tick,
                )
                continue
            delta_beats = beat_at_tick - prev.beat_at_tick
            bars_elapsed = int(round(delta_beats / max(0.25, prev.beats_per_bar)))
            bar_at_tick = prev.bar_at_tick + max(0, bars_elapsed)
        else:
            bar_at_tick = 0
        sig_points.append(
            TimeSigPoint(
                tick=tick,
                numerator=num,
                denominator=den,
                beat_at_tick=beat_at_tick,
                bar_at_tick=bar_at_tick,
            )
        )

    return tempo_points, sig_points


def _tick_to_sec(tick: int, tpb: int, tempo_points: List[TempoPoint]) -> float:
    idx = 0
    for i, tp in enumerate(tempo_points):
        if tp.tick <= tick:
            idx = i
        else:
            break
    tp = tempo_points[idx]
    return tp.sec_at_tick + mido.tick2second(tick - tp.tick, tpb, tp.tempo_us)


def _sec_to_tick(sec: float, tpb: int, tempo_points: List[TempoPoint]) -> int:
    idx = 0
    for i, tp in enumerate(tempo_points):
        if tp.sec_at_tick <= sec:
            idx = i
        else:
            break
    tp = tempo_points[idx]
    delta_sec = max(0.0, sec - tp.sec_at_tick)
    return max(0, tp.tick + int(round(mido.second2tick(delta_sec, tpb, tp.tempo_us))))


def _tick_to_meter(
    tick: int, tpb: int, sig_points: List[TimeSigPoint]
) -> Tuple[float, int, float, float]:
    """Return (beat, bar_index, beat_in_bar, beats_per_bar)."""
    beat = tick / float(tpb)
    idx = 0
    for i, sp in enumerate(sig_points):
        if sp.tick <= tick:
            idx = i
        else:
            break
    sp = sig_points[idx]
    beats_per_bar = max(0.25, sp.beats_per_bar)
    rel_beats = max(0.0, beat - sp.beat_at_tick)
    bar_offset = int(rel_beats // beats_per_bar)
    beat_in_bar = rel_beats - bar_offset * beats_per_bar
    return beat, sp.bar_at_tick + bar_offset, beat_in_bar, beats_per_bar


def parse_midi_bytes(data: bytes) -> ParsedMidi:
    """Parse MIDI bytes into structured NoteEvent objects with full timing metadata."""
    mid = mido.MidiFile(file=io.BytesIO(data))
    tpb = max(1, mid.ticks_per_beat)
    tempo_points, sig_points = _collect_meta_timelines(mid)

    notes: List[NoteEvent] = []
    pedals: List[PedalSegment] = []
    max_tick = 0

    for track_idx, track in enumerate(mid.tracks):
        abs_tick = 0
        active_notes: Dict[Tuple[int, int], List[Tuple[int, int, int]]] = {}
        active_pedal_by_ch: Dict[int, Tuple[int, int]] = {}
        for msg_idx, msg in enumerate(track):
            abs_tick += msg.time
            if abs_tick > max_tick:
                max_tick = abs_tick

            if msg.type == "control_change" and msg.control == 64:
                ch = msg.channel
                if msg.value >= 64:
                    if ch not in active_pedal_by_ch:
                        active_pedal_by_ch[ch] = (abs_tick, msg.value)
                else:
                    if ch in active_pedal_by_ch:
                        p_start, p_val = active_pedal_by_ch.pop(ch)
                        p_end = max(p_start + 1, abs_tick)
                        pedals.append(
                            PedalSegment(
                                start_tick=p_start,
                                end_tick=p_end,
                                start_sec=_tick_to_sec(p_start, tpb, tempo_points),
                                end_sec=_tick_to_sec(p_end, tpb, tempo_points),
                                start_beat=p_start / float(tpb),
                                end_beat=p_end / float(tpb),
                                value=p_val,
                                channel=ch,
                            )
                        )
            elif msg.type == "note_on" and msg.velocity > 0:
                key = (msg.channel, msg.note)
                active_notes.setdefault(key, []).append((abs_tick, msg_idx, msg.velocity))
            elif msg.type == "note_off" or (msg.type == "note_on" and msg.velocity == 0):
                key = (msg.channel, msg.note)
                stack = active_notes.get(key)
                if stack:
                    start_tick, on_msg_idx, velocity = stack.pop(0)
                    end_tick = max(start_tick + 1, abs_tick)
                    start_sec = _tick_to_sec(start_tick, tpb, tempo_points)
                    end_sec = _tick_to_sec(end_tick, tpb, tempo_points)
                    start_beat, bar_idx, beat_in_bar, beats_per_bar = _tick_to_meter(
                        start_tick, tpb, sig_points
                    )
                    duration_beats = max(0.05, (end_tick - start_tick) / float(tpb))
                    notes.append(
                        NoteEvent(
                            index=len(notes),
                            track=track_idx,
                            msg_index=on_msg_idx,
                            channel=msg.channel,
                            pitch=msg.note,
                            velocity=velocity,
                            start_tick=start_tick,
                            end_tick=end_tick,
                            start_sec=start_sec,
                            end_sec=end_sec,
                            start_beat=start_beat,
                            duration_beats=duration_beats,
                            bar_index=bar_idx,
                            beat_in_bar=beat_in_bar,
                            beats_per_bar=beats_per_bar,
                        )
                    )

        # Close any dangling pedals cleanly
        fallback_pedal_end = max(abs_tick, max_tick) + tpb // 4
        for ch, (p_start, p_val) in active_pedal_by_ch.items():
            p_end = max(p_start + 1, fallback_pedal_end)
            pedals.append(
                PedalSegment(
                    start_tick=p_start,
                    end_tick=p_end,
                    start_sec=_tick_to_sec(p_start, tpb, tempo_points),
                    end_sec=_tick_to_sec(p_end, tpb, tempo_points),
                    start_beat=p_start / float(tpb),
                    end_beat=p_end / float(tpb),
                    value=p_val,
                    channel=ch,
                )
            )

        # Close any dangling notes cleanly
        fallback_end = max(abs_tick, max_tick) + tpb // 2
        for (channel, pitch), stack in active_notes.items():
            for start_tick, on_msg_idx, velocity in stack:
                end_tick = max(start_tick + 1, fallback_end)
                start_sec = _tick_to_sec(start_tick, tpb, tempo_points)
                end_sec = _tick_to_sec(end_tick, tpb, tempo_points)
                start_beat, bar_idx, beat_in_bar, beats_per_bar = _tick_to_meter(
                    start_tick, tpb, sig_points
                )
                notes.append(
                    NoteEvent(
                        index=len(notes),
                        track=track_idx,
                        msg_index=on_msg_idx,
                        channel=channel,
                        pitch=pitch,
                        velocity=velocity,
                        start_tick=start_tick,
                        end_tick=end_tick,
                        start_sec=start_sec,
                        end_sec=end_sec,
                        start_beat=start_beat,
                        duration_beats=max(0.05, (end_tick - start_tick) / float(tpb)),
                        bar_index=bar_idx,
                        beat_in_bar=beat_in_bar,
                        beats_per_bar=beats_per_bar,
                    )
                )

    notes.sort(key=lambda n: (n.start_tick, n.pitch, n.track, n.msg_index))
    for i, note in enumerate(notes):
        note.index = i
    pedals.sort(key=lambda p: (p.start_tick, p.channel))

    duration_sec = _tick_to_sec(max_tick, tpb, tempo_points)
    if notes:
        duration_sec = max(duration_sec, max(n.end_sec for n in notes))
        total_bars = max(n.bar_index for n in notes) + 1
    else:
        total_bars = 1

    primary_bpm = mido.tempo2bpm(tempo_points[0].tempo_us)
    primary_sig = f"{sig_points[0].numerator}/{sig_points[0].denominator}"

    return ParsedMidi(
        ticks_per_beat=tpb,
        track_count=len(mid.tracks),
        duration_sec=duration_sec,
        total_bars=total_bars,
        bpm=primary_bpm,
        time_signature=primary_sig,
        notes=notes,
        pedals=pedals,
    )


def apply_velocities_to_midi_bytes(
    original_data: bytes,
    notes: List[NoteEvent],
    new_velocities: List[int],
) -> bytes:
    """Write adjusted velocities back into original MIDI bytes without altering timing or pedals."""
    return apply_humanization_to_midi_bytes(
        original_data=original_data,
        notes=notes,
        new_velocities=new_velocities,
        pedal_segments=None,
        replace_pedals=False,
    )


def apply_humanization_to_midi_bytes(
    original_data: bytes,
    notes: List[NoteEvent],
    new_velocities: List[int],
    pedal_segments: Optional[List[PedalSegment]] = None,
    replace_pedals: bool = False,
) -> bytes:
    """Write adjusted velocities (and optional CC64 sustain pedals) back into MIDI bytes."""
    if len(notes) != len(new_velocities):
        raise ValueError("notes and new_velocities length mismatch")

    mid = mido.MidiFile(file=io.BytesIO(original_data))
    for note, vel in zip(notes, new_velocities):
        clamped = max(1, min(127, int(round(vel))))
        msg = mid.tracks[note.track][note.msg_index]
        if msg.type == "note_on" and msg.velocity > 0:
            mid.tracks[note.track][note.msg_index] = msg.copy(velocity=clamped)

    if replace_pedals and mid.tracks:
        # Pick the track with the most notes to host the generated sustain pedal CC64 messages
        track_note_counts: Dict[int, int] = {}
        for n in notes:
            track_note_counts[n.track] = track_note_counts.get(n.track, 0) + 1
        target_track_idx = (
            max(track_note_counts, key=lambda idx: track_note_counts[idx])
            if track_note_counts
            else 0
        )

        # Strip existing CC64 from all tracks while preserving exact delta timing of remaining messages
        for t_idx, track in enumerate(mid.tracks):
            abs_events: List[Tuple[int, int, mido.Message]] = []
            abs_tick = 0
            order = 0
            for msg in track:
                abs_tick += msg.time
                if msg.type == "control_change" and msg.control == 64:
                    continue
                if msg.type == "end_of_track":
                    continue
                abs_events.append((abs_tick, order, msg.copy(time=0)))
                order += 1

            if t_idx == target_track_idx and pedal_segments:
                for seg in pedal_segments:
                    ch = max(0, min(15, int(seg.channel)))
                    val = max(64, min(127, int(seg.value)))
                    abs_events.append(
                        (
                            max(0, int(seg.start_tick)),
                            order,
                            mido.Message("control_change", control=64, value=val, channel=ch, time=0),
                        )
                    )
                    order += 1
                    abs_events.append(
                        (
                            max(0, int(seg.end_tick)),
                            order,
                            mido.Message("control_change", control=64, value=0, channel=ch, time=0),
                        )
                    )
                    order += 1

            abs_events.sort(key=lambda item: (item[0], item[1]))
            rebuilt = mido.MidiTrack()
            last_tick = 0
            for tick_val, _, msg in abs_events:
                delta = max(0, tick_val - last_tick)
                rebuilt.append(msg.copy(time=delta))
                last_tick = tick_val
            rebuilt.append(mido.MetaMessage("end_of_track", time=0))
            mid.tracks[t_idx] = rebuilt

    out = io.BytesIO()
    mid.save(file=out)
    return out.getvalue()


def apply_full_edits_to_midi_bytes(
    original_data: bytes,
    edited_notes: List[Dict[str, object]],
    pedal_segments: Optional[List[Dict[str, object]]] = None,
    replace_pedals: bool = False,
) -> bytes:
    """Write manually edited notes (pitch, timing, duration, velocity, add/delete) back into MIDI."""
    mid = mido.MidiFile(file=io.BytesIO(original_data))
    if not mid.tracks:
        mid.tracks.append(mido.MidiTrack())

    tpb = max(1, mid.ticks_per_beat)
    tempo_points, _ = _collect_meta_timelines(mid)
    num_tracks = len(mid.tracks)

    # Pick default note track (track with most notes or last track in Type 1)
    default_track = num_tracks - 1 if num_tracks > 1 else 0
    notes_by_track: Dict[int, List[Dict[str, object]]] = {}
    for item in edited_notes:
        t_idx = int(item.get("track", default_track))
        if not (0 <= t_idx < num_tracks):
            t_idx = default_track
        notes_by_track.setdefault(t_idx, []).append(item)

    target_pedal_track = (
        max(notes_by_track, key=lambda idx: len(notes_by_track[idx]))
        if notes_by_track
        else default_track
    )

    for t_idx, track in enumerate(mid.tracks):
        abs_events: List[Tuple[int, int, int, mido.Message]] = []
        abs_tick = 0
        order = 0
        for msg in track:
            abs_tick += msg.time
            if msg.type in ("note_on", "note_off"):
                continue
            if replace_pedals and msg.type == "control_change" and msg.control == 64:
                continue
            if msg.type == "end_of_track":
                continue
            abs_events.append((abs_tick, 1, order, msg.copy(time=0)))
            order += 1

        for item in notes_by_track.get(t_idx, []):
            pitch = max(0, min(127, int(round(float(item.get("pitch", 60))))))
            vel = max(1, min(127, int(round(float(item.get("velocity", item.get("new_velocity", 80)))))))
            ch = max(0, min(15, int(item.get("channel", 0))))
            s_sec = max(0.0, float(item.get("start_sec", 0.0)))
            e_sec = max(s_sec + 0.03, float(item.get("end_sec", s_sec + 0.25)))
            s_tick = _sec_to_tick(s_sec, tpb, tempo_points)
            e_tick = max(s_tick + 12, _sec_to_tick(e_sec, tpb, tempo_points))
            # priority: note_off (0) before meta/CC (1) before note_on (2) at same tick
            abs_events.append(
                (s_tick, 2, order, mido.Message("note_on", note=pitch, velocity=vel, channel=ch, time=0))
            )
            order += 1
            abs_events.append(
                (e_tick, 0, order, mido.Message("note_off", note=pitch, velocity=0, channel=ch, time=0))
            )
            order += 1

        if replace_pedals and t_idx == target_pedal_track and pedal_segments:
            for seg in pedal_segments:
                ch = max(0, min(15, int(seg.get("channel", 0))))
                val = max(64, min(127, int(seg.get("value", 127))))
                if "start_tick" in seg and "end_tick" in seg:
                    p_start = max(0, int(seg["start_tick"]))
                    p_end = max(p_start + 8, int(seg["end_tick"]))
                else:
                    p_start = _sec_to_tick(max(0.0, float(seg.get("start_sec", 0.0))), tpb, tempo_points)
                    p_end = max(
                        p_start + 8,
                        _sec_to_tick(max(0.02, float(seg.get("end_sec", 0.5))), tpb, tempo_points),
                    )
                abs_events.append(
                    (p_start, 1, order, mido.Message("control_change", control=64, value=val, channel=ch, time=0))
                )
                order += 1
                abs_events.append(
                    (p_end, 1, order, mido.Message("control_change", control=64, value=0, channel=ch, time=0))
                )
                order += 1

        abs_events.sort(key=lambda ev: (ev[0], ev[1], ev[2]))
        rebuilt = mido.MidiTrack()
        last_tick = 0
        for tick_val, _, _, msg in abs_events:
            delta = max(0, tick_val - last_tick)
            rebuilt.append(msg.copy(time=delta))
            last_tick = tick_val
        rebuilt.append(mido.MetaMessage("end_of_track", time=0))
        mid.tracks[t_idx] = rebuilt

    out = io.BytesIO()
    mid.save(file=out)
    return out.getvalue()
