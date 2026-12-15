"""Automatic Pop Piano sustain pedal (CC64) generator."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Dict, List, Sequence, Tuple

from .midi_io import NoteEvent, PedalSegment


@dataclass
class PedalGenerationResult:
    """Generated sustain pedal segments and CC64 MIDI events."""

    segments: List[PedalSegment]
    applied_mode: str  # "kept_existing" | "generated" | "disabled"
    description: str

    def to_dict(self) -> Dict[str, object]:
        return {
            "applied_mode": self.applied_mode,
            "description": self.description,
            "segment_count": len(self.segments),
            "segments": [s.to_dict() for s in self.segments],
        }


def _group_onset_clusters(notes: Sequence[NoteEvent], window_beats: float = 0.10) -> List[List[NoteEvent]]:
    """Group nearly simultaneous note attacks into harmonic clusters."""
    if not notes:
        return []
    clusters: List[List[NoteEvent]] = [[notes[0]]]
    anchor_beat = notes[0].start_beat
    for note in notes[1:]:
        if note.start_beat - anchor_beat <= window_beats:
            clusters[-1].append(note)
        else:
            clusters.append([note])
            anchor_beat = note.start_beat
    return clusters


def _preset_pedal_profile(preset_id: str) -> Tuple[int, float, float]:
    """Return (cc_depth, rest_lift_beats, run_mud_threshold_beats) per Pop preset."""
    if preset_id == "pop_chorus":
        return 124, 1.35, 0.20
    if preset_id == "pop_acg":
        return 112, 1.10, 0.28
    if preset_id == "pop_rnb":
        return 98, 0.85, 0.30
    # Default pop_ballad
    return 127, 1.45, 0.22


def generate_auto_pedal(
    notes: Sequence[NoteEvent],
    ticks_per_beat: int,
    bpm: float,
    preset_id: str = "pop_ballad",
    existing_pedals: Sequence[PedalSegment] = (),
    pedal_mode: str = "smart",
) -> PedalGenerationResult:
    """Generate Pop Piano syncopated sustain pedal (CC64) segments.

    pedal_mode:
      - 'keep': Keep original CC64 untouched.
      - 'smart': Auto-generate if original MIDI has no CC64; otherwise keep original.
      - 'replace': Always generate fresh Pop Piano CC64 segments, replacing existing ones.
      - 'remove': Remove all sustain pedals.
    """
    mode = (pedal_mode or "smart").lower()
    if mode == "remove":
        return PedalGenerationResult(
            segments=[],
            applied_mode="disabled",
            description="已清除延音踏板（干音演奏模式）。",
        )

    if mode == "keep" or (mode == "smart" and len(existing_pedals) > 0):
        return PedalGenerationResult(
            segments=list(existing_pedals),
            applied_mode="kept_existing",
            description=(
                f"已保留原曲自带的 {len(existing_pedals)} 段延音踏板。"
                if existing_pedals
                else "原曲无延音踏板（当前模式未自动添加）。"
            ),
        )

    if not notes:
        return PedalGenerationResult(
            segments=[],
            applied_mode="generated",
            description="无音符，未生成踏板。",
        )

    cc_depth, rest_lift_beats, mud_threshold = _preset_pedal_profile(preset_id)
    tpb = max(1, ticks_per_beat)
    sec_per_beat = 60.0 / max(20.0, bpm)

    # Syncopated re-pedal delay: press ~42ms after chord onset so prior harmony clears cleanly
    press_delay_sec = 0.042
    press_delay_ticks = max(4, int(round((press_delay_sec / sec_per_beat) * tpb)))
    lift_advance_ticks = max(2, int(round((0.015 / sec_per_beat) * tpb)))

    clusters = _group_onset_clusters(notes, window_beats=0.10)
    change_points: List[Tuple[int, float, int]] = []  # (tick, sec, bar_index)

    # Track current harmonic anchor using low-register bass notes
    current_bass: int | None = None
    current_bar = clusters[0][0].bar_index
    last_cluster_end_beat = max(n.start_beat + n.duration_beats for n in clusters[0])

    # Always start pedal on the first cluster
    first = clusters[0][0]
    change_points.append((first.start_tick, first.start_sec, first.bar_index))
    low_first = [n.pitch for n in clusters[0] if n.pitch <= 58]
    if low_first:
        current_bass = min(low_first)

    for idx in range(1, len(clusters)):
        cluster = clusters[idx]
        rep = cluster[0]
        min_pitch = min(n.pitch for n in cluster)
        has_low_bass = min_pitch <= 58

        # Detect rest / phrase breath before this cluster
        silence_gap = rep.start_beat - last_cluster_end_beat
        entered_new_bar = rep.bar_index > current_bar

        # Detect bass root change in lower register
        bass_changed = (
            has_low_bass
            and current_bass is not None
            and abs(min_pitch - current_bass) >= 1
            and (rep.start_beat - clusters[idx - 1][0].start_beat) >= 0.45
        )

        # Detect Pop syncopated anticipation right before barline (e.g., beat 3.5)
        anticipation = (
            rep.beat_in_bar >= rep.beats_per_bar - 0.60
            and has_low_bass
            and (current_bass is None or abs(min_pitch - current_bass) >= 2)
        )

        # Detect muddy fast low-mid runs
        ioi_prev = rep.start_beat - clusters[idx - 1][0].start_beat
        low_mid_mud = ioi_prev <= mud_threshold and min_pitch <= 59 and not has_low_bass

        # Avoid double-triggering right after an anticipation across barline
        prev_cp_beat = change_points[-1][0] / float(tpb)
        too_close_to_prev = (rep.start_beat - prev_cp_beat) < 0.75

        should_refresh = False
        if silence_gap >= rest_lift_beats:
            should_refresh = True
        elif anticipation and not too_close_to_prev:
            should_refresh = True
        elif bass_changed and not too_close_to_prev:
            should_refresh = True
        elif entered_new_bar and not too_close_to_prev:
            # Refresh at new bar if an anticipation didn't just happen right before the barline
            if (rep.start_beat - prev_cp_beat) >= 0.90:
                should_refresh = True
        elif low_mid_mud and (rep.start_beat - prev_cp_beat) >= 1.25:
            should_refresh = True

        if should_refresh:
            change_points.append((rep.start_tick, rep.start_sec, rep.bar_index))
            if has_low_bass:
                current_bass = min_pitch
            current_bar = rep.bar_index
        else:
            if has_low_bass and current_bass is None:
                current_bass = min_pitch
            if entered_new_bar:
                current_bar = rep.bar_index

        cluster_end = max(n.start_beat + n.duration_beats for n in cluster)
        last_cluster_end_beat = max(last_cluster_end_beat, cluster_end)

    # Convert change points into clean PedalSegment spans
    last_note_end_tick = max(n.end_tick for n in notes)
    last_note_end_sec = max(n.end_sec for n in notes)

    segments: List[PedalSegment] = []
    for i, (cp_tick, cp_sec, _) in enumerate(change_points):
        down_tick = cp_tick + (press_delay_ticks if i > 0 else max(2, press_delay_ticks // 2))
        down_sec = cp_sec + (press_delay_sec if i > 0 else press_delay_sec * 0.5)

        if i + 1 < len(change_points):
            next_tick, next_sec, _ = change_points[i + 1]
            # Check if there's a real rest between this segment's notes and next segment
            seg_notes = [n for n in notes if cp_tick <= n.start_tick < next_tick]
            if seg_notes:
                seg_note_end_tick = max(n.end_tick for n in seg_notes)
                seg_note_end_sec = max(n.end_sec for n in seg_notes)
                if next_tick - seg_note_end_tick > int(tpb * 0.8):
                    up_tick = seg_note_end_tick + max(4, tpb // 12)
                    up_sec = seg_note_end_sec + 0.04
                else:
                    up_tick = max(down_tick + 8, next_tick - lift_advance_ticks)
                    up_sec = max(down_sec + 0.04, next_sec - 0.015)
            else:
                up_tick = max(down_tick + 8, next_tick - lift_advance_ticks)
                up_sec = max(down_sec + 0.04, next_sec - 0.015)
        else:
            up_tick = last_note_end_tick + max(8, tpb // 6)
            up_sec = last_note_end_sec + 0.12

        if up_tick <= down_tick:
            continue

        # Determine channel from nearest note
        nearest = min(notes, key=lambda n: abs(n.start_tick - cp_tick))
        segments.append(
            PedalSegment(
                start_tick=down_tick,
                end_tick=up_tick,
                start_sec=round(down_sec, 4),
                end_sec=round(up_sec, 4),
                start_beat=round(down_tick / float(tpb), 4),
                end_beat=round(up_tick / float(tpb), 4),
                value=cc_depth,
                channel=nearest.channel,
            )
        )

    return PedalGenerationResult(
        segments=segments,
        applied_mode="generated",
        description=f"已按流行和声与低音换拍自动编排 {len(segments)} 段切分延音踏板 (CC64={cc_depth})。",
    )
