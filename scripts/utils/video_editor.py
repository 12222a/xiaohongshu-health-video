import os
import subprocess
import logging
import json
from typing import List, Optional
import static_ffmpeg

# Ensure ffmpeg is in path
static_ffmpeg.add_paths()

logger = logging.getLogger(__name__)

class VideoEditor:
    def __init__(self, output_dir: str = "output"):
        self.output_dir = output_dir
        self.width = 1080
        self.height = 1920
        self.fps = 30
        
        # Ensure output directory exists
        os.makedirs(self.output_dir, exist_ok=True)

    def _run_ffmpeg(self, cmd: List[str]):
        """Run FFmpeg command and handle errors."""
        logger.info(f"Running FFmpeg: {' '.join(cmd)}")
        try:
            subprocess.run(
                cmd, 
                check=True, 
                stdout=subprocess.PIPE, 
                stderr=subprocess.PIPE,
                text=True
            )
        except subprocess.CalledProcessError as e:
            logger.error(f"FFmpeg failed: {e.stderr}")
            raise RuntimeError(f"FFmpeg command failed: {e.stderr}")

    def create_image_video(self, image_path: str, duration: float, output_path: str, is_cover: bool = False, title: str = ""):
        """
        Convert a single image to a video clip with Ken Burns effect.
        If is_cover is True, adds title text.
        """
        # Ken Burns effect: Slow zoom in
        # zoompan=z='min(zoom+0.0015,1.5)':d={duration*25}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920
        # Calculate number of frames for zoompan 'd'
        frames = int(duration * self.fps)
        
        # Basic filter chain
        filters = [
            f"zoompan=z='min(zoom+0.0015,1.5)':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={self.width}x{self.height}:fps={self.fps}"
        ]
        
        # Add text for cover
        if is_cover and title:
            # Escape special chars for FFmpeg drawtext
            safe_title = title.replace("'", "").replace(":", "\\:").replace("\\", "/")
            # Try to find a valid font path on Windows
            font_path = None
            for candidate in [
                "C:/Windows/Fonts/msyh.ttc",
                "C:/Windows/Fonts/simhei.ttf",
                "C:/Windows/Fonts/simsun.ttc",
            ]:
                if os.path.exists(candidate):
                    font_path = candidate
                    break
            
            if font_path:
                # FFmpeg on Windows needs forward slashes for font path
                filters.append(
                    f"drawtext=fontfile='{font_path}':text='{safe_title}':fontsize=80:fontcolor=white:borderw=4:bordercolor=black:x=(w-text_w)/2:y=(h-text_h)/2"
                )
            else:
                logger.warning("No CJK font found, skipping title overlay")

        filter_str = ",".join(filters)

        cmd = [
            "ffmpeg", "-y",
            "-loop", "1",
            "-i", image_path,
            "-vf", filter_str,
            "-c:v", "libx264",
            "-t", str(duration),
            "-pix_fmt", "yuv420p",
            output_path
        ]
        
        self._run_ffmpeg(cmd)
        return output_path

    def concatenate_videos(self, video_paths: List[str], audio_paths: List[str], output_path: str, bgm_path: Optional[str] = None):
        """
        Concatenate video clips and mix with concatenated audio + BGM.
        """
        # 1. Create a file list for concat demuxer
        list_path = os.path.join(self.output_dir, "concat_list.txt")
        with open(list_path, "w", encoding="utf-8") as f:
            for v_path in video_paths:
                # FFmpeg requires forward slashes and escaped paths
                safe_path = v_path.replace("\\", "/").replace("'", "'\\''")
                f.write(f"file '{safe_path}'\n")
        
        # 2. Concatenate audio files first to get full narration track
        # Alternatively, we can assume 1:1 mapping and the lengths match.
        # But split audio files need to be concat as well.
        audio_list_path = os.path.join(self.output_dir, "audio_list.txt")
        with open(audio_list_path, "w", encoding="utf-8") as f:
            for a_path in audio_paths:
                safe_path = a_path.replace("\\", "/").replace("'", "'\\''")
                f.write(f"file '{safe_path}'\n")

        concat_audio_path = os.path.join(self.output_dir, "narration_full.mp3")
        self._run_ffmpeg([
            "ffmpeg", "-y",
            "-f", "concat",
            "-safe", "0",
            "-i", audio_list_path,
            "-c", "copy",
            concat_audio_path
        ])

        # 3. Final Assembly: Video Concat + Audio Mix (Narration + BGM)
        cmd = [
            "ffmpeg", "-y",
            "-f", "concat",
            "-safe", "0",
            "-i", list_path,
            "-i", concat_audio_path
        ]

        if bgm_path:
            cmd.extend(["-stream_loop", "-1", "-i", bgm_path])
            # Filter complex for mixing
            # [1:a]volume=1.0[a1];[2:a]volume=0.1[a2];[a1][a2]amix=inputs=2:duration=first[aout]
            filter_complex = "[1:a]volume=1.0[a1];[2:a]volume=0.1[a2];[a1][a2]amix=inputs=2:duration=first[aout]"
            cmd.extend([
                "-filter_complex", filter_complex,
                "-map", "0:v",
                "-map", "[aout]"
            ])
        else:
            # Just map video and narration
            cmd.extend([
                "-map", "0:v",
                "-map", "1:a"
            ])

        cmd.extend([
            "-c:v", "libx264",
            "-c:a", "aac",
            "-b:a", "192k",
            "-shortest", 
            output_path
        ])

        self._run_ffmpeg(cmd)
        return output_path

    def get_audio_duration(self, audio_path: str) -> float:
        """Get duration of audio file using ffprobe."""
        cmd = [
            "ffprobe", 
            "-v", "error", 
            "-show_entries", "format=duration", 
            "-of", "default=noprint_wrappers=1:nokey=1", 
            audio_path
        ]
        result = subprocess.run(cmd, stdout=subprocess.PIPE, text=True, check=True)
        return float(result.stdout.strip())
