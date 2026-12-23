"""Local web server for Pop Piano MIDI Humanizer.

Copyright (C) 2026 Woody (xinxinbawoody-hue)
SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import mimetypes
import os
import socket
import sys
import threading
import webbrowser
from collections import OrderedDict
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse
from urllib.request import ProxyHandler, build_opener

from humanizer.ai_director import AiConfig, analyze_sections_locally, analyze_sections_with_ai
from humanizer.engine import HumanizeOptions, SectionDirective, humanize_notes
from humanizer.midi_io import (
    NoteEvent,
    PedalSegment,
    apply_full_edits_to_midi_bytes,
    apply_humanization_to_midi_bytes,
    parse_midi_bytes,
)
from humanizer.pedal import generate_auto_pedal
from humanizer.presets import list_presets
from humanizer.sample_midi import create_sample_pop_piano_midi
from humanizer.sf2_renderer import DEFAULT_SF2_PATH, get_soundfont, render_midi_with_sf2

APP_ID = "piano-midi-humanizer"
APP_VERSION = "1.0.1"
ROOT_DIR = Path(__file__).resolve().parent
STATIC_DIR = ROOT_DIR / "static"
MAX_BODY_BYTES = 12 * 1024 * 1024  # 12 MB
_WAV_CACHE: "OrderedDict[str, bytes]" = OrderedDict()
_WAV_CACHE_LOCK = threading.Lock()
_WAV_CACHE_LIMIT = 10


def _build_sections_from_payload(raw_sections: Any, total_bars: int) -> List[SectionDirective]:
    if not isinstance(raw_sections, list):
        return []
    result: List[SectionDirective] = []
    for item in raw_sections:
        if not isinstance(item, dict):
            continue
        sb = max(0, min(total_bars - 1, int(item.get("start_bar", 0))))
        eb = max(sb, min(total_bars - 1, int(item.get("end_bar", total_bars - 1))))
        result.append(
            SectionDirective(
                start_bar=sb,
                end_bar=eb,
                label=str(item.get("label", "乐段")),
                energy_offset=float(item.get("energy_offset", 0.0)),
                dynamic_curve=str(item.get("dynamic_curve", "arch")),
                intensity=float(item.get("intensity", 1.0)),
                notes=str(item.get("notes", "")),
                level=str(item.get("level", "auto")),
            )
        )
    return result


def process_humanize_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Run parsing, optional AI/local section analysis, and MIDI velocity humanization."""
    midi_b64 = payload.get("midi_base64")
    if not isinstance(midi_b64, str) or not midi_b64.strip():
        raise ValueError("缺少 MIDI 文件数据 (midi_base64)")

    raw_bytes = base64.b64decode(midi_b64)
    parsed = parse_midi_bytes(raw_bytes)
    if not parsed.notes:
        raise ValueError("该 MIDI 文件中没有检测到有效音符 (note_on)")

    opt_dict = payload.get("options") or {}
    preset_id = str(opt_dict.get("preset_id", "pop_ballad"))

    use_ai = bool(payload.get("use_ai", False))
    ai_cfg_raw = payload.get("ai_config") or {}
    ai_analysis_dict: Optional[Dict[str, Any]] = None

    provided_sections = _build_sections_from_payload(opt_dict.get("sections"), parsed.total_bars)
    sections = provided_sections

    if not sections:
        if use_ai:
            ai_cfg = AiConfig(
                base_url=str(ai_cfg_raw.get("base_url", "https://api.deepseek.com/v1")),
                api_key=str(ai_cfg_raw.get("api_key", "")),
                model=str(ai_cfg_raw.get("model", "deepseek-chat")),
                mood_prompt=str(ai_cfg_raw.get("mood_prompt", "")),
            )
            analysis = analyze_sections_with_ai(parsed, preset_id, ai_cfg)
        else:
            analysis = analyze_sections_locally(parsed)
        sections = analysis.sections
        ai_analysis_dict = analysis.to_dict()

    def _opt_float(key: str) -> Optional[float]:
        val = opt_dict.get(key)
        return None if val is None else float(val)

    def _opt_int(key: str) -> Optional[int]:
        val = opt_dict.get(key)
        return None if val is None else int(val)

    options = HumanizeOptions(
        preset_id=preset_id,
        base_velocity=_opt_int("base_velocity"),
        melody_boost=_opt_float("melody_boost"),
        bass_boost=_opt_float("bass_boost"),
        inner_attenuation=_opt_float("inner_attenuation"),
        phrase_depth=_opt_float("phrase_depth"),
        groove_strength=_opt_float("groove_strength"),
        arpeggio_smoothing=_opt_float("arpeggio_smoothing"),
        human_jitter=_opt_float("human_jitter"),
        original_blend=_opt_float("original_blend"),
        min_velocity=_opt_int("min_velocity"),
        max_velocity=_opt_int("max_velocity"),
        backbeat_accent=_opt_float("backbeat_accent"),
        subdivision_softness=_opt_float("subdivision_softness"),
        seed=int(opt_dict.get("seed", 42)),
        texture_mode=str(opt_dict.get("texture_mode", "auto")),
        expressiveness=float(opt_dict.get("expressiveness", 1.0)),
        figure_depth=float(opt_dict.get("figure_depth", 1.5)),
        section_contrast=float(opt_dict.get("section_contrast", 1.0)),
        sections=sections,
    )

    result = humanize_notes(parsed.notes, options)
    pedal_mode = str(opt_dict.get("pedal_mode", "smart"))
    pedal_res = generate_auto_pedal(
        notes=parsed.notes,
        ticks_per_beat=parsed.ticks_per_beat,
        bpm=parsed.bpm,
        preset_id=preset_id,
        existing_pedals=parsed.pedals,
        pedal_mode=pedal_mode,
    )
    replace_pedals = pedal_res.applied_mode in ("generated", "disabled")
    out_bytes = apply_humanization_to_midi_bytes(
        raw_bytes,
        parsed.notes,
        result.velocities,
        pedal_segments=pedal_res.segments,
        replace_pedals=replace_pedals,
    )

    enriched_notes = []
    for note, detail in zip(parsed.notes, result.details):
        item = note.to_dict()
        item["role"] = detail.role
        item["phrase_id"] = detail.phrase_id
        item["original_velocity"] = detail.original_velocity
        item["new_velocity"] = detail.new_velocity
        enriched_notes.append(item)

    return {
        "filename": str(payload.get("filename", "piano.mid")),
        "summary": parsed.summary(),
        "stats": result.stats,
        "effective_params": result.effective_params,
        "ai_analysis": ai_analysis_dict,
        "original_pedals": [p.to_dict() for p in parsed.pedals],
        "pedal_info": pedal_res.to_dict(),
        "notes": enriched_notes,
        "humanized_midi_base64": base64.b64encode(out_bytes).decode("ascii"),
    }


