"""Musical structure analyzer and optional LLM-powered AI phrase director."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence

import numpy as np
import requests

from .engine import SectionDirective
from .midi_io import NoteEvent, ParsedMidi


@dataclass
class AiConfig:
    """OpenAI-compatible LLM endpoint settings (optional)."""

    base_url: str = "https://api.deepseek.com/v1"
    api_key: str = ""
    model: str = "deepseek-chat"
    mood_prompt: str = ""
    timeout_sec: int = 30


@dataclass
class AiAnalysisResult:
    mode: str  # "llm" | "local_heuristic"
    overall_comment: str
    sections: List[SectionDirective]
    recommended_preset: Optional[str] = None
    warning: Optional[str] = None

    def to_dict(self) -> Dict[str, object]:
        return {
            "mode": self.mode,
            "overall_comment": self.overall_comment,
            "recommended_preset": self.recommended_preset,
            "warning": self.warning,
            "sections": [s.to_dict() for s in self.sections],
        }


def _summarize_bars(notes: Sequence[NoteEvent], total_bars: int) -> List[Dict[str, object]]:
    """Build compact per-bar musical statistics for local or LLM phrase analysis."""
    bars: Dict[int, List[NoteEvent]] = {}
    for n in notes:
        bars.setdefault(n.bar_index, []).append(n)

    digest: List[Dict[str, object]] = []
    for b in range(max(1, total_bars)):
        b_notes = bars.get(b, [])
        if not b_notes:
            digest.append(
                {
                    "bar": b + 1,
                    "count": 0,
                    "avg_pitch": 0,
                    "max_pitch": 0,
                    "min_pitch": 0,
                    "span": 0,
                }
            )
            continue
        pitches = [n.pitch for n in b_notes]
        digest.append(
            {
                "bar": b + 1,
                "count": len(b_notes),
                "avg_pitch": round(sum(pitches) / len(pitches), 1),
                "max_pitch": max(pitches),
                "min_pitch": min(pitches),
                "span": max(pitches) - min(pitches),
            }
        )
    return digest


def analyze_sections_locally(parsed: ParsedMidi) -> AiAnalysisResult:
    """Analyze Pop Piano section energy locally from note density and pitch register."""
    total_bars = max(1, parsed.total_bars)
    digest = _summarize_bars(parsed.notes, total_bars)
    if not parsed.notes or total_bars <= 2:
        return AiAnalysisResult(
            mode="local_heuristic",
            overall_comment="曲目较短，已采用整体自然拱形呼吸曲线（温和起音 -> 中段推进 -> 柔美收尾）。",
            sections=[
                SectionDirective(
                    start_bar=0,
                    end_bar=max(0, total_bars - 1),
                    label="整曲乐句",
                    energy_offset=0.0,
                    dynamic_curve="arch",
                    intensity=1.0,
                    notes="自然呼吸推进",
                )
            ],
        )

    counts = np.array([d["count"] for d in digest], dtype=np.float64)
    max_pitches = np.array([d["max_pitch"] for d in digest], dtype=np.float64)
    spans = np.array([d["span"] for d in digest], dtype=np.float64)

    # Energy score per bar combines note density, upper melody height, and hand span
    c_norm = counts / max(1.0, float(np.max(counts)))
    p_valid = max_pitches[max_pitches > 0]
    p_base = float(np.min(p_valid)) if len(p_valid) else 60.0
    p_range = max(1.0, (float(np.max(p_valid)) - p_base) if len(p_valid) else 12.0)
    p_norm = np.where(max_pitches > 0, (max_pitches - p_base) / p_range, 0.0)
    s_norm = spans / max(1.0, float(np.max(spans)))
    energy = 0.50 * c_norm + 0.30 * p_norm + 0.20 * s_norm

    # Segment into 2-bar or 4-bar blocks depending on song length
    block_size = 4 if total_bars >= 12 else 2
    sections: List[SectionDirective] = []
    mean_e = float(np.mean(energy))

    for start in range(0, total_bars, block_size):
        end = min(total_bars - 1, start + block_size - 1)
        block_e = float(np.mean(energy[start : end + 1]))
        next_e = (
            float(np.mean(energy[end + 1 : min(total_bars, end + 1 + block_size)]))
            if end + 1 < total_bars
            else block_e - 0.15
        )
        rel = block_e - mean_e

        is_intro = start == 0 and total_bars >= 6 and rel < 0.05
        is_outro = end == total_bars - 1 and total_bars >= 6 and block_e <= mean_e + 0.08
        is_building = end + 1 < total_bars and (next_e - block_e) >= 0.08
        is_dropping = end + 1 < total_bars and (block_e - next_e) >= 0.14

        if is_intro:
            label = "前奏 / 轻柔导入"
            offset = -8.0
            curve = "crescendo"
            note_txt = "柔和进入，逐步为后续主旋律蓄力推进"
        elif is_outro:
            label = "尾奏 / 渐弱收束"
            offset = -9.0
            curve = "decrescendo"
            note_txt = "情绪逐步沉静，尾音留白"
        elif is_building and rel < 0.14:
            label = "导歌 / 渐强推进"
            offset = max(-5.0, rel * 14.0)
            curve = "crescendo"
            note_txt = "顺滑积蓄能量，一路推向下一段高潮"
        elif rel >= 0.12:
            label = "副歌 / 情绪高潮"
            offset = min(14.0, 5.0 + rel * 24.0)
            curve = "decrescendo" if is_dropping else "climax"
            note_txt = "密度与音域走高，饱满支撑副歌张力"
        elif rel <= -0.10:
            label = "主歌 / 叙事留白"
            offset = max(-10.0, -3.0 + rel * 18.0)
            curve = "crescendo" if is_building else "arch"
            note_txt = "保持克制与呼吸感，突出人声/旋律空间"
        else:
            label = "过渡 / 递进发展"
            offset = rel * 14.0
            curve = "crescendo" if is_building else ("decrescendo" if is_dropping else "arch")
            note_txt = "平稳衔接前后乐段情绪"

        sections.append(
            SectionDirective(
                start_bar=start,
                end_bar=end,
                label=label,
                energy_offset=round(offset, 1),
                dynamic_curve=curve,
                intensity=1.0,
                notes=note_txt,
            )
        )

    # Merge adjacent sections with identical label & curve
    merged: List[SectionDirective] = []
    for sec in sections:
        if merged and merged[-1].label == sec.label and merged[-1].dynamic_curve == sec.dynamic_curve:
            merged[-1].end_bar = sec.end_bar
            merged[-1].energy_offset = round((merged[-1].energy_offset + sec.energy_offset) / 2.0, 1)
        else:
            merged.append(sec)

    has_climax = any("高潮" in s.label or "副歌" in s.label for s in merged)
    comment = (
        f"本地智能分析完成：共识别 {len(merged)} 个乐段（全曲 {total_bars} 小节），"
        + ("已自动在音符密集/高音区标记副歌推进与结尾收束。" if has_climax else "整体织体较平稳，已配置自然拱形呼吸起伏。")
    )
    return AiAnalysisResult(
        mode="local_heuristic",
        overall_comment=comment,
        sections=merged,
    )


def _extract_json_block(text: str) -> Dict[str, object]:
    """Parse JSON from raw LLM output (handling optional markdown code fences)."""
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned, flags=re.IGNORECASE)
    if fence:
        cleaned = fence.group(1).strip()
    else:
        brace_match = re.search(r"\{[\s\S]*\}", cleaned)
        if brace_match:
            cleaned = brace_match.group(0)
    return json.loads(cleaned)


def analyze_sections_with_ai(
    parsed: ParsedMidi,
    preset_id: str,
    config: AiConfig,
) -> AiAnalysisResult:
    """Analyze musical structure with an OpenAI-compatible LLM, falling back cleanly if unavailable."""
    base_url = (config.base_url or "").strip().rstrip("/")
    api_key = (config.api_key or "").strip()
    is_local_ollama = "localhost" in base_url or "127.0.0.1" in base_url

    if not api_key and not is_local_ollama:
        return analyze_sections_locally(parsed)

    total_bars = max(1, parsed.total_bars)
    digest = _summarize_bars(parsed.notes, total_bars)
    # Compact digest if very long so prompt stays concise
    if len(digest) > 64:
        step = max(2, len(digest) // 48)
        compact = []
        for idx in range(0, len(digest), step):
            chunk = digest[idx : idx + step]
            compact.append(
                {
                    "bars": f"{chunk[0]['bar']}-{chunk[-1]['bar']}",
                    "avg_count": round(sum(c["count"] for c in chunk) / len(chunk), 1),
                    "max_pitch": max(c["max_pitch"] for c in chunk),
                    "avg_span": round(sum(c["span"] for c in chunk) / len(chunk), 1),
                }
            )
        digest_payload = compact
    else:
        digest_payload = digest

    system_prompt = (
        "你是一位经验丰富的流行钢琴制作人与演奏家。你需要根据给定 MIDI 的逐小节乐谱摘要，"
        "划分歌曲段落（如前奏、主歌、导歌、副歌、桥段、尾奏），并给出每一段的力度动态导演指令。"
        "你必须只返回合法 JSON，不要输出多余文字。JSON 格式：\n"
        "{\n"
        '  "overall_comment": "简明中文点评（40字以内）",\n'
        '  "recommended_preset": "pop_ballad | pop_chorus | pop_acg | pop_rnb",\n'
        '  "sections": [\n'
        "    {\n"
        '      "start_bar": 1,\n'
        '      "end_bar": 4,\n'
        '      "label": "主歌 A",\n'
        '      "energy_offset": -3,\n'
        '      "dynamic_curve": "arch | crescendo | decrescendo | steady | climax",\n'
        '      "intensity": 1.0,\n'
        '      "notes": "轻柔诉说，旋律自然起伏"\n'
        "    }\n"
        "  ]\n"
        "}\n"
        "注意：start_bar 和 end_bar 使用 1-based 小节号并覆盖 1 到总小节数；energy_offset 范围 [-15, 15]；intensity 范围 [0.4, 1.6]。"
    )

    user_prompt = (
        f"曲目信息：总小节={total_bars}，BPM={round(parsed.bpm, 1)}，拍号={parsed.time_signature}，"
        f"当前预设={preset_id}。\n"
        f"用户额外演奏要求：{config.mood_prompt.strip() or '自然真实的流行钢琴表达'}\n"
        f"各小节统计摘要：\n{json.dumps(digest_payload, ensure_ascii=False)}"
    )

    endpoint = f"{base_url}/chat/completions" if not base_url.endswith("/chat/completions") else base_url
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    payload = {
        "model": (config.model or "deepseek-chat").strip(),
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.4,
    }

    try:
        resp = requests.post(endpoint, headers=headers, json=payload, timeout=config.timeout_sec)
        resp.raise_for_status()
        body = resp.json()
        content = body["choices"][0]["message"]["content"]
        parsed_json = _extract_json_block(content)

        raw_sections = parsed_json.get("sections", [])
        valid_curves = {"arch", "crescendo", "decrescendo", "steady", "climax"}
        sections: List[SectionDirective] = []
        for item in raw_sections:
            sb = max(0, min(total_bars - 1, int(item.get("start_bar", 1)) - 1))
            eb = max(sb, min(total_bars - 1, int(item.get("end_bar", total_bars)) - 1))
            curve = str(item.get("dynamic_curve", "arch")).lower()
            if curve not in valid_curves:
                curve = "arch"
            offset = max(-18.0, min(18.0, float(item.get("energy_offset", 0.0))))
            intensity = max(0.3, min(1.8, float(item.get("intensity", 1.0))))
            sections.append(
                SectionDirective(
                    start_bar=sb,
                    end_bar=eb,
                    label=str(item.get("label", "乐段"))[:24],
                    energy_offset=round(offset, 1),
                    dynamic_curve=curve,
                    intensity=round(intensity, 2),
                    notes=str(item.get("notes", ""))[:60],
                )
            )

        if not sections:
            raise ValueError("AI returned empty sections")

        rec_preset = parsed_json.get("recommended_preset")
        if rec_preset not in {"pop_ballad", "pop_chorus", "pop_acg", "pop_rnb"}:
            rec_preset = None

        return AiAnalysisResult(
            mode="llm",
            overall_comment=str(parsed_json.get("overall_comment", "AI 乐句分析已完成")),
            recommended_preset=rec_preset,
            sections=sections,
        )
    except Exception as exc:
        fallback = analyze_sections_locally(parsed)
        fallback.warning = f"AI 接口调用失败，已自动切换为本地智能分段分析（原因：{exc}）"
        return fallback
