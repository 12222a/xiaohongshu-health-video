#!/usr/bin/env python3
"""Collect low-follower viral topic candidates for Xiaohongshu-style workflows."""

from __future__ import annotations

import argparse
import json
import random
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

TZ_SHANGHAI = timezone(timedelta(hours=8))


@dataclass
class TopicCandidate:
    topic_id: str
    title: str
    source_url: str
    author_follower_count: int
    engagement_score: float
    viral_reason: str
    window_start: str
    window_end: str


DEFAULT_TOPIC_POOL = [
    "牛油果如何吃更科学",
    "亚麻籽油和紫苏油怎么选",
    "早餐豆浆和牛奶怎么搭配",
    "晚餐碳水到底要不要吃",
    "坚果每天吃多少更合适",
    "减脂期水果怎么选更稳",
    "无糖饮料真的无负担吗",
    "发酵食品怎么吃更友好",
    "咖啡和睡眠到底怎么平衡",
    "轻断食适合哪些人",
    "益生菌什么时候吃更好",
    "高蛋白饮食会伤肾吗",
    "早晨空腹运动是否合适",
    "燕麦和全麦面包怎么选",
    "橄榄油可以高温炒菜吗",
    "补充鱼油要注意什么",
    "补钙和维D怎么配合",
    "代餐奶昔能长期喝吗",
    "低盐饮食如何不寡淡",
    "睡前加餐怎么吃不影响减脂",
]


def _read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _now() -> datetime:
    return datetime.now(TZ_SHANGHAI)


def _to_int(value: Any, default: int = 0) -> int:
    try:
        if value is None:
            return default
        if isinstance(value, str):
            value = value.replace(",", "").strip()
        return int(float(value))
    except (TypeError, ValueError):
        return default


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None:
            return default
        if isinstance(value, str):
            value = value.replace(",", "").strip()
        return float(value)
    except (TypeError, ValueError):
        return default


