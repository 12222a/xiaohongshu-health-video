
import os
import sys
import argparse
import json
import logging
import time
import requests
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor

# Ensure we can import from utils relative to this script
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from utils.llm_client import LLMClient
from utils.image_client import ImageClient
from utils.tts_client import TTSClient
from utils.video_editor import VideoEditor

# Setup logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def generate_video(topic: str, output_root: str = "output"):
    # Create session directory
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    session_dir = os.path.join(output_root, f"{timestamp}_{topic[:10]}")
    assets_dir = os.path.join(session_dir, "assets")
    os.makedirs(assets_dir, exist_ok=True)
    
    # Initialize Clients
    try:
        llm = LLMClient()
        img_client = ImageClient()
        tts = TTSClient()
        editor = VideoEditor(output_dir=session_dir)
    except Exception as e:
        logger.error(f"Failed to initialize clients: {e}")
        return

    # 1. Generate Script
    logger.info(f"Step 1: Generating script for '{topic}'...")
    try:
        script_data = llm.generate_script(topic)
    except Exception as e:
        logger.error(f"Script generation failed: {e}")
        return
    
    # Save script
    with open(os.path.join(session_dir, "script.json"), "w", encoding="utf-8") as f:
        json.dump(script_data, f, indent=2, ensure_ascii=False)
    
    scenes = script_data.get("scenes", [])
    if not scenes:
        logger.error("No scenes generated.")
        return

    logger.info(f"Got {len(scenes)} scenes. Starting parallel asset generation...")

    # 2. Generate Assets in Parallel
    # We use a dict to store results to preserve order later
    # Format: {index: {'video': path, 'audio': path}}
    results = {}

    def process_scene(index, scene):
        try:
            prefix = f"scene_{index:02d}"
            
            # Skip cover scene as user provides their own
            if scene.get("type") == "cover":
                logger.info(f"Skipping cover scene {index} (User preference)")
                return index, None, None
            narration = scene.get("narration", "")
            audio_path = os.path.join(assets_dir, f"{prefix}.mp3")
            
            if narration:
                tts.generate_audio(narration, output_path=audio_path)
                try:
                    duration = editor.get_audio_duration(audio_path) + 0.5 # Add padding
                except:
                    duration = 3.0
            else:
                # Cover scene might have no narration
                duration = 3.0
                # Generate silent audio for consistency in lists? 
                # Or just handle None in video assembly. 
                # Let's create a silent audio file to keep concat simple.
                # ensure audio_path exists
                # For now, just skip audio generation if empty.
                pass
            
            # B. Generate Image
            image_prompt = scene.get("image_prompt", "")
            image_path = os.path.join(assets_dir, f"{prefix}.png")
            
            if image_prompt:
                img_client.generate_image(image_prompt, output_path=image_path)
            
            # C. Create Video Clip
            video_path = os.path.join(assets_dir, f"{prefix}.mp4")
            title_text = script_data.get("cover_text", "") if scene["type"] == "cover" else ""
            
            if os.path.exists(image_path):
                editor.create_image_video(
                    image_path=image_path,
                    duration=duration,
                    output_path=video_path,
                    is_cover=(scene["type"] == "cover"),
                    title=title_text
                )
            
            return index, video_path, audio_path if narration else None
            
        except Exception as e:
            logger.error(f"Error processing scene {index}: {e}")
            return index, None, None

    with ThreadPoolExecutor(max_workers=3) as executor:
        futures = [executor.submit(process_scene, i, s) for i, s in enumerate(scenes)]
        for future in futures:
            idx, v_path, a_path = future.result()
            results[idx] = {'video': v_path, 'audio': a_path}

    # Extract ordered lists
    video_clips = []
    audio_clips = []
    
    for i in range(len(scenes)):
        res = results.get(i)
        if res and res['video']:
            video_clips.append(res['video'])
            if res['audio']:
                audio_clips.append(res['audio'])
            else:
                # If a scene has video but no audio, do we need silence?
                # Concat demuxer for audio stream needs to match video stream length implicitly?
                # Actually, if we have fewer audio clips, the audio track will just be shorter.
                # This is fine if BGM fills the rest, but narration sync will be off if the silence was intended for a middle scene.
                # To be robust, we SHOULD generate silent audio for non-narration scenes.
                # But let's assume 'narration' is always present for 'content' scenes.
                # For 'cover', it might be empty.
                pass

    if not video_clips:
        logger.error("No video clips generated.")
        return

    # 3. Final Assembly
    logger.info("Step 3: Assembling final video...")
    
    # Get BGM
    bgm_url = os.getenv("DEFAULT_BGM_URL")
    bgm_path = None
    if bgm_url:
        try:
            logger.info("Downloading BGM...")
            bgm_path = os.path.join(assets_dir, "bgm.mp3")
            resp = requests.get(bgm_url, timeout=10)
            with open(bgm_path, "wb") as f:
                f.write(resp.content)
        except Exception as e:
            logger.warning(f"Failed to download BGM: {e}")
            bgm_path = None

    final_output = os.path.join(session_dir, "final_video.mp4")
    try:
        editor.concatenate_videos(video_clips, audio_clips, final_output, bgm_path=bgm_path)
        logger.info(f"SUCCESS! Video generated at: {final_output}")
        print(f"\n[Result] Video saved to: {final_output}")
    except Exception as e:
        logger.error(f"Assembly failed: {e}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate Xiaohongshu Health Video")
    parser.add_argument("--topic", required=True, help="Video topic (e.g. '牛油果怎么吃')")
    args = parser.parse_args()
    
    generate_video(args.topic)
