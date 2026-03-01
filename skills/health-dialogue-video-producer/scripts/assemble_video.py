#!/usr/bin/env python3
"""Assemble final 9:16 health dialogue video with subtitles and QA report."""

from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import subprocess
import tempfile
import wave
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

TZ_SHANGHAI = timezone(timedelta(hours=8))


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")


def _ensure_ffmpeg() -> None:
    try:
        _run(["ffmpeg", "-version"])
        _run(["ffprobe", "-version"])
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError("ffmpeg/ffprobe not available in PATH") from exc


def _audio_duration(path: Path) -> float:
    try:
        res = _run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(path),
            ]
        )
        return max(float(res.stdout.strip()), 0.0)
    except Exception:
        return 0.0


def _video_probe(path: Path) -> tuple[int, int, float]:
    width = 0
    height = 0
    duration = _audio_duration(path)
    try:
        res = _run(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=width,height",
                "-of",
                "csv=s=x:p=0",
                str(path),
            ]
        )
        line = res.stdout.strip()
        if "x" in line:
            parts = line.split("x")
            width = int(parts[0])
            height = int(parts[1])
    except Exception:
        pass
    return width, height, duration


def _create_silent_wav(path: Path, duration_sec: float = 5.8, sample_rate: int = 24000) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    total_samples = int(duration_sec * sample_rate)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b"\x00\x00" * total_samples)


def _normalize_audio(path: Path, out_path: Path) -> Path:
    _run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(path),
            "-ac",
            "1",
            "-ar",
            "24000",
            "-c:a",
            "pcm_s16le",
            str(out_path),
        ]
    )
    return out_path


def _format_srt_time(seconds: float) -> str:
    milliseconds = int(round(seconds * 1000))
    hh = milliseconds // 3_600_000
    milliseconds -= hh * 3_600_000
    mm = milliseconds // 60_000
    milliseconds -= mm * 60_000
    ss = milliseconds // 1000
    milliseconds -= ss * 1000
    return f"{hh:02d}:{mm:02d}:{ss:02d},{milliseconds:03d}"


def _wrap_line(text: str, width: int = 24) -> str:
    clean = text.strip()
    if len(clean) <= width:
        return clean
    chunks = [clean[i : i + width] for i in range(0, len(clean), width)]
    return "\\n".join(chunks[:2])


