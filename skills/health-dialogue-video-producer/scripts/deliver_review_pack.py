#!/usr/bin/env python3
"""Deliver review package to Feishu first, fallback to Obsidian when video upload is not suitable."""

from __future__ import annotations

import argparse
import json
import mimetypes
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
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _to_float(value: str, default: float) -> float:
    try:
        return float(value)
    except Exception:  # noqa: BLE001
        return default


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Deliver artifact package to review channel")
    parser.add_argument("--job-id", required=True)
    parser.add_argument("--topic", required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)

    # Legacy generic review webhook.
    parser.add_argument("--webhook-url", default=os.getenv("REVIEW_WEBHOOK_URL", ""))
    parser.add_argument("--channel", default="health-video-review")

    # Feishu app bot settings.
    parser.add_argument("--feishu-app-id", default=os.getenv("FEISHU_APP_ID", ""))
    parser.add_argument("--feishu-app-secret", default=os.getenv("FEISHU_APP_SECRET", ""))
    parser.add_argument("--feishu-receive-id", default=os.getenv("FEISHU_RECEIVE_ID", ""))
    parser.add_argument("--feishu-receive-id-type", default=os.getenv("FEISHU_RECEIVE_ID_TYPE", "chat_id"))
    parser.add_argument(
        "--feishu-min-upload-mb",
        type=float,
        default=_to_float(os.getenv("FEISHU_MIN_UPLOAD_MB", "0"), 0.0),
    )
    parser.add_argument(
        "--feishu-max-upload-mb",
        type=float,
        default=_to_float(os.getenv("FEISHU_MAX_UPLOAD_MB", "28"), 28.0),
    )

    # Obsidian fallback.
    parser.add_argument("--obsidian-webhook-url", default=os.getenv("OBSIDIAN_WEBHOOK_URL", ""))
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


def _resolve_video_path(manifest_path: Path, manifest: dict[str, Any]) -> Path | None:
    raw = str(manifest.get("final_video", "")).strip()
    if not raw:
        return None

    p = Path(raw)
    if not p.is_absolute():
        p = (manifest_path.parent / p).resolve()
    return p


def _size_mb(path: Path) -> float:
    return round(path.stat().st_size / (1024 * 1024), 3)


def _feishu_get_tenant_token(app_id: str, app_secret: str) -> str:
    endpoint = "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal"
    payload = {"app_id": app_id, "app_secret": app_secret}
    resp = requests.post(endpoint, json=payload, timeout=30)
    resp.raise_for_status()
    body = resp.json()
    if body.get("code") != 0:
        raise RuntimeError(f"Feishu auth failed: {body}")
    token = body.get("tenant_access_token", "")
    if not token:
        raise RuntimeError("Feishu auth returned empty token")
    return token


def _feishu_send_message(token: str, receive_id: str, receive_id_type: str, msg_type: str, content: dict[str, Any]) -> dict[str, Any]:
    endpoint = f"https://open.feishu.cn/open-apis/im/v1/messages?receive_id_type={receive_id_type}"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json; charset=utf-8",
    }
    payload = {
        "receive_id": receive_id,
        "msg_type": msg_type,
        "content": json.dumps(content, ensure_ascii=False),
    }
    resp = requests.post(endpoint, headers=headers, json=payload, timeout=30)
    resp.raise_for_status()
    body = resp.json()
    if body.get("code") != 0:
        raise RuntimeError(f"Feishu send message failed: {body}")
    return body


def _feishu_upload_file(token: str, file_path: Path) -> str:
    endpoint = "https://open.feishu.cn/open-apis/im/v1/files"
    mime = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
    headers = {
        "Authorization": f"Bearer {token}",
    }
    with file_path.open("rb") as f:
        files = {
            "file_type": (None, "stream"),
            "file_name": (None, file_path.name),
            "file": (file_path.name, f, mime),
        }
        resp = requests.post(endpoint, headers=headers, files=files, timeout=120)

    resp.raise_for_status()
    body = resp.json()
    if body.get("code") != 0:
        raise RuntimeError(f"Feishu upload failed: {body}")

    file_key = body.get("data", {}).get("file_key", "")
    if not file_key:
        raise RuntimeError("Feishu upload succeeded but file_key is empty")
    return file_key


def _send_generic_webhook(url: str, payload: dict[str, Any]) -> dict[str, Any]:
    resp = requests.post(url, json=payload, timeout=60)
    resp.raise_for_status()
    try:
        return resp.json()
    except Exception:  # noqa: BLE001
        return {"raw": resp.text}


