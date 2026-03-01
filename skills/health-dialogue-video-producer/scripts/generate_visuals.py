#!/usr/bin/env python3
"""Generate cover and dialogue scene images for XHS health dialogue video."""

from __future__ import annotations

import argparse
import base64
import json
import os
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests

TZ_SHANGHAI = timezone(timedelta(hours=8))

TINY_PNG_BASE64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8Xw8AAoMBgLzMteQAAAAASUVORK5CYII="
)


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _skill_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _font_path() -> str | None:
    candidates = [
        "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/simhei.ttf",
        "C:/Windows/Fonts/simsun.ttc",
        "C:/Windows/Fonts/arial.ttf",
    ]
    for fp in candidates:
        if Path(fp).exists():
            return fp.replace("\\", "/")
    return None


def _safe_drawtext(text: str) -> str:
    return text.replace("\\", "/").replace(":", "\\:").replace("'", "")


def _generate_placeholder(path: Path, title: str, mode: str) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    font = _font_path()
    header = "高点击封面" if mode == "cover" else "专家对话场景"
    content = _safe_drawtext(f"{header} | {title[:28]}")

    vf = "scale=1080:1920"
    if font:
        vf = (
            "scale=1080:1920,"
            f"drawtext=fontfile='{font}':text='{content}':fontsize=54:fontcolor=white:"
            "x=(w-text_w)/2:y=(h-text_h)/2:borderw=3:bordercolor=black"
        )

    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "lavfi",
        "-i",
        "color=c=#111827:s=1080x1920",
        "-vf",
        vf,
        "-frames:v",
        "1",
        str(path),
    ]
    try:
        subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
        return "ffmpeg-placeholder"
    except Exception:
        # Last resort: 1x1 png to keep pipeline unblocked.
        path.write_bytes(base64.b64decode(TINY_PNG_BASE64))
        return "tiny-placeholder"


def _generate_image_api(prompt: str, out_path: Path, model: str, size: str) -> bool:
    api_key = (
        os.getenv("IMAGE_API_KEY", "").strip()
        or os.getenv("KIMI_API_KEY", "").strip()
        or os.getenv("OPENAI_API_KEY", "").strip()
    )
    if not api_key:
        return False

    base_url = (
        os.getenv("IMAGE_BASE_URL", "").strip()
        or os.getenv("KIMI_BASE_URL", "").strip()
        or os.getenv("OPENAI_BASE_URL", "").strip()
        or "https://api.moonshot.cn/v1"
    ).rstrip("/")
    endpoint = f"{base_url}/images/generations"

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "prompt": prompt,
        "size": size,
        "response_format": "b64_json",
    }

    try:
        resp = requests.post(endpoint, headers=headers, json=payload, timeout=120)
        resp.raise_for_status()
        body = resp.json()
        item = body.get("data", [{}])[0]

        out_path.parent.mkdir(parents=True, exist_ok=True)
        b64 = item.get("b64_json")
        if isinstance(b64, str) and b64.strip():
            out_path.write_bytes(base64.b64decode(b64))
            return True

        url = item.get("url")
        if isinstance(url, str) and url.strip():
            content = requests.get(url, timeout=60).content
            out_path.write_bytes(content)
            return True
    except Exception:
        return False

    return False


def _build_cover_prompt(topic: str) -> str:
    return (
        "小红书竖屏封面，1080x1920，强点击视觉，简洁高对比，"
        "专业养生主题，标题留白区域明显，真实食材摄影风格，"
        f"主题：{topic}"
    )


def _build_dialogue_prompt(topic: str) -> str:
    return (
        "两位专家坐在对话桌前，一男一女，专业但亲和，"
        "桌面摆放与主题相关食物，道具自然，真实摄影风格，"
        "9:16 竖屏构图，适合短视频主画面，"
        f"主题：{topic}"
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate cover and dialogue scene images")
    parser.add_argument("--topic", required=True)
    parser.add_argument("--health-doc", type=Path)
    parser.add_argument("--dialogue-json", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--cover-output", type=Path)
    parser.add_argument("--dialogue-output", type=Path)
    parser.add_argument("--manifest-output", type=Path)
    parser.add_argument("--model", default=os.getenv("IMAGE_MODEL", os.getenv("KIMI_IMAGE_MODEL", "gpt-image-1")))
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    cover_path = args.cover_output or (args.output_dir / "cover.jpg")
    dialogue_path = args.dialogue_output or (args.output_dir / "dialogue_scene.jpg")
    manifest_path = args.manifest_output or (args.output_dir / "visual_manifest.json")

    cover_prompt = _build_cover_prompt(args.topic)
    dialogue_prompt = _build_dialogue_prompt(args.topic)

    cover_provider = "image-api"
    if not _generate_image_api(cover_prompt, cover_path, model=args.model, size="1024x1792"):
        cover_provider = _generate_placeholder(cover_path, args.topic, mode="cover")

    dialogue_provider = "image-api"
    if not _generate_image_api(dialogue_prompt, dialogue_path, model=args.model, size="1024x1792"):
        dialogue_provider = _generate_placeholder(dialogue_path, args.topic, mode="dialogue")

    manifest = {
        "topic": args.topic,
        "generated_at": datetime.now(TZ_SHANGHAI).isoformat(),
        "cover_image": str(cover_path),
        "dialogue_image": str(dialogue_path),
        "cover_prompt": cover_prompt,
        "dialogue_prompt": dialogue_prompt,
        "cover_provider": cover_provider,
        "dialogue_provider": dialogue_provider,
    }
    _write_json(manifest_path, manifest)

    print(f"[OK] Cover image -> {cover_path}")
    print(f"[OK] Dialogue image -> {dialogue_path}")
    print(f"[OK] Visual manifest -> {manifest_path}")


if __name__ == "__main__":
    main()