def render_wav_from_payload(payload: Dict[str, Any]) -> bytes:
    """Render note/pedal timeline via SF2 SoundFont with in-memory LRU caching."""
    sf2_path = str(payload.get("sf2_path") or DEFAULT_SF2_PATH).strip()
    raw_notes = payload.get("notes") or []
    raw_pedals = payload.get("pedals") or []
    if not isinstance(raw_notes, list) or not raw_notes:
        raise ValueError("缺少可渲染的音符数据")

    cache_obj = {"sf2_path": sf2_path, "notes": raw_notes, "pedals": raw_pedals}
    cache_key = hashlib.sha1(json.dumps(cache_obj, sort_keys=True).encode("utf-8")).hexdigest()

    with _WAV_CACHE_LOCK:
        cached = _WAV_CACHE.get(cache_key)
        if cached is not None:
            _WAV_CACHE.move_to_end(cache_key)
            return cached

    notes: List[NoteEvent] = []
    velocities: List[int] = []
    for idx, item in enumerate(raw_notes):
        pitch = max(0, min(127, int(item.get("pitch", 60))))
        vel = max(1, min(127, int(item.get("velocity", 80))))
        s_sec = max(0.0, float(item.get("start_sec", 0.0)))
        e_sec = max(s_sec + 0.03, float(item.get("end_sec", s_sec + 0.25)))
        notes.append(
            NoteEvent(
                index=idx,
                track=0,
                msg_index=idx,
                channel=0,
                pitch=pitch,
                velocity=vel,
                start_tick=0,
                end_tick=1,
                start_sec=s_sec,
                end_sec=e_sec,
                start_beat=0.0,
                duration_beats=0.5,
                bar_index=0,
                beat_in_bar=0.0,
                beats_per_bar=4.0,
            )
        )
        velocities.append(vel)

    pedals: List[PedalSegment] = []
    for item in raw_pedals:
        s_sec = max(0.0, float(item.get("start_sec", 0.0)))
        e_sec = max(s_sec + 0.02, float(item.get("end_sec", s_sec + 0.5)))
        pedals.append(
            PedalSegment(
                start_tick=0,
                end_tick=1,
                start_sec=s_sec,
                end_sec=e_sec,
                start_beat=0.0,
                end_beat=1.0,
                value=int(item.get("value", 127)),
                channel=0,
            )
        )

    wav_bytes = render_midi_with_sf2(notes, velocities, pedals, sf2_path)
    with _WAV_CACHE_LOCK:
        _WAV_CACHE[cache_key] = wav_bytes
        if len(_WAV_CACHE) > _WAV_CACHE_LIMIT:
            _WAV_CACHE.popitem(last=False)
    return wav_bytes


