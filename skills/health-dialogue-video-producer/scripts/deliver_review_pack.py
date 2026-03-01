#!/usr/bin/env python3
"""Deliver review package payload to review channel webhook."""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests

TZ_SHANGHAI = timezone(timedelta(hours=8))


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Deliver artifact package to review channel")
    parser.add_argument("--job-id", required=True)
    parser.add_argument("--topic", required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--webhook-url", default=os.getenv("REVIEW_WEBHOOK_URL", ""))
    parser.add_argument("--channel", default="health-video-review")
    return parser.parse_args()


def _build_payload(job_id: str, topic: str, channel: str, manifest: dict[str, Any]) -> dict[str, Any]:
    return {
        "channel": channel,
        "job_id": job_id,
        "topic": topic,
        "timestamp": datetime.now(TZ_SHANGHAI).isoformat(),
        "summary": {
            "platform": manifest.get("platform", "xhs"),
            "ratio": manifest.get("ratio", "9:16"),
            "final_video": manifest.get("final_video", ""),
            "cover_image": manifest.get("cover_image", ""),
            "dialogue_image": manifest.get("dialogue_image", ""),
            "health_doc_md": manifest.get("health_doc_md", ""),
            "dialogue_script_json": manifest.get("dialogue_script_json", ""),
            "qa_report_json": manifest.get("qa_report_json", ""),
        },
        "message": (
            f"[{topic}] 审核包已生成。请审核封面、对话图、字幕节奏、合规声明和事实表述。"
        ),
    }


def main() -> None:
    args = parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    manifest = _load_json(args.manifest)
    payload = _build_payload(args.job_id, args.topic, args.channel, manifest)

    payload_path = args.output_dir / "review_payload.json"
    output_path = args.output_dir / "review_delivery.json"
    _write_json(payload_path, payload)

    delivery = {
        "job_id": args.job_id,
        "topic": args.topic,
        "delivered_at": datetime.now(TZ_SHANGHAI).isoformat(),
        "status": "local_only",
        "review_message_id": "",
        "review_message_url": "",
        "payload_path": str(payload_path),
        "webhook_url_configured": bool(args.webhook_url),
    }

    if args.webhook_url:
        try:
            resp = requests.post(args.webhook_url, json=payload, timeout=60)
            resp.raise_for_status()
            response_text = resp.text.strip()
            response_json: dict[str, Any] = {}
            if response_text:
                try:
                    response_json = resp.json()
                except Exception:  # noqa: BLE001
                    response_json = {"raw": response_text}

            delivery["status"] = "sent"
            delivery["response"] = response_json
            delivery["review_message_id"] = str(
                response_json.get("message_id")
                or response_json.get("id")
                or ""
            )
            delivery["review_message_url"] = str(
                response_json.get("message_url")
                or response_json.get("url")
                or ""
            )
        except Exception as exc:  # noqa: BLE001
            delivery["status"] = "send_failed"
            delivery["error"] = str(exc)

    _write_json(output_path, delivery)

    print(f"[OK] Review payload -> {payload_path}")
    print(f"[OK] Delivery report -> {output_path}")


if __name__ == "__main__":
    main()
