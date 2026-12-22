"""Expression shaping: accents inside short figures, section loudness and hand balance.

The base engine decides how voices relate to each other. This pass then decides
how the music moves through time:

1. each short figure fades from its first note or grows towards its last one;
2. each section gets a clear soft / medium / loud target;
3. accompaniment is kept under the top line so quiet passages stay readable.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from typing import Dict, List, Sequence, Tuple

import numpy as np

from .midi_io import NoteEvent

# Loudness targets for the levels a user can choose per section.
LEVEL_TARGETS: Dict[str, float] = {"pp": 42.0, "p": 52.0, "mf": 68.0, "f": 84.0, "ff": 97.0}
# Velocity change from the start to the end of a section for each curve.
CURVE_SPAN: Dict[str, float] = {"crescendo": 28.0, "decrescendo": -12.0}

NEUTRAL_LEVEL = 68.0
ONSET_WINDOW = 0.05  # beats: notes this close together count as one onset
FIGURE_GAP = 0.36  # beats: a longer gap starts a new figure


def _smooth(beats: np.ndarray, values: np.ndarray, sigma: float) -> np.ndarray:
    """Gaussian average of values over musical time (beats must be sorted)."""
    out = np.empty(len(values), dtype=np.float64)
    lo = np.searchsorted(beats, beats - 4.0 * sigma, side="left")
    hi = np.searchsorted(beats, beats + 4.0 * sigma, side="right")
    for i in range(len(values)):
        window = slice(lo[i], hi[i])
        weights = np.exp(-0.5 * ((beats[window] - beats[i]) / sigma) ** 2)
        out[i] = float(np.sum(weights * values[window]) / np.sum(weights))
    return out


def find_upper_hand(notes: Sequence[NoteEvent]) -> np.ndarray:
    """Flag notes that belong to the upper hand, using tracks when they separate the hands."""
    pitches = np.array([n.pitch for n in notes])
    tracks = np.array([n.track for n in notes])
    means = {int(t): float(pitches[tracks == t].mean()) for t in set(tracks.tolist())}
    if len(means) >= 2 and max(means.values()) - min(means.values()) >= 5.0:
        top_track = max(means, key=lambda t: means[t])
        return (tracks == top_track) | (pitches >= 67)
    return pitches >= 60


def find_top_line(notes: Sequence[NoteEvent], upper: np.ndarray) -> np.ndarray:
    """Flag the highest sounding line, which the listener follows as the melody."""
    starts = [n.start_beat for n in notes]
    upper_starts = [n.start_beat for n, is_upper in zip(notes, upper) if is_upper]
    longest = max((min(n.duration_beats, 8.0) for n in notes), default=0.0)
    top = np.zeros(len(notes), dtype=bool)
    for i, note in enumerate(notes):
        if not upper[i]:
            # A left-hand note only leads while the right hand is silent around it.
            near = bisect_right(upper_starts, note.start_beat + 1.0) - bisect_left(
                upper_starts, note.start_beat - 1.0
            )
            if near:
                continue
        lo = bisect_left(starts, note.start_beat - longest)
        hi = bisect_right(starts, note.start_beat + ONSET_WINDOW)
        top[i] = not any(
            notes[j].pitch > note.pitch
            and notes[j].start_beat + min(notes[j].duration_beats, 8.0) > note.start_beat + 0.1
            for j in range(lo, hi)
        )
    return top


def find_figures(notes: Sequence[NoteEvent], upper: np.ndarray) -> List[Tuple[bool, List[List[int]]]]:
    """Split the upper hand into short figures. Returns (is_rising, onsets) pairs."""
    starts = [n.start_beat for n in notes]
    moving: List[int] = []
    for i, note in enumerate(notes):
        if not upper[i]:
            continue
        if note.duration_beats >= 0.75:
            # A long note above a moving pattern is a held melody, not part of the pattern.
            lo = bisect_left(starts, note.start_beat - ONSET_WINDOW)
            hi = bisect_left(starts, note.start_beat + note.duration_beats - ONSET_WINDOW)
            if any(
                notes[j].track == note.track
                and notes[j].pitch < note.pitch
                and notes[j].duration_beats < 0.75
                for j in range(lo, hi)
            ):
                continue
        moving.append(i)

    onsets: List[List[int]] = []
    for i in moving:
        if onsets and starts[i] - starts[onsets[-1][0]] <= ONSET_WINDOW:
            onsets[-1].append(i)
        else:
            onsets.append([i])
    if not onsets:
        return []

    times = [starts[o[0]] for o in onsets]
    pitches = [max(notes[i].pitch for i in o) for o in onsets]
    runs: List[List[int]] = [[0]]
    for k in range(1, len(onsets)):
        if times[k] - times[k - 1] > FIGURE_GAP:
            runs.append([k])
        else:
            runs[-1].append(k)

    groups: List[List[int]] = []
    for run in runs:
        if len(run) <= 3 and pitches[run[-1]] > pitches[run[0]]:
            groups.append(run)
            continue
        current: List[int] = []
        x = 0
        while x < len(run):
            y = x
            while y + 1 < len(run) and pitches[run[y + 1]] > pitches[run[y]]:
                y += 1
            if y - x >= 2:  # three or more rising notes stay together
                if current:
                    groups.append(current)
                    current = []
                groups.append(run[x : y + 1])
                x = y + 1
                continue
            if current and pitches[run[x]] > pitches[current[-1]]:
                groups.append(current)
                current = []
            current.append(run[x])
            x += 1
        if current:
            groups.append(current)

    return [
        (pitches[g[-1]] > pitches[g[0]], [onsets[k] for k in g]) for g in groups if len(g) >= 2
    ]


def _figure_offset(position: int, size: int, rising: bool) -> float:
    if rising:
        return -7.0 + 14.0 * position / (size - 1)
    if size == 2:
        return 7.0 if position == 0 else -6.0
    return 9.0 if position == 0 else -3.0 - 5.0 * (position - 1) / (size - 2)


def _shape_figures(
    notes: Sequence[NoteEvent],
    levels: np.ndarray,
    beats: np.ndarray,
    roles: Sequence[str],
    upper: np.ndarray,
    depth: float,
    whole_onset: bool,
) -> np.ndarray:
    """Replace note-to-note noise inside figures with one clear accent or swell.

    With whole_onset, every note struck together moves by the same amount, so no
    single voice stands out (used when the piece has no solo melody).
    """
    figures = find_figures(notes, upper)
    members = np.array(sorted(i for _, onsets in figures for o in onsets for i in o), dtype=int)
    if depth <= 0 or not len(members):
        return levels

    if whole_onset:
        out = levels.copy()
        for rising, onsets in figures:
            for position, onset in enumerate(onsets):
                together = np.abs(beats - beats[onset[0]]) <= ONSET_WINDOW
                out[together] += depth * _figure_offset(position, len(onsets), rising)
        return out

    role_arr = np.array(roles)
    source = levels.copy()
    if np.any(role_arr == "melody") and np.any(role_arr == "inner"):
        # Voice detection can flip inside one repeated pattern; bridge that jump.
        gap = float(levels[role_arr == "melody"].mean() - levels[role_arr == "inner"].mean())
        member_beats = beats[members]
        is_melody = role_arr[members] == "melody"
        for i in members[~is_melody]:
            near = np.abs(member_beats - beats[i]) <= 4.0
            if role_arr[i] == "inner" and is_melody[near].mean() > 0.4:
                source[i] += gap

    out = levels.copy()
    out[members] = _smooth(beats[members], source[members], 1.2)
    for rising, onsets in figures:
        for position, onset in enumerate(onsets):
            for i in onset:
                out[i] += depth * _figure_offset(position, len(onsets), rising)
    return out


def _section_targets(
    notes: Sequence[NoteEvent],
    sections: Sequence[object],
    original: np.ndarray,
    center: float,
    contrast: float,
    original_weight: float,
) -> List[Dict[str, object]]:
    """Decide the start and end loudness of every section."""
    bars = np.array([n.bar_index for n in notes])
    has_dynamics = float(original.std()) >= 5.0
    targets: List[Dict[str, object]] = []
    for sec in sorted(sections, key=lambda s: s.start_bar):
        mask = (bars >= sec.start_bar) & (bars <= sec.end_bar)
        chosen = str(getattr(sec, "level", "auto") or "auto")
        if chosen in LEVEL_TARGETS:
            middle = LEVEL_TARGETS[chosen] - NEUTRAL_LEVEL
        else:
            chosen = "auto"
            middle = 1.6 * float(sec.energy_offset)
            if has_dynamics and mask.any() and original_weight > 0:
                written = float(original[mask].mean() - original.mean())
                if middle * written < 0:  # the composer's own dynamics outrank the guess
                    middle *= 0.5
                middle += original_weight * written
        middle = max(36.0, min(100.0, center + contrast * middle))
        span = CURVE_SPAN.get(sec.dynamic_curve, 0.0) * min(1.5, contrast) * float(sec.intensity)
        nearest = min(LEVEL_TARGETS, key=lambda k: abs(LEVEL_TARGETS[k] - middle))
        targets.append(
            {
                "start_bar": sec.start_bar,
                "end_bar": sec.end_bar,
                "chosen": chosen,
                "level": chosen if chosen != "auto" else nearest,
                "start": round(max(34.0, min(100.0, middle - span / 2.0)), 1),
                "end": round(max(34.0, min(100.0, middle + span / 2.0)), 1),
            }
        )
    return targets


def _apply_sections(
    notes: Sequence[NoteEvent], levels: np.ndarray, targets: Sequence[Dict[str, object]]
) -> np.ndarray:
    """Move every section onto its target while keeping the detail inside it."""
    position = np.array([n.bar_index + n.beat_in_bar / max(1.0, n.beats_per_bar) for n in notes])
    bars = np.array([n.bar_index for n in notes])
    out = levels.copy()
    for target in targets:
        mask = (bars >= target["start_bar"]) & (bars <= target["end_bar"])
        if not mask.any():
            continue
        length = float(target["end_bar"] - target["start_bar"] + 1)
        t = (position[mask] - target["start_bar"]) / length
        values = levels[mask]
        trend = np.full(len(values), values.mean())
        if len(values) > 4 and float(np.ptp(t)) > 0.2:
            trend = np.polyval(np.polyfit(t, values, 1), t)
        out[mask] = values - trend + target["start"] + (target["end"] - target["start"]) * t
    return out


def _balance_hands(
    notes: Sequence[NoteEvent], levels: np.ndarray, beats: np.ndarray, upper: np.ndarray, top: np.ndarray
) -> np.ndarray:
    """Keep accompaniment below the top line, with more room when the music is soft."""
    if not top.any() or top.all():
        return levels
    top_beats = beats[top]
    top_levels = levels[top]
    top_pitches = np.array([n.pitch for n in notes])[top]
    out = levels.copy()
    for i in np.where(~top)[0]:
        near = np.abs(top_beats - beats[i]) <= 1.0
        if not near.any():
            near = np.abs(top_beats - beats[i]) == np.abs(top_beats - beats[i]).min()
        lead = float(top_levels[near].mean())
        same_onset = np.abs(top_beats - beats[i]) <= ONSET_WINDOW
        if upper[i] and np.any(top_pitches[same_onset] == notes[i].pitch + 12):
            gap = 2.0  # octave doubling of the melody
        else:
            gap = float(np.interp(lead, [50.0, 80.0], [18.0, 14.0]))
        out[i] = min(out[i], lead - gap)
    return out


def shape_expression(
    notes: Sequence[NoteEvent],
    levels: np.ndarray,
    roles: Sequence[str],
    sections: Sequence[object],
    *,
    center: float = NEUTRAL_LEVEL,
    figure_depth: float = 1.5,
    section_contrast: float = 1.0,
    original_weight: float = 1.2,
    breath: float = 4.5,
    role_scale: float = 0.65,
    solo: bool = True,
) -> Tuple[np.ndarray, List[Dict[str, object]]]:
    """Return reshaped velocities and the loudness target used for each section."""
    beats = np.array([n.start_beat for n in notes], dtype=np.float64)
    original = np.array([n.velocity for n in notes], dtype=np.float64)
    role_arr = np.array(roles)
    upper = find_upper_hand(notes)

    # Bring the voices a little closer together so there is room for movement in time.
    role_mean = np.array([levels[role_arr == r].mean() for r in roles])
    shaped = levels - role_mean + levels.mean() + role_scale * (role_mean - levels.mean())
    if float(original.std()) >= 5.0:
        original_role_mean = np.array([original[role_arr == r].mean() for r in roles])
        shaped = shaped + 0.8 * original_weight * _smooth(beats, original - original_role_mean, 2.5)

    shaped = _shape_figures(notes, shaped, beats, roles, upper, figure_depth, not solo)

    two_bar = np.array(
        [((n.bar_index % 2) + n.beat_in_bar / max(1.0, n.beats_per_bar)) / 2.0 for n in notes]
    )
    shaped = shaped + breath * (2.0 * np.sin(np.pi * np.clip(two_bar, 0.0, 1.0) ** 1.2) - 1.15)

    targets: List[Dict[str, object]] = []
    if sections:
        targets = _section_targets(notes, sections, original, center, section_contrast, original_weight)
        shaped = _apply_sections(notes, shaped, targets)
    if solo:
        shaped = _balance_hands(notes, shaped, beats, upper, find_top_line(notes, upper))
    return shaped, targets