class HumanizerRequestHandler(BaseHTTPRequestHandler):
    """HTTP handler serving static frontend assets and JSON API routes."""

    server_version = "PopPianoHumanizer/1.0"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
        # Keep terminal clean while still logging errors/requests concisely
        pass

    def _send_json(self, status: int, data: Dict[str, Any]) -> None:
        raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _send_file(self, file_path: Path) -> None:
        if not file_path.exists() or not file_path.is_file():
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "资源不存在"})
            return
        mime, _ = mimetypes.guess_type(str(file_path))
        if not mime:
            mime = "application/octet-stream"
        if mime.startswith("text/") or mime == "application/javascript":
            mime = f"{mime}; charset=utf-8"
        content = file_path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def _read_json_body(self) -> Dict[str, Any]:
        length_str = self.headers.get("Content-Length", "0")
        length = int(length_str) if length_str.isdigit() else 0
        if length <= 0 or length > MAX_BODY_BYTES:
            raise ValueError("请求体为空或超过 12MB 限制")
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def do_GET(self) -> None:  # noqa: N802
        parsed_url = urlparse(self.path)
        path = parsed_url.path

        if path == "/" or path == "/index.html":
            self._send_file(STATIC_DIR / "index.html")
            return
        if path in ("/styles.css", "/app.js"):
            self._send_file(STATIC_DIR / path.lstrip("/"))
            return
        if path.startswith("/static/"):
            rel = path[len("/static/") :]
            safe = (STATIC_DIR / rel).resolve()
            if STATIC_DIR.resolve() in safe.parents:
                self._send_file(safe)
                return
            self._send_json(HTTPStatus.FORBIDDEN, {"error": "非法路径"})
            return
        if path == "/api/health":
            self._send_json(HTTPStatus.OK, {"status": "ok", "app": APP_ID, "version": APP_VERSION})
            return
        if path == "/api/presets":
            self._send_json(HTTPStatus.OK, {"presets": list_presets()})
            return
        if path == "/api/sf2/status":
            if not Path(DEFAULT_SF2_PATH).is_file():
                self._send_json(HTTPStatus.OK, {"available": False, "default_path": ""})
                return
            try:
                sf = get_soundfont(DEFAULT_SF2_PATH)
                self._send_json(
                    HTTPStatus.OK,
                    {"available": True, "default_path": DEFAULT_SF2_PATH, "info": sf.info()},
                )
            except Exception as exc:
                self._send_json(
                    HTTPStatus.OK,
                    {"available": False, "default_path": DEFAULT_SF2_PATH, "error": str(exc)},
                )
            return
        if path == "/api/sample":
            sample_bytes = create_sample_pop_piano_midi(flat_velocity=90, include_pedal=False)
            b64 = base64.b64encode(sample_bytes).decode("ascii")
            result = process_humanize_payload(
                {
                    "filename": "pop_ballad_demo_flat90.mid",
                    "midi_base64": b64,
                    "options": {"preset_id": "pop_ballad", "pedal_mode": "smart"},
                    "use_ai": False,
                }
            )
            result["original_midi_base64"] = b64
            self._send_json(HTTPStatus.OK, result)
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "接口不存在"})

    def do_POST(self) -> None:  # noqa: N802
        parsed_url = urlparse(self.path)
        if parsed_url.path == "/api/sf2/inspect":
            try:
                payload = self._read_json_body()
                sf2_path = str(payload.get("path") or DEFAULT_SF2_PATH).strip()
                sf = get_soundfont(sf2_path)
                self._send_json(HTTPStatus.OK, {"available": True, "info": sf.info()})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"available": False, "error": str(exc)})
            return

        if parsed_url.path == "/api/render":
            try:
                payload = self._read_json_body()
                wav_bytes = render_wav_from_payload(payload)
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "audio/wav")
                self.send_header("Content-Length", str(len(wav_bytes)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(wav_bytes)
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except Exception as exc:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": f"渲染音频失败：{exc}"})
            return

        if parsed_url.path == "/api/commit_edits":
            try:
                payload = self._read_json_body()
                midi_b64 = payload.get("midi_base64")
                if not isinstance(midi_b64, str) or not midi_b64.strip():
                    raise ValueError("缺少原 MIDI 数据")
                raw_bytes = base64.b64decode(midi_b64)
                notes = payload.get("notes") or []
                pedals = payload.get("pedals") or []
                replace_pedals = bool(payload.get("replace_pedals", True))
                out_bytes = apply_full_edits_to_midi_bytes(
                    raw_bytes,
                    edited_notes=notes,
                    pedal_segments=pedals,
                    replace_pedals=replace_pedals,
                )
                self._send_json(
                    HTTPStatus.OK,
                    {"humanized_midi_base64": base64.b64encode(out_bytes).decode("ascii")},
                )
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except Exception as exc:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": f"写回编辑失败：{exc}"})
            return

        if parsed_url.path != "/api/humanize":
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "接口不存在"})
            return

        try:
            payload = self._read_json_body()
            result = process_humanize_payload(payload)
            self._send_json(HTTPStatus.OK, result)
        except ValueError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        except Exception as exc:
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": f"处理 MIDI 时出错：{exc}"})


