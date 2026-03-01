---
name: xhs-health-video
description: Automates the creation of health/wellness videos for Xiaohongshu (Little Red Book). Uses ZhipuAI (GLM-4) for script generation, Gemini for images, ElevenLabs for TTS, and FFmpeg for video assembly.
author: Antigravity
version: 1.0.0
---

# 小红书养生视频生成助手

帮助用户自动生成高质量的养生科普短视频，适配小红书竖屏风格。

## 功能特性
- **智能文案**: 使用 GLM-4 模型生成符合小红书调性的养生文案（含标题、分镜、口语化旁白）。
- **AI 配图**: 使用 Gemini 模型生成高质量、极简风格的封面和配图。
- **情感配音**: 使用 ElevenLabs 生成自然流畅的中文旁白。
- **自动剪辑**: 使用 FFmpeg 自动拼接素材，添加 Ken Burns 运镜效果、背景音乐和字幕。

## 前置要求
1. **Python 3.8+**
2. **FFmpeg**: 必须安装并添加到系统 PATH 环境变量中。
   - 验证: 在终端运行 `ffmpeg -version`
3. **API Keys**:
   - ZhipuAI (智谱清言) API Key
   - Google Gemini API Key
   - ElevenLabs API Key

## 快速开始

### 1. 安装依赖
在 Skill 目录下运行：
```bash
pip install -r requirements.txt
```

### 2. 配置环境
复制 `.env.example` 为 `.env` 并填入 API Keys：
```bash
cp .env.example .env
```
编辑 `.env` 文件，填入你的密钥。

### 3. 运行生成
基本用法：
```bash
python scripts/generate_video.py --topic "睡前泡脚的好处"
```

指定参数：
```bash
python scripts/generate_video.py --topic "牛油果神仙吃法" --voice_id "your_voice_id" --bgm_volume -20
```

## 输出结果
生成结果将保存在 `output/` 目录下，按 `topic_timestamp` 命名。
- `final_video.mp4`: 最终成片
- `script.json`: 视频脚本和分镜信息
- `assets/`: 下载的图片和音频素材

## 自定义
- 修改 `references/styles.json` 可调整字体、颜色等视觉风格。
- 修改 `references/prompt_templates.py` 可调整 AI 生成的 Prompt 策略。
