#!/usr/bin/env python3
"""Generate a strict-compliance health interpretation document."""

from __future__ import annotations

import argparse
import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests

TZ_SHANGHAI = timezone(timedelta(hours=8))

BANNED_TERMS = [
    "治愈",
    "根治",
    "包治",
    "药到病除",
    "百分百",
    "立刻见效",
    "无副作用",
    "替代医生",
    "不用就医",
]

REPLACEMENTS = {
    "治愈": "缓解",
    "根治": "长期管理",
    "包治": "可能有帮助",
    "药到病除": "改善体验",
    "百分百": "在部分人群中",
    "立刻见效": "可能逐步改善",
    "无副作用": "总体较安全但仍有风险",
    "替代医生": "配合专业建议",
    "不用就医": "必要时及时就医",
}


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


def _call_chat_model(topic: str, health_prompt: str, compliance_prompt: str, model: str) -> str:
    api_key = os.getenv("KIMI_API_KEY", "").strip() or os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("KIMI_API_KEY not set")

    base_url = (
        os.getenv("KIMI_BASE_URL", "").strip()
        or os.getenv("OPENAI_BASE_URL", "").strip()
        or "https://api.moonshot.cn/v1"
    ).rstrip("/")
    endpoint = f"{base_url}/chat/completions"

    system_text = (
        "Generate Chinese health interpretation document with strict compliance. "
        "Return only markdown, no code fences."
    )
    user_text = (
        f"Topic: {topic}\n\n"
        f"Prompt reference:\n{health_prompt}\n\n"
        f"Compliance reference:\n{compliance_prompt}\n"
    )

    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_text},
            {"role": "user", "content": user_text},
        ],
        "temperature": 0.45,
        "max_tokens": 2200,
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    resp = requests.post(endpoint, headers=headers, json=payload, timeout=120)
    resp.raise_for_status()
    data = resp.json()
    content = data["choices"][0]["message"]["content"]
    if not isinstance(content, str) or not content.strip():
        raise RuntimeError("Empty model response")
    return content.strip()


def _fallback_markdown(topic: str) -> str:
    today = datetime.now(TZ_SHANGHAI).strftime("%Y-%m-%d")
    return f"""# {topic}：专家解读简报

> 日期：{today}

## 核心结论
- 这个主题对健康管理有潜在价值，但效果受个体差异影响。
- 选择方式、食用频率和搭配场景，比单一“神奇功效”更重要。
- 建议结合睡眠、运动、基础饮食结构综合判断，不建议孤立看待。

## 机制解释（通俗版）
该主题通常通过能量密度、脂肪酸结构、膳食纤维或微量营养素路径影响体验。实际体感通常是渐进式变化，而不是立刻见效。不同年龄、慢病状态、药物使用情况会明显改变结果。

## 实操建议
1. 从小剂量、稳定频率开始，连续观察 2-4 周。
2. 优先放在固定场景（如早餐或晚餐）以便比较变化。
3. 与高糖高油饮食同时存在时，单一干预很难体现真实效果。

## 对比与替代
- 可比较同类食材在口感、可持续性、成本和依从性上的差异。
- 无法长期坚持的方案，即使理论指标更好，也不一定更优。

## 风险与禁忌
- 对特定人群（孕哺期、基础病、服药人群）需更谨慎。
- 出现不适应立即停止并咨询专业人士。

## 证据可信度
- 当前结论：中等可信度。
- 原因：多数为营养学与行为医学的综合推断，存在个体差异与执行偏差。

## 行动清单
- 记录 7 天饮食与体感。
- 维持基础作息后再评估效果。
- 必要时与医生或注册营养师沟通。

## 合规声明
本文仅用于健康信息交流，存在个体差异，不能替代专业医疗建议、诊断或治疗。
"""


def _sanitize(text: str) -> tuple[str, list[str]]:
    hit_terms: list[str] = []
    out = text
    for term in BANNED_TERMS:
        if re.search(re.escape(term), out):
            hit_terms.append(term)
            out = out.replace(term, REPLACEMENTS.get(term, "更稳妥表达"))
    return out, sorted(set(hit_terms))


def _ensure_disclaimer(text: str) -> tuple[str, bool]:
    has_individual = "个体差异" in text
    has_medical = ("不能替代专业医疗建议" in text) or ("不能替代医疗建议" in text)
    if has_individual and has_medical:
        return text, True

    extra = "\n\n## 合规声明\n本文仅用于健康信息交流，存在个体差异，不能替代专业医疗建议、诊断或治疗。\n"
    return text.rstrip() + extra, False


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate strict-compliance health interpretation document")
    parser.add_argument("--topic", required=True, help="Selected topic title")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--output-md", type=Path, help="Optional explicit markdown output path")
    parser.add_argument("--output-json", type=Path, help="Optional explicit report output path")
    parser.add_argument(
        "--model",
        default=os.getenv("HEALTH_DOC_MODEL", os.getenv("KIMI_TEXT_MODEL", "moonshot-v1-8k")),
    )
    parser.add_argument("--force-fallback", action="store_true", help="Skip LLM and use deterministic template")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    output_md = args.output_md or (args.output_dir / "health_doc.md")
    output_json = args.output_json or (args.output_dir / "health_doc_report.json")

    prompt_health = _load_reference("prompt_health_doc.md")
    prompt_compliance = _load_reference("compliance_rules.md")

    model_used = "fallback-template"
    raw_markdown = ""
    errors: list[str] = []

    if not args.force_fallback:
        try:
            raw_markdown = _call_chat_model(
                topic=args.topic,
                health_prompt=prompt_health,
                compliance_prompt=prompt_compliance,
                model=args.model,
            )
            model_used = args.model
        except Exception as exc:  # noqa: BLE001
            errors.append(f"Model generation failed: {exc}")

    if not raw_markdown:
        raw_markdown = _fallback_markdown(args.topic)

    sanitized_text, banned_hits = _sanitize(raw_markdown)
    final_markdown, disclaimer_already_present = _ensure_disclaimer(sanitized_text)

    _write_text(output_md, final_markdown)

    report = {
        "topic": args.topic,
        "generated_at": datetime.now(TZ_SHANGHAI).isoformat(),
        "model_used": model_used,
        "output_markdown": str(output_md),
        "compliance": {
            "strict_level": "strict",
            "banned_term_hits": banned_hits,
            "disclaimer_preexisting": disclaimer_already_present,
            "passed": len(banned_hits) == 0,
        },
        "errors": errors,
    }
    _write_json(output_json, report)

    print(f"[OK] Health doc generated -> {output_md}")
    print(f"[OK] Report generated -> {output_json}")


if __name__ == "__main__":
    main()
