"""Command-line interface for single or batch Pop Piano MIDI velocity humanization."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import List

from humanizer.ai_director import AiConfig, analyze_sections_locally, analyze_sections_with_ai
from humanizer.engine import HumanizeOptions, humanize_notes
from humanizer.midi_io import apply_humanization_to_midi_bytes, parse_midi_bytes
from humanizer.pedal import generate_auto_pedal
from humanizer.presets import POP_PRESETS


def process_file(
    input_path: Path,
    output_path: Path,
    preset_id: str,
    seed: int,
    pedal_mode: str,
    texture_mode: str,
    use_ai: bool,
    ai_cfg: AiConfig,
) -> None:
    raw = input_path.read_bytes()
    parsed = parse_midi_bytes(raw)
    if not parsed.notes:
        print(f"[跳过] {input_path.name}: 未检测到有效音符")
        return

    analysis = (
        analyze_sections_with_ai(parsed, preset_id, ai_cfg)
        if use_ai
        else analyze_sections_locally(parsed)
    )
    options = HumanizeOptions(
        preset_id=preset_id,
        seed=seed,
        texture_mode=texture_mode,
        sections=analysis.sections,
    )
    result = humanize_notes(parsed.notes, options)
    pedal_res = generate_auto_pedal(
        parsed.notes,
        parsed.ticks_per_beat,
        parsed.bpm,
        preset_id,
        parsed.pedals,
        pedal_mode,
    )
    out_bytes = apply_humanization_to_midi_bytes(
        raw,
        parsed.notes,
        result.velocities,
        pedal_segments=pedal_res.segments,
        replace_pedals=pedal_res.applied_mode in ("generated", "disabled"),
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(out_bytes)
    s = result.stats
    print(
        f"[完成] {input_path.name} -> {output_path.name} | "
        f"音符={s['note_count']} 乐句={s['phrase_count']} 踏板={len(pedal_res.segments)} | "
        f"原力度={s['original_min']}~{s['original_max']}(均值{s['original_avg']}) -> "
        f"新力度={s['humanized_min']}~{s['humanized_max']}(均值{s['humanized_avg']})"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="流行钢琴 MIDI 力度拟人化命令行工具")
    parser.add_argument("input", help="输入 .mid/.midi 文件路径，或包含 MIDI 文件的文件夹")
    parser.add_argument("-o", "--output", help="输出文件或输出文件夹路径（默认在原文件名后加 _humanized）")
    parser.add_argument(
        "-p",
        "--preset",
        default="pop_ballad",
        choices=list(POP_PRESETS.keys()),
        help="流行钢琴风格预设 (默认 pop_ballad)",
    )
    parser.add_argument("--seed", type=int, default=42, help="随机种子 (默认 42)")
    parser.add_argument(
        "--pedal",
        default="smart",
        choices=["smart", "replace", "keep", "remove"],
        help="自动延音踏板模式 (默认 smart: 无踏板时自动生成)",
    )
    parser.add_argument(
        "--texture",
        default="auto",
        choices=["auto", "solo", "accomp", "balanced"],
        help="演奏编制模式 (auto 自动识别 / solo 独奏突出主旋律 / accomp 纯伴奏 / balanced 均衡不强分主旋律)",
    )
    parser.add_argument("--use-ai", action="store_true", help="启用 AI 乐句分段导演（需提供 API Key）")
    parser.add_argument("--ai-url", default="https://api.deepseek.com/v1", help="OpenAI 兼容接口 Base URL")
    parser.add_argument("--ai-key", default="", help="AI 接口 API Key")
    parser.add_argument("--ai-model", default="deepseek-chat", help="AI 模型名称")
    parser.add_argument("--mood", default="", help="给 AI 的额外演奏情绪提示")
    args = parser.parse_args()

    in_path = Path(args.input).resolve()
    if not in_path.exists():
        raise SystemExit(f"找不到输入路径: {in_path}")

    ai_cfg = AiConfig(
        base_url=args.ai_url,
        api_key=args.ai_key,
        model=args.ai_model,
        mood_prompt=args.mood,
    )

    if in_path.is_file():
        out_path = (
            Path(args.output).resolve()
            if args.output
            else in_path.with_name(f"{in_path.stem}_humanized{in_path.suffix}")
        )
        process_file(in_path, out_path, args.preset, args.seed, args.pedal, args.texture, args.use_ai, ai_cfg)
        return

    # Directory batch mode
    midi_files: List[Path] = sorted(
        [p for p in in_path.iterdir() if p.is_file() and p.suffix.lower() in (".mid", ".midi")]
    )
    if not midi_files:
        raise SystemExit(f"文件夹中未找到 .mid/.midi 文件: {in_path}")

    out_dir = Path(args.output).resolve() if args.output else in_path / "humanized_output"
    for f in midi_files:
        process_file(f, out_dir / f.name, args.preset, args.seed, args.pedal, args.texture, args.use_ai, ai_cfg)


if __name__ == "__main__":
    main()