def _safe_subtitles_path(path: Path) -> str:
    value = str(path.resolve()).replace("\\", "/")
    return value.replace(":", "\\:")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Assemble health dialogue video")
    parser.add_argument("--job-id", required=True)
    parser.add_argument("--topic", required=True)
    parser.add_argument("--dialogue-json", type=Path, required=True)
    parser.add_argument("--cover-image", type=Path, required=True)
    parser.add_argument("--dialogue-image", type=Path, required=True)
    parser.add_argument("--health-doc", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--output-video", type=Path)
    parser.add_argument("--bgm", type=Path)
    parser.add_argument("--cover-duration", type=float, default=3.0)
    parser.add_argument("--min-turn-duration", type=float, default=5.8)
    parser.add_argument("--target-min", type=float, default=60.0)
    parser.add_argument("--target-max", type=float, default=90.0)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    _ensure_ffmpeg()

    args.output_dir.mkdir(parents=True, exist_ok=True)
    output_video = args.output_video or (args.output_dir / "final_video.mp4")
    qa_report_path = args.output_dir / "qa_report.json"
    manifest_path = args.output_dir / "video_artifact_manifest.json"

    dialogue_data = json.loads(args.dialogue_json.read_text(encoding="utf-8"))
    turns = dialogue_data.get("turns")
    if not isinstance(turns, list) or not turns:
        raise RuntimeError("dialogue.json has no turns")

    with tempfile.TemporaryDirectory(prefix="health-video-") as tmp_dir_raw:
        tmp_dir = Path(tmp_dir_raw)
        segments_dir = tmp_dir / "segments"
        audio_norm_dir = tmp_dir / "audio_norm"
        segments_dir.mkdir(parents=True, exist_ok=True)
        audio_norm_dir.mkdir(parents=True, exist_ok=True)

        # Cover segment (fixed 3s)
        cover_seg = segments_dir / "seg_000_cover.mp4"
        cover_filter = (
            "zoompan=z='min(zoom+0.0008,1.08)':"
            "x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s=1080x1920:fps=30"
        )
        _run(
            [
                "ffmpeg",
                "-y",
                "-loop",
                "1",
                "-i",
                str(args.cover_image),
                "-f",
                "lavfi",
                "-i",
                "anullsrc=channel_layout=mono:sample_rate=24000",
                "-vf",
                cover_filter,
                "-t",
                f"{args.cover_duration:.3f}",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-r",
                "30",
                "-c:a",
                "aac",
                "-shortest",
                str(cover_seg),
            ]
        )

        segment_paths: list[Path] = [cover_seg]
        subtitle_rows: list[tuple[float, float, str]] = []
        timeline = args.cover_duration

        for idx, turn in enumerate(turns, start=1):
            text = str(turn.get("text", "")).strip()
            speaker = str(turn.get("speaker", "male_nutritionist")).strip()
            label = "男专家" if speaker == "male_nutritionist" else "女专家"

            audio_ref = str(turn.get("audio_file", "")).strip()
            raw_audio = Path(audio_ref)
            if not raw_audio.is_absolute():
                raw_audio = args.output_dir / raw_audio

            if not raw_audio.exists():
                raw_audio = audio_norm_dir / f"missing_{idx:02d}.wav"
                _create_silent_wav(raw_audio, duration_sec=args.min_turn_duration)

            norm_audio = audio_norm_dir / f"turn_{idx:02d}.wav"
            _normalize_audio(raw_audio, norm_audio)

            raw_dur = max(_audio_duration(norm_audio), 0.1)
            seg_duration = max(args.min_turn_duration, raw_dur + 0.35)
            silence_pad = max(seg_duration - raw_dur, 0.0)

            seg_path = segments_dir / f"seg_{idx:03d}.mp4"
            dialogue_filter = (
                "zoompan=z='min(zoom+0.0006,1.06)':"
                "x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s=1080x1920:fps=30"
            )
            _run(
                [
                    "ffmpeg",
                    "-y",
                    "-loop",
                    "1",
                    "-i",
                    str(args.dialogue_image),
                    "-i",
                    str(norm_audio),
                    "-vf",
                    dialogue_filter,
                    "-af",
                    f"apad=pad_dur={silence_pad:.3f}",
                    "-t",
                    f"{seg_duration:.3f}",
                    "-c:v",
                    "libx264",
                    "-pix_fmt",
                    "yuv420p",
                    "-r",
                    "30",
                    "-c:a",
                    "aac",
                    "-shortest",
                    str(seg_path),
                ]
            )
            segment_paths.append(seg_path)

            subtitle_text = _wrap_line(f"{label}：{text}")
            subtitle_rows.append((timeline, timeline + seg_duration, subtitle_text))
            timeline += seg_duration

        concat_list = tmp_dir / "concat_list.txt"
        with concat_list.open("w", encoding="utf-8") as f:
            for seg in segment_paths:
                safe = str(seg.resolve()).replace("\\", "/")
                f.write(f"file '{safe}'\n")

        merged = tmp_dir / "merged.mp4"
        try:
            _run(
                [
                    "ffmpeg",
                    "-y",
                    "-f",
                    "concat",
                    "-safe",
                    "0",
                    "-i",
                    str(concat_list),
                    "-c",
                    "copy",
                    str(merged),
                ]
            )
        except Exception:
            _run(
                [
                    "ffmpeg",
                    "-y",
                    "-f",
                    "concat",
                    "-safe",
                    "0",
                    "-i",
                    str(concat_list),
                    "-c:v",
                    "libx264",
                    "-c:a",
                    "aac",
                    str(merged),
                ]
            )

        subtitle_file = args.output_dir / "subtitles.srt"
        with subtitle_file.open("w", encoding="utf-8") as f:
            for i, row in enumerate(subtitle_rows, start=1):
                start, end, text = row
                f.write(f"{i}\n")
                f.write(f"{_format_srt_time(start)} --> {_format_srt_time(end)}\n")
                f.write(f"{text}\n\n")

        subtitled = tmp_dir / "subtitled.mp4"
        try:
            _run(
                [
                    "ffmpeg",
                    "-y",
                    "-i",
                    str(merged),
                    "-vf",
                    f"subtitles='{_safe_subtitles_path(subtitle_file)}'",
                    "-c:a",
                    "copy",
                    str(subtitled),
                ]
            )
        except Exception:
            shutil.copyfile(merged, subtitled)

        final_temp = tmp_dir / "final.mp4"
        if args.bgm and args.bgm.exists():
            _run(
                [
                    "ffmpeg",
                    "-y",
                    "-i",
                    str(subtitled),
                    "-stream_loop",
                    "-1",
                    "-i",
                    str(args.bgm),
                    "-filter_complex",
                    "[0:a]volume=1.0[a0];[1:a]volume=0.12[a1];[a0][a1]amix=inputs=2:duration=first[a]",
                    "-map",
                    "0:v",
                    "-map",
                    "[a]",
                    "-c:v",
                    "copy",
                    "-c:a",
                    "aac",
                    "-shortest",
                    str(final_temp),
                ]
            )
        else:
            shutil.copyfile(subtitled, final_temp)

        output_video.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(final_temp, output_video)

    width, height, duration = _video_probe(output_video)
    qa_report = {
        "job_id": args.job_id,
        "topic": args.topic,
        "generated_at": datetime.now(TZ_SHANGHAI).isoformat(),
        "checks": {
            "resolution": {"width": width, "height": height, "expected": "1080x1920", "passed": width == 1080 and height == 1920},
            "duration": {
                "seconds": round(duration, 3),
                "range": [args.target_min, args.target_max],
                "passed": args.target_min <= duration <= args.target_max,
            },
            "subtitle_file_exists": (args.output_dir / "subtitles.srt").exists(),
        },
    }
    _write_json(qa_report_path, qa_report)

    manifest = {
        "job_id": args.job_id,
        "platform": "xhs",
        "ratio": "9:16",
        "topic": args.topic,
        "final_video": str(output_video),
        "cover_image": str(args.cover_image),
        "dialogue_image": str(args.dialogue_image),
        "health_doc_md": str(args.health_doc) if args.health_doc else "",
        "dialogue_script_json": str(args.dialogue_json),
        "qa_report_json": str(qa_report_path),
        "subtitles_file": str(args.output_dir / "subtitles.srt"),
        "generated_at": datetime.now(TZ_SHANGHAI).isoformat(),
    }
    _write_json(manifest_path, manifest)

    print(f"[OK] Final video -> {output_video}")
    print(f"[OK] QA report -> {qa_report_path}")
    print(f"[OK] Artifact manifest -> {manifest_path}")


if __name__ == "__main__":
    main()
