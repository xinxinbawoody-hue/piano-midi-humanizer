"""Pure-Python SoundFont 2 (.sf2) parser and stereo WAV piano renderer."""

from __future__ import annotations

import io
import math
import struct
import threading
import wave
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from .midi_io import NoteEvent, PedalSegment

DEFAULT_SF2_PATH = r"C:\Woody\钢琴谱\D274 V4\D274 V4.sf2"
TARGET_SAMPLE_RATE = 44100


@dataclass(frozen=True)
class SampleHeader:
    name: str
    start: int
    end: int
    loop_start: int
    loop_end: int
    sample_rate: int
    orig_pitch: int
    pitch_correction: int
    sample_link: int
    sample_type: int


@dataclass(frozen=True)
class Sf2Zone:
    key_lo: int
    key_hi: int
    vel_lo: int
    vel_hi: int
    sample_id: int
    pan: float  # -500 .. +500
    release_sec: float
    attenuation_db: float
    root_key: Optional[int]
    coarse_tune: int
    fine_tune: int
    sample_modes: int


class Sf2SoundFont:
    """Memory-efficient SoundFont 2 reader with on-demand PCM slicing and LRU cache."""

    def __init__(self, file_path: str) -> None:
        self.path = Path(file_path)
        if not self.path.exists() or not self.path.is_file():
            raise FileNotFoundError(f"找不到音源文件: {file_path}")

        self.file_size_bytes = self.path.stat().st_size
        self.smpl_offset: int = 0
        self.smpl_size: int = 0
        self.preset_name: str = "Piano"
        self.samples: List[SampleHeader] = []
        self.zones: List[Sf2Zone] = []
        self._pcm_cache: "OrderedDict[int, np.ndarray]" = OrderedDict()
        self._cache_limit = 320
        self._lock = threading.Lock()

        self._parse_metadata()

    def _parse_metadata(self) -> None:
        pdta: Dict[str, bytes] = {}
        with self.path.open("rb") as f:
            riff, total_size, form = struct.unpack("<4sI4s", f.read(12))
            if riff != b"RIFF" or form != b"sfbk":
                raise ValueError("不是有效的 SoundFont 2 (.sf2) 文件")

            end_file = min(self.file_size_bytes, total_size + 8)
            while f.tell() + 8 <= end_file:
                cid, csize = struct.unpack("<4sI", f.read(8))
                pos = f.tell()
                if cid == b"LIST":
                    ltype = f.read(4)
                    if ltype == b"sdta":
                        end_sdta = pos + csize
                        while f.tell() + 8 <= end_sdta:
                            scid, scsize = struct.unpack("<4sI", f.read(8))
                            spos = f.tell()
                            if scid == b"smpl":
                                self.smpl_offset = spos
                                self.smpl_size = scsize
                            f.seek(spos + scsize + (scsize & 1))
                    elif ltype == b"pdta":
                        end_pdta = pos + csize
                        while f.tell() + 8 <= end_pdta:
                            scid, scsize = struct.unpack("<4sI", f.read(8))
                            spos = f.tell()
                            pdta[scid.decode("ascii", "ignore")] = f.read(scsize)
                            f.seek(spos + scsize + (scsize & 1))
                f.seek(pos + csize + (csize & 1))

        if self.smpl_offset <= 0 or "shdr" not in pdta or "phdr" not in pdta:
            raise ValueError("SF2 文件缺少必要采样或预置结构 (sdta/pdta)")

        # Parse sample headers (exclude terminal EOS record)
        shdr_raw = pdta["shdr"]
        for i in range(max(0, len(shdr_raw) // 46 - 1)):
            rec = shdr_raw[i * 46 : (i + 1) * 46]
            sname, st, en, ls, le, sr, orig_p, corr, link, stype = struct.unpack(
                "<20sIIIIIBbHH", rec
            )
            self.samples.append(
                SampleHeader(
                    name=sname.split(b"\x00")[0].decode("latin1", "ignore"),
                    start=st,
                    end=en,
                    loop_start=ls,
                    loop_end=le,
                    sample_rate=max(8000, sr),
                    orig_pitch=orig_p if orig_p <= 127 else 60,
                    pitch_correction=corr,
                    sample_link=link,
                    sample_type=stype,
                )
            )

        # Parse preset headers (choose bank 0 preset 0 if present, else first melodic preset)
        phdr_raw = pdta["phdr"]
        presets = []
        for i in range(max(0, len(phdr_raw) // 38 - 1)):
            rec = phdr_raw[i * 38 : (i + 1) * 38]
            pname, preset_num, bank_num, bag_idx, _, _, _ = struct.unpack("<20sHHHIII", rec)
            next_bag = struct.unpack("<H", phdr_raw[(i + 1) * 38 + 24 : (i + 1) * 38 + 26])[0]
            presets.append(
                (pname.split(b"\x00")[0].decode("latin1", "ignore"), bank_num, preset_num, bag_idx, next_bag)
            )

        if not presets:
            raise ValueError("SF2 文件中未找到任何可用预置音色")

        chosen = next((p for p in presets if p[1] == 0 and p[2] == 0), presets[0])
        self.preset_name = chosen[0] or "Piano"

        pbags = [
            struct.unpack("<HH", pdta["pbag"][i * 4 : (i + 1) * 4])[0]
            for i in range(len(pdta["pbag"]) // 4)
        ]
        pgens = [
            struct.unpack("<Hh", pdta["pgen"][i * 4 : (i + 1) * 4])
            for i in range(len(pdta["pgen"]) // 4)
        ]
        ibags = [
            struct.unpack("<HH", pdta["ibag"][i * 4 : (i + 1) * 4])[0]
            for i in range(len(pdta["ibag"]) // 4)
        ]
        igens = [
            struct.unpack("<Hh", pdta["igen"][i * 4 : (i + 1) * 4])
            for i in range(len(pdta["igen"]) // 4)
        ]
        inst_raw = pdta["inst"]
        inst_bags: List[Tuple[int, int]] = []
        for i in range(max(0, len(inst_raw) // 22 - 1)):
            _, b_start = struct.unpack("<20sH", inst_raw[i * 22 : (i + 1) * 22])
            _, b_end = struct.unpack("<20sH", inst_raw[(i + 1) * 22 : (i + 2) * 22])
            inst_bags.append((b_start, b_end))

        def _parse_gen_map(gen_slice: List[Tuple[int, int]]) -> Dict[int, int]:
            return {op: val for op, val in gen_slice}

        def _range_from_val(val: int) -> Tuple[int, int]:
            return (val & 0xFF, (val >> 8) & 0xFF)

        p_global: Dict[int, int] = {}
        _, _, _, p_bag_start, p_bag_end = chosen

        for p_idx in range(p_bag_start, p_bag_end):
            g_map = _parse_gen_map(pgens[pbags[p_idx] : pbags[p_idx + 1]])
            if 41 not in g_map:
                if p_idx == p_bag_start:
                    p_global = g_map
                continue

            merged_p = {**p_global, **g_map}
            p_key_lo, p_key_hi = _range_from_val(merged_p[43]) if 43 in merged_p else (0, 127)
            p_vel_lo, p_vel_hi = _range_from_val(merged_p[44]) if 44 in merged_p else (0, 127)
            inst_idx = merged_p[41]
            if not (0 <= inst_idx < len(inst_bags)):
                continue

            i_bag_start, i_bag_end = inst_bags[inst_idx]
            i_global: Dict[int, int] = {}
            for i_idx in range(i_bag_start, i_bag_end):
                ig_map = _parse_gen_map(igens[ibags[i_idx] : ibags[i_idx + 1]])
                if 53 not in ig_map:
                    if i_idx == i_bag_start:
                        i_global = ig_map
                    continue

                merged_i = {**i_global, **ig_map}
                sample_id = merged_i[53]
                if not (0 <= sample_id < len(self.samples)):
                    continue

                i_key_lo, i_key_hi = _range_from_val(merged_i[43]) if 43 in merged_i else (0, 127)
                i_vel_lo, i_vel_hi = _range_from_val(merged_i[44]) if 44 in merged_i else (0, 127)

                key_lo = max(p_key_lo, i_key_lo)
                key_hi = min(p_key_hi, i_key_hi)
                vel_lo = max(p_vel_lo, i_vel_lo)
                vel_hi = min(p_vel_hi, i_vel_hi)
                if key_lo > key_hi or vel_lo > vel_hi:
                    continue

                pan = float(merged_i.get(17, 0) + merged_p.get(17, 0))
                pan = max(-500.0, min(500.0, pan))
                rel_tc = merged_i.get(38, -1200) + merged_p.get(38, 0)
                release_sec = max(0.08, min(3.0, 2.0 ** (rel_tc / 1200.0)))
                atten_cb = max(0, merged_i.get(48, 0) + merged_p.get(48, 0))
                attenuation_db = atten_cb / 10.0
                root_key = merged_i.get(58)
                coarse = merged_i.get(51, 0) + merged_p.get(51, 0)
                fine = merged_i.get(52, 0) + merged_p.get(52, 0)
                sample_modes = merged_i.get(54, 0)

                self.zones.append(
                    Sf2Zone(
                        key_lo=key_lo,
                        key_hi=key_hi,
                        vel_lo=vel_lo,
                        vel_hi=vel_hi,
                        sample_id=sample_id,
                        pan=pan,
                        release_sec=release_sec,
                        attenuation_db=attenuation_db,
                        root_key=root_key,
                        coarse_tune=coarse,
                        fine_tune=fine,
                        sample_modes=sample_modes,
                    )
                )

    def info(self) -> Dict[str, object]:
        return {
            "path": str(self.path),
            "name": self.path.name,
            "preset_name": self.preset_name,
            "size_mb": round(self.file_size_bytes / (1024 * 1024), 1),
            "sample_count": len(self.samples),
            "zone_count": len(self.zones),
        }

    def match_zones(self, pitch: int, velocity: int) -> List[Sf2Zone]:
        v = max(1, min(127, int(velocity)))
        p = max(0, min(127, int(pitch)))
        matches = [
            z
            for z in self.zones
            if z.key_lo <= p <= z.key_hi and z.vel_lo <= v <= z.vel_hi
        ]
        if matches:
            return matches
        # Fallback to nearest velocity/pitch zone
        key_matches = [z for z in self.zones if z.key_lo <= p <= z.key_hi]
        pool = key_matches if key_matches else self.zones
        if not pool:
            return []
        best = min(
            pool,
            key=lambda z: (
                0 if z.key_lo <= p <= z.key_hi else min(abs(p - z.key_lo), abs(p - z.key_hi)),
                0 if z.vel_lo <= v <= z.vel_hi else min(abs(v - z.vel_lo), abs(v - z.vel_hi)),
            ),
        )
        return [
            z
            for z in pool
            if z.key_lo == best.key_lo
            and z.key_hi == best.key_hi
            and z.vel_lo == best.vel_lo
            and z.vel_hi == best.vel_hi
        ]

    def load_sample_pcm(self, sample_id: int) -> np.ndarray:
        with self._lock:
            cached = self._pcm_cache.get(sample_id)
            if cached is not None:
                self._pcm_cache.move_to_end(sample_id)
                return cached

        hdr = self.samples[sample_id]
        n_frames = max(0, hdr.end - hdr.start)
        if n_frames == 0:
            return np.zeros(0, dtype=np.float32)

        byte_offset = self.smpl_offset + hdr.start * 2
        with self.path.open("rb") as f:
            f.seek(byte_offset)
            raw = f.read(n_frames * 2)

        pcm = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0

        with self._lock:
            self._pcm_cache[sample_id] = pcm
            if len(self._pcm_cache) > self._cache_limit:
                self._pcm_cache.popitem(last=False)
        return pcm


_SF2_CACHE: Dict[str, Sf2SoundFont] = {}
_SF2_CACHE_LOCK = threading.Lock()


def get_soundfont(sf2_path: str) -> Sf2SoundFont:
    resolved = str(Path(sf2_path))
    with _SF2_CACHE_LOCK:
        sf = _SF2_CACHE.get(resolved)
        if sf is None:
            sf = Sf2SoundFont(resolved)
            _SF2_CACHE[resolved] = sf
        return sf


def _compute_note_release_sec(
    note: NoteEvent, pedals: Sequence[PedalSegment]
) -> float:
    """Compute effective key+pedal hold end timestamp in seconds."""
    release_sec = note.end_sec
    for seg in pedals:
        if seg.start_sec <= release_sec <= seg.end_sec:
            release_sec = max(release_sec, seg.end_sec)
        elif note.start_sec <= seg.start_sec <= release_sec:
            release_sec = max(release_sec, seg.end_sec)
    return release_sec


def _render_zone_audio(
    sf: Sf2SoundFont,
    zone: Sf2Zone,
    pitch: int,
    hold_frames: int,
) -> np.ndarray:
    hdr = sf.samples[zone.sample_id]
    pcm = sf.load_sample_pcm(zone.sample_id)
    if len(pcm) == 0:
        return np.zeros(0, dtype=np.float32)

    root = zone.root_key if zone.root_key is not None else hdr.orig_pitch
    semitones = (pitch - root) + zone.coarse_tune + (zone.fine_tune + hdr.pitch_correction) / 100.0
    rate_ratio = (hdr.sample_rate / float(TARGET_SAMPLE_RATE)) * (2.0 ** (semitones / 12.0))

    rel_frames = max(int(0.05 * TARGET_SAMPLE_RATE), int(round(zone.release_sec * TARGET_SAMPLE_RATE)))
    total_out_frames = hold_frames + rel_frames

    # Fast path when sample is already 1:1 pitch and sample rate
    if abs(rate_ratio - 1.0) < 1e-4:
        if zone.sample_modes == 1 and hdr.loop_end > hdr.loop_start:
            loop_start_rel = max(0, hdr.loop_start - hdr.start)
            loop_end_rel = min(len(pcm), hdr.loop_end - hdr.start)
            if loop_end_rel > loop_start_rel and total_out_frames > loop_end_rel:
                pre = pcm[:loop_end_rel]
                loop_body = pcm[loop_start_rel:loop_end_rel]
                needed = total_out_frames - len(pre)
                reps = int(math.ceil(needed / len(loop_body)))
                audio = np.concatenate([pre, np.tile(loop_body, reps)[:needed]])
            else:
                audio = pcm[:total_out_frames].copy()
        else:
            audio = pcm[:total_out_frames].copy()
    else:
        src_len_needed = int(total_out_frames * rate_ratio) + 4
        if zone.sample_modes == 1 and hdr.loop_end > hdr.loop_start:
            loop_start_rel = max(0, hdr.loop_start - hdr.start)
            loop_end_rel = min(len(pcm), hdr.loop_end - hdr.start)
            if loop_end_rel > loop_start_rel and src_len_needed > loop_end_rel:
                pre = pcm[:loop_end_rel]
                loop_body = pcm[loop_start_rel:loop_end_rel]
                needed = src_len_needed - len(pre)
                reps = int(math.ceil(needed / len(loop_body)))
                src = np.concatenate([pre, np.tile(loop_body, reps)[:needed]])
            else:
                src = pcm[:src_len_needed]
        else:
            src = pcm[:src_len_needed]

        out_len = min(total_out_frames, int(len(src) / rate_ratio))
        if out_len <= 1:
            return np.zeros(0, dtype=np.float32)
        src_positions = np.arange(out_len, dtype=np.float64) * rate_ratio
        src_positions = np.clip(src_positions, 0, len(src) - 1)
        audio = np.interp(src_positions, np.arange(len(src)), src).astype(np.float32)

    # Apply damper fade-out after hold_frames
    if len(audio) > hold_frames:
        tail_len = len(audio) - hold_frames
        # Natural exponential piano damper decay
        t_norm = np.linspace(0.0, 1.0, tail_len, dtype=np.float32)
        fade = np.exp(-5.2 * t_norm) * (1.0 - t_norm * 0.08)
        fade[-1] = 0.0
        audio[hold_frames:] *= fade

    # Short anti-click attack ramp (2ms)
    atk = min(len(audio), 88)
    if atk > 1:
        audio[:atk] *= np.linspace(0.0, 1.0, atk, dtype=np.float32)
    return audio


def render_midi_with_sf2(
    notes: Sequence[NoteEvent],
    velocities: Sequence[int],
    pedals: Sequence[PedalSegment],
    sf2_path: str,
) -> bytes:
    """Render MIDI notes + sustain pedals into a 16-bit stereo 44.1kHz WAV using an SF2 SoundFont."""
    sf = get_soundfont(sf2_path)
    if not notes:
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(2)
            wf.setsampwidth(2)
            wf.setframerate(TARGET_SAMPLE_RATE)
            wf.writeframes(b"\x00" * 4410 * 4)
        return buf.getvalue()

    hold_ends = [_compute_note_release_sec(n, pedals) for n in notes]
    max_end_sec = max(hold_ends) + 1.8
    total_frames = int(math.ceil(max_end_sec * TARGET_SAMPLE_RATE)) + 4096
    mix = np.zeros((total_frames, 2), dtype=np.float32)

    for note, vel, hold_end in zip(notes, velocities, hold_ends):
        zones = sf.match_zones(note.pitch, vel)
        if not zones:
            continue

        start_frame = max(0, int(round(note.start_sec * TARGET_SAMPLE_RATE)))
        hold_frames = max(int(0.03 * TARGET_SAMPLE_RATE), int(round((hold_end - note.start_sec) * TARGET_SAMPLE_RATE)))

        # Acoustic piano velocity scaling: wide dynamic contrast between pp whispers and ff peaks
        norm_v = max(0.03, min(1.0, vel / 127.0))
        vel_gain = (0.04 + 0.96 * (norm_v ** 2.10)) * 0.78

        for zone in zones:
            mono = _render_zone_audio(sf, zone, note.pitch, hold_frames)
            if len(mono) == 0:
                continue

            atten_gain = 10.0 ** (-zone.attenuation_db / 20.0)
            g = vel_gain * atten_gain

            # Equal-power stereo pan (-500 left .. +500 right)
            pan_norm = (zone.pan + 500.0) / 1000.0
            angle = pan_norm * (math.pi * 0.5)
            l_gain = g * math.cos(angle)
            r_gain = g * math.sin(angle)

            end_frame = min(total_frames, start_frame + len(mono))
            seg_len = end_frame - start_frame
            if seg_len <= 0:
                continue
            mix[start_frame:end_frame, 0] += mono[:seg_len] * l_gain
            mix[start_frame:end_frame, 1] += mono[:seg_len] * r_gain

    # Trim trailing silence cleanly
    abs_mix = np.max(np.abs(mix), axis=1)
    nonzero = np.where(abs_mix > 1e-4)[0]
    if len(nonzero):
        trim_end = min(total_frames, int(nonzero[-1]) + int(0.35 * TARGET_SAMPLE_RATE))
        mix = mix[:trim_end]
    else:
        mix = mix[: TARGET_SAMPLE_RATE // 2]

    # Soft master limiter so loud chords stay warm without digital clipping
    peak = float(np.max(np.abs(mix))) if len(mix) else 0.0
    if peak > 0.92:
        mix = np.tanh(mix / max(0.92, peak * 0.95)) * 0.92

    pcm_i16 = np.clip(mix * 32767.0, -32768.0, 32767.0).astype("<i2")
    out = io.BytesIO()
    with wave.open(out, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(TARGET_SAMPLE_RATE)
        wf.writeframes(pcm_i16.tobytes())
    return out.getvalue()
