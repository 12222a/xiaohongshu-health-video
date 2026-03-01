#!/usr/bin/env python3
"""Generate two-expert dialogue and dual-voice TTS with fallback strategy."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import wave
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests

TZ_SHANGHAI = timezone(timedelta(hours=8))

MALE_SPEAKER = "male_nutritionist"
FEMALE_SPEAKER = "female_food_scientist"


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _skill_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _load_reference(name: str) -> str:
    return _read_text(_skill_root() / "references" / name)


def _strip_fence(content: str) -> str:
    cleaned = content.strip()
    cleaned = re.sub(r"^```json\s*", "", cleaned)
    cleaned = re.sub(r"^```\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


def _call_dialogue_model(topic: str, health_doc: str, prompt_text: str, model: str) -> dict[str, Any]:
    api_key = os.getenv("KIMI_API_KEY", "").strip() or os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("KIMI_API_KEY not set")

    base_url = (
        os.getenv("KIMI_BASE_URL", "").strip()
        or os.getenv("OPENAI_BASE_URL", "").strip()
        or "https://api.moonshot.cn/v1"
    ).rstrip("/")
    endpoint = f"{base_url}/chat/completions"

    payload = {
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": "Return only JSON. Keep medical safety language conservative.",
            },
            {
                "role": "user",
                "content": (
                    f"Topic: {topic}\n\n"
                    f"Prompt reference:\n{prompt_text}\n\n"
                    f"Health document:\n{health_doc[:6000]}"
                ),
            },
        ],
        "temperature": 0.55,
        "max_tokens": 2400,
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    resp = requests.post(endpoint, headers=headers, json=payload, timeout=120)
    resp.raise_for_status()
    body = resp.json()
    content = body["choices"][0]["message"]["content"]
    if not isinstance(content, str) or not content.strip():
        raise RuntimeError("Empty dialogue model response")
    return json.loads(_strip_fence(content))


def _fallback_dialogue(topic: str, turns_count: int = 10) -> dict[str, Any]:
    base_turns = [
        (MALE_SPEAKER, f"先把结论说在前面，{topic}更适合放进长期饮食管理，而不是追求立刻变化。"),
        (FEMALE_SPEAKER, "从证据角度看，关键不是单一食材，而是整体饮食模式和总能量控制。"),
        (MALE_SPEAKER, "很多人问到底怎么吃更好，我建议先定频率和份量，再观察两到四周。"),
        (FEMALE_SPEAKER, "对比时要看脂肪酸结构、纤维和加工方式，不能只看一个营销标签。"),
        (MALE_SPEAKER, "如果是上班族，最实用的做法是把它放在固定餐次，降低执行成本。"),
        (FEMALE_SPEAKER, "还要提醒慢病和服药人群，任何饮食干预都应先和医生确认边界。"),
        (MALE_SPEAKER, "不少人会忽略睡眠和运动，其实这两个变量会直接影响体感结果。"),
        (FEMALE_SPEAKER, "是的，短期波动很常见，不建议因为一两天体验就下绝对结论。"),
        (MALE_SPEAKER, "如果出现胃肠不适或其他异常，第一时间停用并记录触发场景。"),
        (FEMALE_SPEAKER, "最后提醒，内容仅供健康信息交流，存在个体差异，不能替代专业医疗建议。"),
        (MALE_SPEAKER, "如果你想继续看这个主题的实测版本，我们下一期可以做一周执行对比。"),
        (FEMALE_SPEAKER, "欢迎把你的饮食场景留言，我们会用更贴近日常的方法做解读。"),
    ]

    turns = []
    for i in range(max(10, min(turns_count, 12))):
        speaker, text = base_turns[i]
        turns.append({"speaker": speaker, "text": text})

    return {
        "topic": topic,
        "personas": {
            MALE_SPEAKER: "营养师（男）",
            FEMALE_SPEAKER: "食品科学研究员（女）",
        },
        "turns": turns,
        "closing_disclaimer": "内容仅用于健康信息交流，存在个体差异，不能替代专业医疗建议。",
    }


def _force_turn_rules(dialogue: dict[str, Any], min_turns: int, max_turns: int) -> dict[str, Any]:
    turns = dialogue.get("turns")
    if not isinstance(turns, list):
        turns = []

    cleaned: list[dict[str, str]] = []
    for turn in turns:
        if not isinstance(turn, dict):
            continue
        text = str(turn.get("text", "")).strip()
        if not text:
            continue
        speaker = str(turn.get("speaker", "")).strip()
        if speaker not in {MALE_SPEAKER, FEMALE_SPEAKER}:
            speaker = MALE_SPEAKER if len(cleaned) % 2 == 0 else FEMALE_SPEAKER
        cleaned.append({"speaker": speaker, "text": text})

    if len(cleaned) < min_turns:
        fallback = _fallback_dialogue(str(dialogue.get("topic", "健康话题")), turns_count=min_turns)
        cleaned = fallback["turns"]

    cleaned = cleaned[:max_turns]

    # enforce strict alternation
    for idx, turn in enumerate(cleaned):
        expected = MALE_SPEAKER if idx % 2 == 0 else FEMALE_SPEAKER
        turn["speaker"] = expected

    if len(cleaned) < min_turns:
        while len(cleaned) < min_turns:
            expected = MALE_SPEAKER if len(cleaned) % 2 == 0 else FEMALE_SPEAKER
            cleaned.append({
                "speaker": expected,
                "text": "补充说明：请结合个人体质、作息和实际饮食场景进行调整。",
            })

    dialogue["turns"] = cleaned
    dialogue.setdefault("personas", {
        MALE_SPEAKER: "营养师（男）",
        FEMALE_SPEAKER: "食品科学研究员（女）",
    })
    dialogue.setdefault(
        "closing_disclaimer",
        "内容仅用于健康信息交流，存在个体差异，不能替代专业医疗建议。",
    )
    return dialogue


def _elevenlabs_tts(text: str, out_path: Path, voice_id: str, api_key: str) -> bool:
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
    payload = {
        "text": text,
        "model_id": "eleven_multilingual_v2",
        "voice_settings": {"stability": 0.5, "similarity_boost": 0.75},
    }
    headers = {
        "xi-api-key": api_key,
        "Content-Type": "application/json",
        "Accept": "audio/mpeg",
    }
    resp = requests.post(url, json=payload, headers=headers, timeout=120)
    if resp.status_code != 200:
        return False
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(resp.content)
    return True


def _edge_tts(text: str, out_path: Path, voice: str) -> bool:
    cmd = [
        "edge-tts",
        "--text",
        text,
        "--voice",
        voice,
        "--write-media",
        str(out_path),
    ]
    try:
        subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
        return out_path.exists() and out_path.stat().st_size > 0
    except Exception:  # noqa: BLE001
        return False


def _silent_wav(out_path: Path, duration_sec: float = 5.8, sample_rate: int = 24000) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    total_samples = int(duration_sec * sample_rate)
    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b"\x00\x00" * total_samples)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate dialogue script and dual-voice audio")
    parser.add_argument("--topic", required=True)
    parser.add_argument("--health-doc", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--output-dialogue-json", type=Path)
    parser.add_argument("--output-report-json", type=Path)
    parser.add_argument(
        "--model",
        default=os.getenv("DIALOGUE_MODEL", os.getenv("KIMI_TEXT_MODEL", "moonshot-v1-8k")),
    )
    parser.add_argument("--min-turns", type=int, default=10)
    parser.add_argument("--max-turns", type=int, default=12)
    parser.add_argument("--force-fallback", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    output_dialogue = args.output_dialogue_json or (args.output_dir / "dialogue.json")
    output_report = args.output_report_json or (args.output_dir / "tts_report.json")
    audio_dir = args.output_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)

    health_doc = _read_text(args.health_doc)
    prompt_text = _load_reference("prompt_dialogue.md")

    errors: list[str] = []
    model_used = "fallback-template"

    dialogue: dict[str, Any] | None = None
    if not args.force_fallback:
        try:
            dialogue = _call_dialogue_model(args.topic, health_doc, prompt_text, args.model)
            model_used = args.model
        except Exception as exc:  # noqa: BLE001
            errors.append(f"Dialogue model generation failed: {exc}")

    if dialogue is None:
        dialogue = _fallback_dialogue(args.topic, turns_count=args.min_turns)

    dialogue["topic"] = args.topic
    dialogue = _force_turn_rules(dialogue, args.min_turns, args.max_turns)

    eleven_key = os.getenv("ELEVENLABS_API_KEY", "").strip()
    male_voice_id = os.getenv("ELEVENLABS_VOICE_ID_MALE", "21m00Tcm4TlvDq8ikWAM")
    female_voice_id = os.getenv("ELEVENLABS_VOICE_ID_FEMALE", "EXAVITQu4vr4xnSDxMaL")

    edge_voice_map = {
        MALE_SPEAKER: "zh-CN-YunxiNeural",
        FEMALE_SPEAKER: "zh-CN-XiaoyiNeural",
    }

    synthesis_items: list[dict[str, Any]] = []
    for idx, turn in enumerate(dialogue["turns"], start=1):
        speaker = turn["speaker"]
        text = str(turn["text"]).strip()
        base_name = f"turn_{idx:02d}"

        voice_id = male_voice_id if speaker == MALE_SPEAKER else female_voice_id
        out_mp3 = audio_dir / f"{base_name}.mp3"

        provider = "none"
        success = False

        if eleven_key:
            success = _elevenlabs_tts(text, out_mp3, voice_id=voice_id, api_key=eleven_key)
            if success:
                provider = "elevenlabs"

        if not success:
            success = _edge_tts(text, out_mp3, edge_voice_map[speaker])
            if success:
                provider = "edge-tts"

        audio_file = out_mp3
        if not success:
            audio_file = audio_dir / f"{base_name}.wav"
            _silent_wav(audio_file, duration_sec=5.8)
            provider = "silence-fallback"

        turn["audio_file"] = str(audio_file.relative_to(args.output_dir)).replace("\\", "/")
        synthesis_items.append(
            {
                "turn_index": idx,
                "speaker": speaker,
                "provider": provider,
                "audio_file": turn["audio_file"],
            }
        )

    _write_json(output_dialogue, dialogue)

    report = {
        "topic": args.topic,
        "generated_at": datetime.now(TZ_SHANGHAI).isoformat(),
        "model_used": model_used,
        "turn_count": len(dialogue["turns"]),
        "synthesis": synthesis_items,
        "errors": errors,
    }
    _write_json(output_report, report)

    print(f"[OK] Dialogue JSON -> {output_dialogue}")
    print(f"[OK] TTS report -> {output_report}")


if __name__ == "__main__":
    main()