class HumanizerServer(ThreadingHTTPServer):
    # Windows 上 SO_REUSEADDR 会让两个程序同时占用同一端口，所以只在其他系统开启
    allow_reuse_address = os.name != "nt"
    daemon_threads = True


def create_server(host: str = "127.0.0.1", port: int = 8765) -> ThreadingHTTPServer:
    """Create configured ThreadingHTTPServer instance."""
    return HumanizerServer((host, port), HumanizerRequestHandler)


def is_same_app_running(host: str, port: int) -> bool:
    """Return True when this version of the app already answers on the port."""
    try:
        with socket.create_connection((host, port), timeout=0.5):
            pass
        # 本机地址不走系统代理
        opener = build_opener(ProxyHandler({}))
        with opener.open(f"http://{host}:{port}/api/health", timeout=2) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data.get("app") == APP_ID and data.get("version") == APP_VERSION
    except (OSError, ValueError, AttributeError):
        return False


def create_server_on_free_port(host: str, port: int, attempts: int = 20) -> ThreadingHTTPServer:
    """Bind the requested port, or the next free one when another program uses it."""
    for candidate in range(port, port + attempts):
        try:
            return create_server(host, candidate)
        except OSError:
            continue
    raise SystemExit(f"端口 {port} 到 {port + attempts - 1} 都被占用，请关闭其他程序后重试。")


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="流行钢琴 MIDI 力度拟人化工作台")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址 (默认 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765, help="监听端口 (默认 8765)")
    parser.add_argument("--no-browser", action="store_true", help="启动后不自动打开浏览器")
    args = parser.parse_args()

    if is_same_app_running(args.host, args.port):
        url = f"http://{args.host}:{args.port}"
        print(f"软件已经在运行，直接打开网页: {url}")
        if not args.no_browser:
            webbrowser.open(url)
        return

    server = create_server_on_free_port(args.host, args.port)
    url = f"http://{args.host}:{server.server_address[1]}"
    print("=" * 56)
    print("  流行钢琴 MIDI 力度拟人化工作台已启动")
    print(f"  访问地址: {url}")
    print("  使用期间请不要关闭这个窗口，关闭窗口就会退出软件")
    print("=" * 56)

    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n正在关闭服务...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