def _send_obsidian_fallback(
    webhook_url: str,
    topic: str,
    job_id: str,
    manifest: dict[str, Any],
    reason: str,
    review_message_url: str,
) -> dict[str, Any]:
    payload = {
        "date": datetime.now(TZ_SHANGHAI).strftime("%Y-%m-%d"),
        "topic": topic,
        "manifest_url": str(manifest.get("final_video", "")),
        "review_message_url": review_message_url,
        "extra": {
            "job_id": job_id,
            "fallback_reason": reason,
            "cover_image": manifest.get("cover_image", ""),
            "dialogue_image": manifest.get("dialogue_image", ""),
            "health_doc_md": manifest.get("health_doc_md", ""),
            "qa_report_json": manifest.get("qa_report_json", ""),
        },
    }

    if not webhook_url:
        return {
            "status": "not_configured",
            "reason": reason,
            "payload": payload,
        }

    try:
        response_json = _send_generic_webhook(webhook_url, payload)
        return {
            "status": "sent",
            "reason": reason,
            "response": response_json,
            "payload": payload,
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "status": "send_failed",
            "reason": reason,
            "error": str(exc),
            "payload": payload,
        }


def main() -> None:
    args = parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    manifest = _load_json(args.manifest)
    payload = _build_payload(args.job_id, args.topic, args.channel, manifest)

    payload_path = args.output_dir / "review_payload.json"
    output_path = args.output_dir / "review_delivery.json"
    _write_json(payload_path, payload)

    delivery: dict[str, Any] = {
        "job_id": args.job_id,
        "topic": args.topic,
        "delivered_at": datetime.now(TZ_SHANGHAI).isoformat(),
        "status": "local_only",
        "review_message_id": "",
        "review_message_url": "",
        "payload_path": str(payload_path),
        "webhook_url_configured": bool(args.webhook_url),
        "feishu": {
            "configured": bool(args.feishu_app_id and args.feishu_app_secret and args.feishu_receive_id),
            "receive_id_type": args.feishu_receive_id_type,
            "min_upload_mb": args.feishu_min_upload_mb,
            "max_upload_mb": args.feishu_max_upload_mb,
        },
    }

    # Prefer Feishu app bot delivery when configured.
    if delivery["feishu"]["configured"]:
        fallback_reason = ""
        feishu_result: dict[str, Any] = {}
        try:
            token = _feishu_get_tenant_token(args.feishu_app_id, args.feishu_app_secret)

            summary_text = (
                f"[{args.topic}] 审核包已生成。\n"
                f"视频: {manifest.get('final_video', '')}\n"
                f"封面: {manifest.get('cover_image', '')}\n"
                f"对话图: {manifest.get('dialogue_image', '')}\n"
                f"QA: {manifest.get('qa_report_json', '')}"
            )
            summary_resp = _feishu_send_message(
                token,
                args.feishu_receive_id,
                args.feishu_receive_id_type,
                "text",
                {"text": summary_text},
            )
            delivery["review_message_id"] = str(summary_resp.get("data", {}).get("message_id", ""))
            delivery["status"] = "sent"

            video_path = _resolve_video_path(args.manifest, manifest)
            if not video_path or not video_path.exists():
                fallback_reason = "video_missing"
            else:
                video_size_mb = _size_mb(video_path)
                feishu_result["video_size_mb"] = video_size_mb
                feishu_result["video_path"] = str(video_path)

                if video_size_mb < args.feishu_min_upload_mb:
                    fallback_reason = f"video_too_small:{video_size_mb}MB"
                elif video_size_mb > args.feishu_max_upload_mb:
                    fallback_reason = f"video_too_large:{video_size_mb}MB"
                else:
                    file_key = _feishu_upload_file(token, video_path)
                    file_resp = _feishu_send_message(
                        token,
                        args.feishu_receive_id,
                        args.feishu_receive_id_type,
                        "file",
                        {"file_key": file_key},
                    )
                    feishu_result["video_delivery"] = "uploaded"
                    feishu_result["file_key"] = file_key
                    feishu_result["video_message_id"] = str(file_resp.get("data", {}).get("message_id", ""))

        except Exception as exc:  # noqa: BLE001
            fallback_reason = f"feishu_delivery_failed:{exc}"
            delivery["status"] = "send_failed"
            feishu_result["error"] = str(exc)

        delivery["feishu"].update(feishu_result)

        if fallback_reason:
            fallback = _send_obsidian_fallback(
                args.obsidian_webhook_url,
                args.topic,
                args.job_id,
                manifest,
                fallback_reason,
                delivery.get("review_message_url", ""),
            )
            delivery["obsidian_fallback"] = fallback
            if fallback.get("status") == "sent":
                delivery["status"] = "sent_with_obsidian_fallback"

    # Legacy generic webhook mode (when Feishu app bot is not configured).
    elif args.webhook_url:
        try:
            response_json = _send_generic_webhook(args.webhook_url, payload)
            delivery["status"] = "sent"
            delivery["response"] = response_json
            delivery["review_message_id"] = str(response_json.get("message_id") or response_json.get("id") or "")
            delivery["review_message_url"] = str(response_json.get("message_url") or response_json.get("url") or "")
        except Exception as exc:  # noqa: BLE001
            delivery["status"] = "send_failed"
            delivery["error"] = str(exc)

    _write_json(output_path, delivery)

    print(f"[OK] Review payload -> {payload_path}")
    print(f"[OK] Delivery report -> {output_path}")


if __name__ == "__main__":
    main()
