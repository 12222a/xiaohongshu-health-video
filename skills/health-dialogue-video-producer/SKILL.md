---
name: health-dialogue-video-producer
description: Daily Xiaohongshu health-video production workflow with human topic approval, strict health-claim compliance, dual-expert dialogue scripting, dual-voice TTS (ElevenLabs with free fallback), image generation, video assembly, Feishu-first review delivery, and Obsidian webhook archival fallback. Use when a multi-agent system must produce one 9:16 (60-90s) health interpretation video per day.
---

# Health Dialogue Video Producer

## Overview
Produce a compliant daily health dialogue video for Xiaohongshu from a selected topic and deliver a review package.

Run scripts in this order:
1. collect topic candidates
2. generate health interpretation document
3. generate dialogue and dual voice audio
4. generate cover and dialogue scene images
5. assemble final video and QA report
6. deliver review package
7. archive run metadata via Obsidian webhook

## Agent Mapping
Map agents to scripts as follows:
1. TrendScoutAgent -> scripts/collect_topics.py
2. HealthVideoProducerAgent -> scripts/generate_health_doc.py, scripts/generate_dialogue_tts.py, scripts/generate_visuals.py, scripts/assemble_video.py
3. ComplianceAgent -> strict checks in generate_health_doc.py and generate_dialogue_tts.py
4. DeliveryAgent -> scripts/deliver_review_pack.py, scripts/write_obsidian_webhook.py

## Runbook

### 1. Collect Topic Candidates (09:00)
```powershell
py scripts/collect_topics.py --output runs/2026-03-01/topic_candidates.json
```

### 2. Generate Health Document
```powershell
py scripts/generate_health_doc.py --topic "How to use avocado better" --output-dir runs/2026-03-01
```

### 3. Generate Dialogue And TTS
```powershell
py scripts/generate_dialogue_tts.py --topic "How to use avocado better" --health-doc runs/2026-03-01/health_doc.md --output-dir runs/2026-03-01
```

### 4. Generate Visuals
```powershell
py scripts/generate_visuals.py --topic "How to use avocado better" --health-doc runs/2026-03-01/health_doc.md --dialogue-json runs/2026-03-01/dialogue.json --output-dir runs/2026-03-01
```

### 5. Assemble Video
```powershell
py scripts/assemble_video.py --job-id vid_20260301_1400 --topic "How to use avocado better" --health-doc runs/2026-03-01/health_doc.md --dialogue-json runs/2026-03-01/dialogue.json --cover-image runs/2026-03-01/cover.jpg --dialogue-image runs/2026-03-01/dialogue_scene.jpg --output-dir runs/2026-03-01
```

### 6. Deliver Review Package
```powershell
py scripts/deliver_review_pack.py --job-id vid_20260301_1400 --topic "How to use avocado better" --manifest runs/2026-03-01/video_artifact_manifest.json --output-dir runs/2026-03-01
```

### 7. Archive To Obsidian
```powershell
py scripts/write_obsidian_webhook.py --topic "How to use avocado better" --manifest runs/2026-03-01/video_artifact_manifest.json --review-metadata runs/2026-03-01/review_delivery.json --output-dir runs/2026-03-01
```

## Required Environment Variables
1. KIMI_API_KEY
2. KIMI_BASE_URL (optional, default `https://api.moonshot.cn/v1`)
3. HEALTH_DOC_MODEL (optional)
4. DIALOGUE_MODEL (optional)
5. IMAGE_API_KEY / IMAGE_BASE_URL / IMAGE_MODEL (optional; if not available use placeholder image fallback)
6. ELEVENLABS_API_KEY
7. ELEVENLABS_VOICE_ID_MALE
8. ELEVENLABS_VOICE_ID_FEMALE
9. FEISHU_APP_ID
10. FEISHU_APP_SECRET
11. FEISHU_RECEIVE_ID
12. FEISHU_RECEIVE_ID_TYPE (optional, default `chat_id`)
13. FEISHU_MIN_UPLOAD_MB (optional, default `0`)
14. FEISHU_MAX_UPLOAD_MB (optional, default `28`)
15. OBSIDIAN_WEBHOOK_URL (fallback)
16. REVIEW_WEBHOOK_URL (legacy generic webhook mode, optional)

## References
1. references/prompt_health_doc.md
2. references/prompt_dialogue.md
3. references/compliance_rules.md
4. references/style_9x16_xhs.md
5. references/api_contracts.schema.json
6. assets/openclaw_multi_agent_config.json

## Safety
Always enforce strict compliance:
1. block absolute efficacy claims
2. include individual difference disclaimer
3. include non-medical-advice disclaimer
4. block delivery after two failed rewrites
