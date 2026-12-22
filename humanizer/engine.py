"""Pop Piano MIDI velocity humanization engine."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from .expression import shape_expression
from .midi_io import NoteEvent
from .presets import PopPreset, get_preset


@dataclass
class SectionDirective:
    """Dynamic shaping directive for a bar range (from local analyzer or AI)."""

    start_bar: int
    end_bar: int
    label: str = "乐段"
    energy_offset: float = 0.0
    dynamic_curve: str = "arch"  # arch | crescendo | decrescendo | steady | climax
    intensity: float = 1.0
    notes: str = ""
    level: str = "auto"  # auto | pp | p | mf | f | ff

    def to_dict(self) -> Dict[str, object]:
        return asdict(self)


@dataclass
class HumanizeOptions:
    """User-tunable parameters for Pop Piano humanization."""

    preset_id: str = "pop_ballad"
    base_velocity: Optional[int] = None
    melody_boost: Optional[float] = None
    bass_boost: Optional[float] = None
    inner_attenuation: Optional[float] = None
    phrase_depth: Optional[float] = None
    groove_strength: Optional[float] = None
    arpeggio_smoothing: Optional[float] = None
    human_jitter: Optional[float] = None
    original_blend: Optional[float] = None
    min_velocity: Optional[int] = None
    max_velocity: Optional[int] = None
    backbeat_accent: Optional[float] = None
    subdivision_softness: Optional[float] = None
    seed: int = 42
    texture_mode: str = "auto"  # "auto" | "solo" | "accomp" | "balanced"
    expressiveness: float = 1.0  # 0.5 .. 2.0 macro & micro dynamic contrast multiplier
    figure_depth: float = 1.5  # accent / swell depth inside short figures
    section_contrast: float = 1.0  # loudness distance between sections
    sections: List[SectionDirective] = field(default_factory=list)

    def resolved(self) -> PopPreset:
        """Merge explicit overrides on top of the selected preset."""
        p = get_preset(self.preset_id)
        return PopPreset(
            id=p.id,
            name=p.name,
            subtitle=p.subtitle,
            description=p.description,
            base_velocity=p.base_velocity if self.base_velocity is None else int(self.base_velocity),
            melody_boost=p.melody_boost if self.melody_boost is None else float(self.melody_boost),
            bass_boost=p.bass_boost if self.bass_boost is None else float(self.bass_boost),
            inner_attenuation=(
                p.inner_attenuation if self.inner_attenuation is None else float(self.inner_attenuation)
            ),
            phrase_depth=p.phrase_depth if self.phrase_depth is None else float(self.phrase_depth),
            groove_strength=p.groove_strength if self.groove_strength is None else float(self.groove_strength),
            arpeggio_smoothing=(
                p.arpeggio_smoothing if self.arpeggio_smoothing is None else float(self.arpeggio_smoothing)
            ),
            human_jitter=p.human_jitter if self.human_jitter is None else float(self.human_jitter),
            original_blend=p.original_blend if self.original_blend is None else float(self.original_blend),
            min_velocity=p.min_velocity if self.min_velocity is None else int(self.min_velocity),
            max_velocity=p.max_velocity if self.max_velocity is None else int(self.max_velocity),
            backbeat_accent=p.backbeat_accent if self.backbeat_accent is None else float(self.backbeat_accent),
            subdivision_softness=(
                p.subdivision_softness if self.subdivision_softness is None else float(self.subdivision_softness)
            ),
        )


@dataclass
class NoteHumanizeDetail:
    index: int
    role: str
    phrase_id: int
    original_velocity: int
    new_velocity: int

    def to_dict(self) -> Dict[str, object]:
        return {
            "index": self.index,
            "role": self.role,
            "phrase_id": self.phrase_id,
            "original_velocity": self.original_velocity,
            "new_velocity": self.new_velocity,
        }


@dataclass
class HumanizeResult:
    """Output of the humanization pass."""

    velocities: List[int]
    details: List[NoteHumanizeDetail]
    stats: Dict[str, object]
    effective_params: Dict[str, object]


def _classify_voices(notes: Sequence[NoteEvent]) -> Tuple[List[str], List[int]]:
    """Classify each note as 'melody', 'bass', or 'inner', and return simultaneous chord sizes."""
    n_count = len(notes)
    if n_count == 0:
        return [], []

    roles = ["inner"] * n_count
    chord_sizes = [1] * n_count
    beats = np.array([n.start_beat for n in notes], dtype=np.float64)
    ends = np.array([n.start_beat + min(n.duration_beats, 6.0) for n in notes], dtype=np.float64)
    pitches = np.array([n.pitch for n in notes], dtype=np.int32)

    for i, note in enumerate(notes):
        b = beats[i]
        # Simultaneous onset group (chord hit / spread within 0.08 beats)
        onset_mask = np.abs(beats - b) <= 0.08
        onset_indices = np.where(onset_mask)[0]
        chord_sizes[i] = int(len(onset_indices))

        # Active texture window: simultaneous notes OR genuinely overlapping sustained notes
        # (prevents slightly legato 16th notes from falsely masking the next melody note)
        active_mask = ((beats <= b + 0.05) & (ends >= b + 0.07)) | (np.abs(beats - b) <= 0.05)
        active_pitches = pitches[active_mask]
        if len(active_pitches) == 0:
            active_pitches = np.array([note.pitch])

        top_active = int(np.max(active_pitches))
        bottom_active = int(np.min(active_pitches))
        pitch_span = top_active - bottom_active

        # Local accompaniment context within +-1.25 beats
        ctx_mask = np.abs(beats - b) <= 1.25
        ctx_pitches = pitches[ctx_mask]
        ctx_median = float(np.median(ctx_pitches)) if len(ctx_pitches) else float(note.pitch)

        is_top_of_onset = note.pitch == int(np.max(pitches[onset_indices]))
        is_bottom_of_onset = note.pitch == int(np.min(pitches[onset_indices]))

        if len(active_pitches) == 1:
            # Solo single note line
            if note.pitch >= 58 or note.pitch >= ctx_median:
                roles[i] = "melody"
            else:
                roles[i] = "bass"
        elif note.pitch >= top_active - 1 and is_top_of_onset and (note.pitch >= 60 or pitch_span >= 7):
            roles[i] = "melody"
        elif is_bottom_of_onset and note.pitch <= bottom_active + 1 and note.pitch <= 57 and pitch_span >= 5:
            roles[i] = "bass"
        else:
            roles[i] = "inner"

    # 1. Suppress rapid ornamental arpeggio runs shooting briefly far above the melody line
    mel_indices = [i for i, r in enumerate(roles) if r == "melody"]
    if len(mel_indices) >= 6:
        mel_beats = np.array([beats[i] for i in mel_indices], dtype=np.float64)
        mel_pitches = np.array([pitches[i] for i in mel_indices], dtype=np.float64)
        mel_durs = np.array([notes[i].duration_beats for i in mel_indices], dtype=np.float64)

        # Find contiguous bursts of rapid short notes (<= 0.35 beats, IOI <= 0.38 beats)
        burst: List[int] = []

        def _flush_burst(cur_burst: List[int]) -> None:
            if len(cur_burst) < 4:
                return
            b_start = beats[cur_burst[0]]
            b_end = beats[cur_burst[-1]]
            if b_end - b_start > 2.5:
                return
            # Estimate core melody register around this burst using longer notes (+-4 beats)
            ctx_mask = (np.abs(mel_beats - (b_start + b_end) * 0.5) <= 4.5) & (mel_durs >= 0.40)
            if not np.any(ctx_mask):
                return
            core_med = float(np.median(mel_pitches[ctx_mask]))
            burst_pitches = [pitches[idx] for idx in cur_burst]
            max_excursion = max(burst_pitches) - core_med
            # Only suppress extreme ornamental arpeggios shooting >= 9 semitones above core melody,
            # and ONLY demote the upper ornamental excursion notes (never the core melody register!).
            if max_excursion >= 9.0 and (pitches[cur_burst[0]] <= core_med + 5 or pitches[cur_burst[-1]] <= core_med + 5):
                for idx in cur_burst:
                    if pitches[idx] >= core_med + 5:
                        roles[idx] = "inner"

        for k, idx in enumerate(mel_indices):
            is_fast = notes[idx].duration_beats <= 0.36
            if is_fast and (not burst or (beats[idx] - beats[burst[-1]]) <= 0.38):
                burst.append(idx)
            else:
                _flush_burst(burst)
                burst = [idx] if is_fast else []
        _flush_burst(burst)

    # 2. Skyline continuity filter: suppress middle-register ostinato/pulsing accompaniment
    # notes while keeping genuine melodic drop-downs (e.g., 8th note right after a high peak).
    mel_indices = [i for i, r in enumerate(roles) if r == "melody"]
    if len(mel_indices) >= 3:
        mel_beats = np.array([beats[i] for i in mel_indices], dtype=np.float64)
        mel_ends = np.array([ends[i] for i in mel_indices], dtype=np.float64)
        mel_pitches = np.array([pitches[i] for i in mel_indices], dtype=np.float64)
        mel_durs = np.array([notes[i].duration_beats for i in mel_indices], dtype=np.float64)

        for pos, idx in enumerate(mel_indices):
            b = beats[idx]
            p = pitches[idx]
            dur = notes[idx].duration_beats
            win = (mel_beats <= b + 2.8) & (mel_ends >= b - 2.8)
            if not np.any(win):
                continue
            win_p = mel_pitches[win]
            win_d = mel_durs[win]
            sustained_mask = win_d >= 0.65
            # Only use sustained melody notes as skyline ceiling so brief staccato/bell notes
            # don't tear apart a continuous melodic motif right below them.
            if not np.any(sustained_mask):
                continue
            skyline = float(np.percentile(win_p[sustained_mask], 75))

            same_band_count = int(np.sum((np.abs(beats - b) <= 1.5) & (np.abs(pitches - p) <= 2)))
            sustained_higher = np.any(
                (beats <= b + 1.5)
                & (ends >= b - 1.5)
                & (pitches >= p + 5)
                & (np.array([n.duration_beats for n in notes]) >= 0.65)
            )

            # Suppress pulsing/ostinato dots sitting well below a sustained singing skyline
            if dur <= 0.60 and same_band_count >= 3 and sustained_higher and p <= skyline - 4.0:
                roles[idx] = "inner"
                continue

            # Suppress isolated lower accompaniment note deep below sustained skyline
            if p <= skyline - 9.0 and dur <= 0.65:
                next_mel_p = pitches[mel_indices[pos + 1]] if pos + 1 < len(mel_indices) else p
                if abs(next_mel_p - p) > 5:
                    roles[idx] = "inner"

    # 3. Upper-line continuity recovery: prevent short alternating 16th motifs from splitting
    sustained_flags = np.array([n.duration_beats >= 0.50 for n in notes], dtype=bool)
    for i in range(n_count):
        if roles[i] != "inner" or pitches[i] < 60:
            continue
        b = beats[i]
        p = pitches[i]
        onset_m = np.abs(beats - b) <= 0.05
        if p < int(np.max(pitches[onset_m])):
            continue
        covered_by_sustained = np.any(sustained_flags & (beats <= b + 0.04) & (ends >= b + 0.06) & (pitches >= p + 2))
        if covered_by_sustained:
            continue
        near_mel_left = any(
            roles[j] == "melody" and 0.04 < b - beats[j] <= 0.65 and abs(pitches[j] - p) <= 7
            for j in range(max(0, i - 10), i)
        )
        near_mel_right = any(
            roles[j] == "melody" and 0.04 < beats[j] - b <= 0.65 and abs(pitches[j] - p) <= 7
            for j in range(i + 1, min(n_count, i + 11))
        )
        if near_mel_left and near_mel_right:
            roles[i] = "melody"

    # 4. Octave doubling pass (e.g. Pop Chorus right-hand C5 + C6 octave melody)
    # Require rhythmic/duration similarity so short 16th-note inner ostinatos aren't mistaken for octaves.
    mel_set = {i for i, r in enumerate(roles) if r == "melody"}
    for idx in list(mel_set):
        b = beats[idx]
        p = pitches[idx]
        dur_m = max(0.1, notes[idx].duration_beats)
        for cand in range(max(0, idx - 12), min(n_count, idx + 12)):
            if cand in mel_set:
                continue
            dur_c = max(0.1, notes[cand].duration_beats)
            if (
                abs(beats[cand] - b) <= 0.08
                and pitches[cand] == p - 12
                and pitches[cand] >= 52
                and (dur_c / dur_m) >= 0.45
            ):
                roles[cand] = "melody"

    return roles, chord_sizes


def _detect_texture_mode(
    notes: Sequence[NoteEvent], roles: Sequence[str], chord_sizes: Sequence[int]
) -> str:
    """Heuristically distinguish 'solo' (singing melody + accomp) vs 'accomp' (pure accompaniment)."""
    if len(notes) < 8:
        return "solo"

    upper_notes = [n for n in notes if n.pitch >= 58]
    if not upper_notes:
        return "accomp"

    # Check if top notes have varied lyrical durations (quarter/half/dotted notes)
    melody_notes = [notes[i] for i, r in enumerate(roles) if r == "melody"]
    sustained_melody = [n for n in melody_notes if n.duration_beats >= 0.85]
    upper_chord_hits = sum(
        1 for i, n in enumerate(notes) if n.pitch >= 58 and chord_sizes[i] >= 3
    )

    # Pure block-chord accompaniment: most upper notes land in dense 3+ note simultaneous chords
    # without independent sustained melodic rhythm
    melody_durs = np.array([n.duration_beats for n in melody_notes], dtype=np.float64) if melody_notes else np.array([0.5])
    all_durs = np.array([n.duration_beats for n in notes], dtype=np.float64)

    if len(upper_notes) > 0 and (upper_chord_hits / len(upper_notes)) >= 0.65 and float(np.std(melody_durs)) < 0.25:
        return "accomp"

    # Pure uniform arpeggio accompaniment: almost all notes are short even subdivisions
    # with minimal rhythmic contrast and very few sustained upper-register notes
    short_ratio = sum(1 for n in notes if n.duration_beats <= 0.65) / len(notes)
    sustained_upper_ratio = len(sustained_melody) / len(notes)
    if short_ratio >= 0.85 and float(np.std(all_durs)) < 0.22 and sustained_upper_ratio < 0.08:
        return "accomp"

    return "solo"


def _segment_phrases(notes: Sequence[NoteEvent], roles: Sequence[str]) -> List[int]:
    """Group notes into musical phrases based on real rests and 8-bar sentence boundaries."""
    if not notes:
        return []

    n_count = len(notes)
    phrase_ids = [0] * n_count
    current_phrase = 0
    last_melody_end = notes[0].start_beat + notes[0].duration_beats
    phrase_start_bar = notes[0].bar_index

    i = 0
    while i < n_count:
        j = i + 1
        while j < n_count and (notes[j].start_beat - notes[i].start_beat) <= 0.08:
            j += 1

        if i > 0:
            cur = notes[i]
            gap = cur.start_beat - notes[i - 1].start_beat
            has_melody = any(roles[k] == "melody" for k in range(i, j))
            has_mel_or_bass = any(roles[k] in ("melody", "bass") for k in range(i, j))
            melody_gap = (cur.start_beat - last_melody_end) if has_melody else 0.0
            bars_in_phrase = cur.bar_index - phrase_start_bar

            should_split = (
                gap >= 1.75
                or (has_melody and melody_gap >= 1.15 and bars_in_phrase >= 2)
                or (bars_in_phrase >= 8 and cur.beat_in_bar < 0.25 and has_mel_or_bass)
            )
            if should_split:
                current_phrase += 1
                phrase_start_bar = cur.bar_index

        for k in range(i, j):
            phrase_ids[k] = current_phrase
            if roles[k] == "melody":
                last_melody_end = max(last_melody_end, notes[k].start_beat + notes[k].duration_beats)

        i = j

    return phrase_ids


def _phrase_envelope(
    notes: Sequence[NoteEvent],
    phrase_ids: Sequence[int],
    phrase_depth: float,
    enable_pitch_contour: bool = True,
) -> np.ndarray:
    """Compute look-ahead phrase shaping: forward crescendos when building, arches when stable."""
    n_count = len(notes)
    env = np.zeros(n_count, dtype=np.float64)
    if n_count == 0 or phrase_depth <= 0:
        return env

    phrase_groups: Dict[int, List[int]] = {}
    for idx, pid in enumerate(phrase_ids):
        phrase_groups.setdefault(pid, []).append(idx)

    ordered_pids = sorted(phrase_groups.keys())
    phrase_energy: Dict[int, float] = {}
    for pid in ordered_pids:
        idxs = phrase_groups[pid]
        span_b = max(1.0, notes[idxs[-1]].start_beat - notes[idxs[0]].start_beat)
        density = len(idxs) / span_b
        mean_pitch = sum(notes[i].pitch for i in idxs) / len(idxs)
        phrase_energy[pid] = density * 1.4 + (mean_pitch - 60.0) * 0.12

    avg_e = sum(phrase_energy.values()) / max(1, len(phrase_energy))

    for p_pos, pid in enumerate(ordered_pids):
        indices = phrase_groups[pid]
        start_b = notes[indices[0]].start_beat
        end_b = max(notes[i].start_beat for i in indices)
        span = max(0.5, end_b - start_b)

        cur_e = phrase_energy[pid]
        next_e = phrase_energy[ordered_pids[p_pos + 1]] if p_pos + 1 < len(ordered_pids) else cur_e - 0.5
        is_last = p_pos == len(ordered_pids) - 1

        # Determine phrase direction: push forward vs sustain climax vs taper vs gentle arch
        if not is_last and next_e >= cur_e + 0.35:
            shape = "push"
        elif cur_e >= avg_e + 0.55 and not is_last:
            shape = "climax"
        elif is_last or next_e <= cur_e - 0.55:
            shape = "taper"
        else:
            shape = "gentle_arch"

        pitches = np.array([notes[i].pitch for i in indices], dtype=np.float64)
        p_min = float(np.min(pitches))
        p_max = float(np.max(pitches))
        p_span = max(1.0, p_max - p_min)

        peak_idx = int(np.argmax(pitches))
        peak_t = (notes[indices[peak_idx]].start_beat - start_b) / span
        peak_t = 0.45 + 0.30 * min(1.0, max(0.0, peak_t))

        for idx in indices:
            t = (notes[idx].start_beat - start_b) / span
            if shape == "push":
                # Continuous forward crescendo right into the next phrase (never drops at end!)
                arch_delta = (-0.28 + 0.90 * (t ** 0.95)) * phrase_depth
            elif shape == "climax":
                # Sustained high plateau with slight mid-phrase lift
                arch_delta = (0.15 + 0.45 * math.sin(math.pi * t)) * phrase_depth
            elif shape == "taper":
                # Gentle release toward cadence/rest
                if t <= 0.4:
                    arch_delta = (0.15 + 0.35 * (t / 0.4)) * phrase_depth
                else:
                    arch_delta = (0.50 - 0.95 * ((t - 0.4) / 0.6)) * phrase_depth
            else:
                # Warm lyrical arch that stays lifted and doesn't collapse to zero
                if t <= peak_t:
                    progress = t / max(0.05, peak_t)
                    arch = 0.32 + 0.68 * math.sin(0.5 * math.pi * (progress ** 1.1))
                else:
                    release = (t - peak_t) / max(0.05, 1.0 - peak_t)
                    arch = 0.32 + 0.68 * math.cos(0.5 * math.pi * (release ** 0.95))
                arch_delta = (arch - 0.50) * phrase_depth

            if enable_pitch_contour:
                pitch_norm = (notes[idx].pitch - p_min) / p_span
                contour_delta = (pitch_norm - 0.48) * (phrase_depth * 0.30)
            else:
                contour_delta = 0.0
            env[idx] = arch_delta + contour_delta

    return env


def _melodic_detail_offsets(
    notes: Sequence[NoteEvent], roles: Sequence[str], phrase_ids: Sequence[int]
) -> np.ndarray:
    """Add expressive piano micro-details: leap lean-ins, pickup swells, and phrase-end tapers."""
    n_count = len(notes)
    out = np.zeros(n_count, dtype=np.float64)
    if n_count < 2:
        return out

    mel_indices = [i for i, r in enumerate(roles) if r == "melody"]
    for pos, idx in enumerate(mel_indices):
        cur = notes[idx]
        if pos > 0:
            prev = notes[mel_indices[pos - 1]]
            leap = cur.pitch - prev.pitch
            # Subtle, tasteful lean-in on upward melodic leaps without jarring spikes
            if leap >= 4 and leap != 12:
                out[idx] += min(4.2, 1.5 + (leap - 3) * 0.38)
            elif leap <= -4 and leap != -12 and cur.duration_beats >= 0.9:
                out[idx] -= min(3.0, 1.0 + abs(leap + 3) * 0.22)

            # Phrase-end breathing taper on long descending resolutions
            is_phrase_end = (
                pos + 1 == len(mel_indices)
                or phrase_ids[mel_indices[pos + 1]] != phrase_ids[idx]
            )
            if is_phrase_end and cur.duration_beats >= 1.0 and leap <= 0:
                out[idx] -= 4.5

        # Pickup / anacrusis swell right before beat 1 of a bar
        if cur.beat_in_bar >= cur.beats_per_bar - 0.65 and cur.duration_beats <= 0.75:
            out[idx] += 2.5

    return out


def _groove_offset(note: NoteEvent, params: PopPreset) -> float:
    """Apply Pop Piano meter accents (strong beat, backbeat 2/4, soft subdivisions)."""
    b = note.beat_in_bar
    bpb = note.beats_per_bar
    gs = params.groove_strength

    # Fractional distance from nearest quarter-note beat
    frac = abs(b - round(b))
    is_on_beat = frac <= 0.08
    is_eighth = abs((b * 2.0) - round(b * 2.0)) <= 0.10 and not is_on_beat

    if not is_on_beat:
        if is_eighth:
            return -params.subdivision_softness * 0.65
        return -params.subdivision_softness

    nearest_beat = int(round(b)) % max(1, int(round(bpb)))
    if nearest_beat == 0:
        return gs * 0.75
    if abs(bpb - 4.0) < 0.2:
        if nearest_beat == 2:
            return gs * 0.30
        # Beats 2 and 4 (index 1 and 3) carry Pop backbeat feel
        return params.backbeat_accent
    if abs(bpb - 3.0) < 0.2:
        if nearest_beat == 1:
            return params.backbeat_accent * 0.4 - gs * 0.25
        return -gs * 0.35
    return gs * 0.15


def _section_envelope(
    notes: Sequence[NoteEvent], sections: Sequence[SectionDirective]
) -> np.ndarray:
    """Evaluate smooth macro section energy & curve offsets across bars."""
    n_count = len(notes)
    out = np.zeros(n_count, dtype=np.float64)
    if n_count == 0 or not sections:
        return out

    sorted_secs = sorted(sections, key=lambda s: s.start_bar)

    for i, note in enumerate(notes):
        bar_pos = note.bar_index + note.beat_in_bar / max(1.0, note.beats_per_bar)
        matched = sorted_secs[-1]
        for sec in sorted_secs:
            if sec.start_bar <= note.bar_index <= sec.end_bar:
                matched = sec
                break

        span_bars = max(1.0, float(matched.end_bar - matched.start_bar + 1))
        t = min(1.0, max(0.0, (bar_pos - matched.start_bar) / span_bars))

        curve = (matched.dynamic_curve or "arch").lower()
        intensity = max(0.2, min(2.0, float(matched.intensity)))
        curve_delta = 0.0
        if curve == "crescendo":
            curve_delta = (t - 0.42) * 18.0 * intensity
        elif curve == "decrescendo":
            curve_delta = (0.48 - t) * 18.0 * intensity
        elif curve == "climax":
            curve_delta = (0.55 + 0.45 * math.sin(math.pi * t)) * 9.5 * intensity
        elif curve == "arch":
            curve_delta = (math.sin(math.pi * t) - 0.22) * 9.0 * intensity
        elif curve == "steady":
            curve_delta = 0.0

        out[i] = float(matched.energy_offset) + curve_delta

    # Smooth macro section transitions via beat-distance Gaussian kernel (~1.4 bars)
    # so crescendos and decrescendos glide seamlessly across barlines.
    if n_count >= 5:
        beats_arr = np.array([n.start_beat for n in notes], dtype=np.float64)
        sigma = 5.0
        smoothed = np.zeros(n_count, dtype=np.float64)
        for i in range(n_count):
            win = np.abs(beats_arr - beats_arr[i]) <= 10.0
            d = beats_arr[win] - beats_arr[i]
            w = np.exp(-0.5 * (d / sigma) ** 2)
            smoothed[i] = float(np.sum(w * out[win]) / max(1e-6, float(np.sum(w))))
        return smoothed
    return out


def _smooth_melody_line(
    notes: Sequence[NoteEvent],
    roles: Sequence[str],
    phrase_ids: Sequence[int],
    raw_vel: np.ndarray,
) -> np.ndarray:
    """Keep singing melody notes flowing coherently within each phrase without sudden jumps."""
    mel_indices = [i for i, r in enumerate(roles) if r == "melody"]
    if len(mel_indices) < 3:
        return raw_vel

    vel = raw_vel.copy()
    for pos in range(1, len(mel_indices) - 1):
        i_prev = mel_indices[pos - 1]
        i_cur = mel_indices[pos]
        i_next = mel_indices[pos + 1]
        if phrase_ids[i_prev] != phrase_ids[i_cur] or phrase_ids[i_cur] != phrase_ids[i_next]:
            continue
        # Leave octave twin pairs untouched relative to each other
        if abs(notes[i_cur].start_beat - notes[i_prev].start_beat) <= 0.08:
            continue
        if abs(notes[i_next].start_beat - notes[i_cur].start_beat) <= 0.08:
            continue
        vel[i_cur] = 0.22 * raw_vel[i_prev] + 0.56 * raw_vel[i_cur] + 0.22 * raw_vel[i_next]
    return vel


def _smooth_arpeggios(
    notes: Sequence[NoteEvent], roles: Sequence[str], raw_vel: np.ndarray, strength: float
) -> np.ndarray:
    """Reduce abrupt jumps in fast sequential accompaniment runs and shape pitch runs."""
    if len(notes) < 3 or strength <= 0:
        return raw_vel

    vel = raw_vel.copy()
    alpha = min(0.85, max(0.0, strength * 0.55))

    # Track last note index per coarse register group (non-melody vs melody)
    last_idx_by_group: Dict[str, int] = {}
    for i, note in enumerate(notes):
        group = "melody" if roles[i] == "melody" else "accomp"
        prev_i = last_idx_by_group.get(group)
        if prev_i is not None:
            ioi = note.start_beat - notes[prev_i].start_beat
            if 0.06 < ioi <= 0.55:
                pitch_diff = note.pitch - notes[prev_i].pitch
                # Ascending runs subtly brighten; descending runs relax
                run_nudge = max(-2.5, min(2.5, pitch_diff * 0.28))
                vel[i] = (1.0 - alpha) * vel[i] + alpha * (vel[prev_i] + run_nudge)
        last_idx_by_group[group] = i

    return vel


def _soft_clamp(val: float, low: int, high: int) -> int:
    """Softly compress extremes near min/max boundaries to avoid harsh 127 clipping."""
    if high <= low:
        return max(1, min(127, low))
    margin = max(4.0, (high - low) * 0.08)
    if val > high - margin:
        excess = val - (high - margin)
        val = (high - margin) + margin * math.tanh(excess / max(1.0, margin * 1.6))
    elif val < low + margin:
        deficit = (low + margin) - val
        val = (low + margin) - margin * math.tanh(deficit / max(1.0, margin * 1.6))
    return max(1, min(127, int(round(max(low, min(high, val))))))


def humanize_notes(
    notes: Sequence[NoteEvent], options: Optional[HumanizeOptions] = None
) -> HumanizeResult:
    """Compute humanized Pop Piano velocities for every note."""
    opts = options or HumanizeOptions()
    params = opts.resolved()

    if not notes:
        return HumanizeResult(
            velocities=[],
            details=[],
            stats={
                "note_count": 0,
                "melody_count": 0,
                "bass_count": 0,
                "inner_count": 0,
                "phrase_count": 0,
                "original_avg": 0.0,
                "humanized_avg": 0.0,
                "original_std": 0.0,
                "humanized_std": 0.0,
                "melody_avg": 0.0,
                "inner_avg": 0.0,
                "bass_avg": 0.0,
                "texture_mode": opts.texture_mode,
                "effective_texture": "solo",
            },
            effective_params=params.to_dict(),
        )

    roles, chord_sizes = _classify_voices(notes)
    req_texture = (opts.texture_mode or "auto").lower()
    if req_texture not in ("auto", "solo", "accomp", "balanced"):
        req_texture = "auto"
    effective_texture = (
        _detect_texture_mode(notes, roles, chord_sizes)
        if req_texture == "auto"
        else req_texture
    )

    expressiveness = max(0.5, min(2.0, float(opts.expressiveness)))
    phrase_ids = _segment_phrases(notes, roles)
    phrase_env = _phrase_envelope(
        notes,
        phrase_ids,
        params.phrase_depth * expressiveness,
        enable_pitch_contour=(effective_texture == "solo"),
    )
    detail_env = _melodic_detail_offsets(notes, roles, phrase_ids) * expressiveness
    section_env = _section_envelope(notes, opts.sections) * expressiveness

    rng = np.random.default_rng(opts.seed)
    raw_velocities = np.zeros(len(notes), dtype=np.float64)

    for i, note in enumerate(notes):
        role = roles[i]
        v = float(params.base_velocity)

        if effective_texture == "balanced":
            # Balanced natural mode: zero melody/register boosting or inner attenuation.
            # Every voice moves together via musical phrasing, sections, groove, and inertia.
            pass
        elif effective_texture == "accomp":
            # Pure accompaniment: keep top chord/arpeggio voices gentle and never boost melody
            v -= 4.0
            if role == "bass":
                v += params.bass_boost * 0.45
            elif role == "inner":
                v -= params.inner_attenuation * 0.22
        else:
            # 1. Solo voice hierarchy (melody sings clearly, inner chords stay soft & airy)
            if role == "melody":
                v += params.melody_boost * (0.9 + 0.1 * expressiveness)
            elif role == "bass":
                v += params.bass_boost
            else:
                v -= params.inner_attenuation * (0.9 + 0.15 * expressiveness)

        # 2. Chord density compensation (tame thick 4+ note chords)
        if chord_sizes[i] >= 3:
            if effective_texture == "balanced":
                # Apply uniformly across all notes in a thick chord so top notes never spike out
                v -= min(6.0, (chord_sizes[i] - 2) * 1.4)
            elif role == "inner":
                density_step = 1.2 if effective_texture == "accomp" else 2.6
                v -= min(10.0, (chord_sizes[i] - 2) * density_step)

        # 3. Pop meter groove & subdivision softness
        groove = _groove_offset(note, params)
        if role == "melody" and effective_texture == "solo" and groove < 0:
            groove *= 0.15  # Keep singing melody line smooth across syncopations
        v += groove * (0.85 + 0.15 * expressiveness)

        # 4. Phrase breath arc + melodic micro-details + role-weighted macro section envelope
        if effective_texture == "balanced":
            v += phrase_env[i] * 0.90 + section_env[i] * 0.85
        elif effective_texture == "accomp":
            v += phrase_env[i] * 0.78 + section_env[i] * 0.72 + detail_env[i] * 0.25
        else:
            if role == "melody":
                v += phrase_env[i] * 0.95 + section_env[i] * 0.95
            elif role == "bass":
                v += phrase_env[i] * 0.65 + section_env[i] * 0.68
            else:
                v += phrase_env[i] * 0.50 + section_env[i] * 0.48
            v += detail_env[i]

        # 5. Subtle duration weighting (long sustained notes lean warmer/fuller)
        if note.duration_beats >= 1.5 and role == "melody" and effective_texture == "solo":
            v += min(4.0, (note.duration_beats - 1.5) * 1.2)

        raw_velocities[i] = v

    # 6. Smooth melody phrase continuity & fast accompaniment runs (human finger inertia)
    if effective_texture in ("solo", "balanced"):
        raw_velocities = _smooth_melody_line(notes, roles, phrase_ids, raw_velocities)
    raw_velocities = _smooth_arpeggios(notes, roles, raw_velocities, params.arpeggio_smoothing)

    # 6b. Enforce clear melody-above-accompaniment headroom in solo mode
    if effective_texture == "solo":
        mel_idxs = [i for i, r in enumerate(roles) if r == "melody"]
        if mel_idxs:
            mel_beats_arr = np.array([notes[i].start_beat for i in mel_idxs], dtype=np.float64)
            mel_vels_arr = np.array([raw_velocities[i] for i in mel_idxs], dtype=np.float64)
            for i in range(len(notes)):
                if roles[i] == "inner":
                    b = notes[i].start_beat
                    win = np.abs(mel_beats_arr - b) <= 1.5
                    if np.any(win):
                        local_mel = float(np.mean(mel_vels_arr[win]))
                        max_inner = local_mel - 13.0
                        if raw_velocities[i] > max_inner:
                            raw_velocities[i] = max_inner - (raw_velocities[i] - max_inner) * 0.25

    # 7. Shape short figures, section loudness and hand balance over time
    blend = max(0.0, min(1.0, params.original_blend))
    solo = effective_texture == "solo"
    raw_velocities, section_levels = shape_expression(
        notes,
        raw_velocities,
        roles,
        opts.sections,
        center=float(params.base_velocity) - 6.0,
        figure_depth=max(0.0, min(3.0, float(opts.figure_depth))) * expressiveness,
        section_contrast=max(0.0, min(2.0, float(opts.section_contrast))) * expressiveness,
        original_weight=min(2.0, 6.0 * blend),
        breath=4.5 * params.phrase_depth / 14.0,
        role_scale=0.65 if solo else 1.0,
        solo=solo,
    )

    # 8. Add small human variation and keep the result inside the allowed range
    final_velocities: List[int] = []
    details: List[NoteHumanizeDetail] = []

    for i, note in enumerate(notes):
        target = raw_velocities[i]
        jitter_scale = params.human_jitter * (0.55 if roles[i] == "melody" else 1.05)
        jitter = float(rng.normal(0.0, max(0.0, jitter_scale)))
        clamped = _soft_clamp(target + jitter, params.min_velocity, params.max_velocity)
        final_velocities.append(clamped)
        details.append(
            NoteHumanizeDetail(
                index=note.index,
                role=roles[i],
                phrase_id=phrase_ids[i],
                original_velocity=note.velocity,
                new_velocity=clamped,
            )
        )

    orig_arr = np.array([n.velocity for n in notes], dtype=np.float64)
    new_arr = np.array(final_velocities, dtype=np.float64)

    def _avg_for(target_role: str) -> float:
        vals = [final_velocities[i] for i, r in enumerate(roles) if r == target_role]
        return round(sum(vals) / len(vals), 1) if vals else 0.0

    stats = {
        "note_count": len(notes),
        "melody_count": roles.count("melody"),
        "bass_count": roles.count("bass"),
        "inner_count": roles.count("inner"),
        "phrase_count": (max(phrase_ids) + 1) if phrase_ids else 0,
        "original_avg": round(float(np.mean(orig_arr)), 1),
        "humanized_avg": round(float(np.mean(new_arr)), 1),
        "original_std": round(float(np.std(orig_arr)), 1),
        "humanized_std": round(float(np.std(new_arr)), 1),
        "original_min": int(np.min(orig_arr)),
        "original_max": int(np.max(orig_arr)),
        "humanized_min": int(np.min(new_arr)),
        "humanized_max": int(np.max(new_arr)),
        "melody_avg": _avg_for("melody"),
        "inner_avg": _avg_for("inner"),
        "bass_avg": _avg_for("bass"),
        "texture_mode": req_texture,
        "effective_texture": effective_texture,
        "expressiveness": expressiveness,
        "section_levels": section_levels,
        "engine_version": 4,
    }

    return HumanizeResult(
        velocities=final_velocities,
        details=details,
        stats=stats,
        effective_params=params.to_dict(),
    )
