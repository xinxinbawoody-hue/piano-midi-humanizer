"""Pop Piano presets for expressive MIDI velocity humanization."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Dict, List


@dataclass(frozen=True)
class PopPreset:
    """Configuration preset tailored to a specific Pop Piano playing style."""

    id: str
    name: str
    subtitle: str
    description: str
    base_velocity: int
    melody_boost: float
    bass_boost: float
    inner_attenuation: float
    phrase_depth: float
    groove_strength: float
    arpeggio_smoothing: float
    human_jitter: float
    original_blend: float
    min_velocity: int
    max_velocity: int
    backbeat_accent: float
    subdivision_softness: float

    def to_dict(self) -> Dict[str, object]:
        return asdict(self)


POP_PRESETS: Dict[str, PopPreset] = {
    "pop_ballad": PopPreset(
        id="pop_ballad",
        name="流行抒情 (Pop Ballad)",
        subtitle="温柔呼吸 · 旋律歌唱",
        description="适合慢歌、抒情弹唱与主歌伴奏。突出右手高音主旋律，柔化中间分解和弦，营造细腻的乐句渐强与收尾呼吸感。",
        base_velocity=74,
        melody_boost=18.0,
        bass_boost=5.0,
        inner_attenuation=14.0,
        phrase_depth=18.0,
        groove_strength=7.5,
        arpeggio_smoothing=0.42,
        human_jitter=3.2,
        original_blend=0.20,
        min_velocity=20,
        max_velocity=120,
        backbeat_accent=-2.0,
        subdivision_softness=9.5,
    ),
    "pop_chorus": PopPreset(
        id="pop_chorus",
        name="流行副歌 (Pop Chorus)",
        subtitle="饱满推进 · 情绪张力",
        description="适合流行副歌、柱式和弦扫拍与高潮段落。强化强拍与反拍推进感，动态范围更宽，让和弦更有冲击力而不刺耳。",
        base_velocity=84,
        melody_boost=19.0,
        bass_boost=9.0,
        inner_attenuation=10.0,
        phrase_depth=20.0,
        groove_strength=10.0,
        arpeggio_smoothing=0.35,
        human_jitter=3.6,
        original_blend=0.20,
        min_velocity=28,
        max_velocity=124,
        backbeat_accent=5.5,
        subdivision_softness=5.5,
    ),
    "pop_acg": PopPreset(
        id="pop_acg",
        name="日系流行 / ACG (J-Pop & Anime)",
        subtitle="颗粒晶莹 · 跑动灵动",
        description="适合二次元钢琴、快节奏分解和弦与华丽音阶跑动。高速连音顺滑过渡、上行明亮渐强，高音区清脆通透。",
        base_velocity=78,
        melody_boost=20.0,
        bass_boost=6.0,
        inner_attenuation=13.0,
        phrase_depth=18.0,
        groove_strength=8.5,
        arpeggio_smoothing=0.45,
        human_jitter=2.6,
        original_blend=0.20,
        min_velocity=24,
        max_velocity=122,
        backbeat_accent=2.5,
        subdivision_softness=6.5,
    ),
    "pop_rnb": PopPreset(
        id="pop_rnb",
        name="R&B / Neo-Soul 律动",
        subtitle="二四反拍 · 柔滑微醺",
        description="适合现代 R&B、都市流行与爵士流行和弦。重点强调 2/4 拍反拍弹性，内声部轻柔如羽毛，富有律动呼吸。",
        base_velocity=75,
        melody_boost=15.0,
        bass_boost=7.0,
        inner_attenuation=16.0,
        phrase_depth=15.0,
        groove_strength=11.5,
        arpeggio_smoothing=0.40,
        human_jitter=4.2,
        original_blend=0.20,
        min_velocity=20,
        max_velocity=118,
        backbeat_accent=7.5,
        subdivision_softness=11.5,
    ),
}


def get_preset(preset_id: str) -> PopPreset:
    """Return a PopPreset by id, falling back to pop_ballad if unknown."""
    return POP_PRESETS.get(preset_id, POP_PRESETS["pop_ballad"])


def list_presets() -> List[Dict[str, object]]:
    """Return all presets serialized as dictionaries."""
    return [preset.to_dict() for preset in POP_PRESETS.values()]