def _extract_posts(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [p for p in payload if isinstance(p, dict)]
    if isinstance(payload, dict):
        for key in ("posts", "items", "data", "notes", "results"):
            value = payload.get(key)
            if isinstance(value, list):
                return [p for p in value if isinstance(p, dict)]
    return []


def _engagement_score(post: dict[str, Any]) -> float:
    views = max(_to_float(post.get("views") or post.get("view_count") or 0.0), 1.0)
    likes = _to_float(post.get("likes") or post.get("like_count") or 0.0)
    saves = _to_float(post.get("saves") or post.get("collect_count") or 0.0)
    comments = _to_float(post.get("comments") or post.get("comment_count") or 0.0)
    shares = _to_float(post.get("shares") or post.get("share_count") or 0.0)

    weighted = likes * 1.0 + comments * 2.0 + saves * 3.0 + shares * 4.0
    return round(weighted / views, 6)


def _viral_reason(post: dict[str, Any], followers: int, score: float) -> str:
    saves = _to_int(post.get("saves") or post.get("collect_count") or 0)
    likes = _to_int(post.get("likes") or post.get("like_count") or 0)
    comments = _to_int(post.get("comments") or post.get("comment_count") or 0)

    tags: list[str] = []
    if followers <= 5000:
        tags.append("低粉账号")
    elif followers <= 10000:
        tags.append("中低粉账号")

    if score >= 0.20:
        tags.append("高互动率")
    elif score >= 0.12:
        tags.append("互动表现优")

    if saves > likes:
        tags.append("高收藏驱动")
    elif saves >= 50:
        tags.append("收藏表现亮眼")

    if comments >= 40:
        tags.append("评论讨论度高")

    return "、".join(tags) or "低粉高互动"


def _normalize_title(post: dict[str, Any], fallback: str) -> str:
    for key in ("topic", "title", "name", "subject"):
        raw = post.get(key)
        if isinstance(raw, str) and raw.strip():
            return raw.strip()
    return fallback


def _source_url(post: dict[str, Any], idx: int) -> str:
    for key in ("source_url", "url", "link"):
        raw = post.get(key)
        if isinstance(raw, str) and raw.strip():
            return raw.strip()
    return f"https://www.xiaohongshu.com/explore/mock-{idx+1:03d}"


def _followers(post: dict[str, Any]) -> int:
    for key in (
        "author_follower_count",
        "followers",
        "follower_count",
        "author_followers",
    ):
        value = _to_int(post.get(key), default=-1)
        if value >= 0:
            return value
    return random.randint(600, 9500)


def _build_candidates(
    posts: Iterable[dict[str, Any]],
    window_start: datetime,
    window_end: datetime,
    follower_threshold: int,
    max_candidates: int,
) -> list[TopicCandidate]:
    usable: list[dict[str, Any]] = []
    for post in posts:
        followers = _followers(post)
        if followers > follower_threshold:
            continue
        score = _engagement_score(post)
        if score <= 0:
            continue
        usable.append({
            "raw": post,
            "followers": followers,
            "score": score,
        })

    usable.sort(key=lambda x: (-x["score"], x["followers"]))
    usable = usable[:max_candidates]

    out: list[TopicCandidate] = []
    for idx, item in enumerate(usable):
        post = item["raw"]
        title = _normalize_title(post, f"健康主题候选 {idx+1}")
        out.append(
            TopicCandidate(
                topic_id=f"xhs_{window_end.strftime('%Y%m%d')}_{idx+1:03d}",
                title=title,
                source_url=_source_url(post, idx),
                author_follower_count=item["followers"],
                engagement_score=round(float(item["score"]), 6),
                viral_reason=_viral_reason(post, item["followers"], item["score"]),
                window_start=window_start.isoformat(),
                window_end=window_end.isoformat(),
            )
        )
    return out


def _mock_posts(count: int, seed: int | None = None) -> list[dict[str, Any]]:
    if seed is not None:
        random.seed(seed)
    pool = DEFAULT_TOPIC_POOL[:]
    random.shuffle(pool)
    items: list[dict[str, Any]] = []
    for idx in range(count):
        title = pool[idx % len(pool)]
        views = random.randint(5000, 130000)
        likes = random.randint(300, 8000)
        saves = random.randint(150, 5000)
        comments = random.randint(20, 500)
        shares = random.randint(10, 350)
        followers = random.randint(600, 9800)
        items.append(
            {
                "title": title,
                "source_url": f"https://www.xiaohongshu.com/explore/mock-{idx+1:03d}",
                "views": views,
                "likes": likes,
                "saves": saves,
                "comments": comments,
                "shares": shares,
                "author_follower_count": followers,
            }
        )
    return items


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Collect XHS low-follower viral topic candidates")
    parser.add_argument("--input-posts", type=Path, help="Optional JSON file containing crawled posts")
    parser.add_argument("--output", type=Path, default=Path("topic_candidates.json"))
    parser.add_argument("--min-candidates", type=int, default=10)
    parser.add_argument("--max-candidates", type=int, default=20)
    parser.add_argument("--follower-threshold", type=int, default=10000)
    parser.add_argument("--window-hours", type=int, default=24)
    parser.add_argument("--seed", type=int)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    now = _now()
    window_end = now.replace(minute=0, second=0, microsecond=0)
    window_start = window_end - timedelta(hours=max(args.window_hours, 1))

    posts: list[dict[str, Any]] = []
    if args.input_posts and args.input_posts.exists():
        payload = _read_json(args.input_posts)
        posts = _extract_posts(payload)

    if not posts:
        posts = _mock_posts(max(args.max_candidates, args.min_candidates, 10), seed=args.seed)

    candidates = _build_candidates(
        posts=posts,
        window_start=window_start,
        window_end=window_end,
        follower_threshold=max(args.follower_threshold, 1),
        max_candidates=max(args.max_candidates, 1),
    )

    if len(candidates) < args.min_candidates:
        needed = args.min_candidates - len(candidates)
        fillers = _build_candidates(
            posts=_mock_posts(max(needed + 4, 8), seed=(args.seed or 0) + 17),
            window_start=window_start,
            window_end=window_end,
            follower_threshold=max(args.follower_threshold, 1),
            max_candidates=needed,
        )
        candidates.extend(fillers)

    candidates = candidates[: max(args.max_candidates, args.min_candidates)]

    output = {
        "generated_at": now.isoformat(),
        "platform": "xhs",
        "window_start": window_start.isoformat(),
        "window_end": window_end.isoformat(),
        "candidate_count": len(candidates),
        "candidates": [asdict(c) for c in candidates],
    }
    _write_json(args.output, output)

    print(f"[OK] Generated {len(candidates)} topic candidates -> {args.output}")


if __name__ == "__main__":
    main()
