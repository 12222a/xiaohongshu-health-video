
import os
import requests
import logging
from typing import Optional

logger = logging.getLogger(__name__)

class TTSClient:
    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.getenv("ELEVENLABS_API_KEY")
        if not self.api_key:
            raise ValueError("ELEVENLABS_API_KEY is not set")
        self.base_url = "https://api.elevenlabs.io/v1"
        self.default_voice_id = os.getenv("ELEVENLABS_VOICE_ID") or self._get_first_voice_id()

    def generate_audio(self, text: str, voice_id: Optional[str] = None, output_path: str = "output.mp3") -> str:
        """
        Generate audio from text using ElevenLabs API.
        Returns the path to the saved audio file.
        """
        voice_id = voice_id or self.default_voice_id
        url = f"{self.base_url}/text-to-speech/{voice_id}"
        
        headers = {
            "xi-api-key": self.api_key,
            "Content-Type": "application/json"
        }
        
        data = {
            "text": text,
            "model_id": "eleven_multilingual_v2",
            "voice_settings": {
                "stability": 0.5,
                "similarity_boost": 0.75
            }
        }

        logger.info(f"Generating TTS for text: {text[:20]}...")
        response = requests.post(url, json=data, headers=headers)
        
        if response.status_code != 200:
            logger.error(f"ElevenLabs API Error: {response.text}")
            raise Exception(f"ElevenLabs API failed with status {response.status_code}")

        # Ensure directory exists
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        
        with open(output_path, "wb") as f:
            f.write(response.content)
            
        logger.info(f"Audio saved to {output_path}")
        return output_path

    def _get_first_voice_id(self) -> str:
        """Fetch the first available voice ID from user's ElevenLabs account."""
        try:
            r = requests.get(f"{self.base_url}/voices", headers={"xi-api-key": self.api_key})
            voices = r.json().get("voices", [])
            if voices:
                vid = voices[0]["voice_id"]
                logger.info(f"Auto-selected voice: {voices[0]['name']} ({vid})")
                return vid
        except Exception as e:
            logger.warning(f"Failed to fetch voices: {e}")
        return "21m00Tcm4TlvDq8ikWAM"  # fallback

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    try:
        from dotenv import load_dotenv
        load_dotenv()
        client = TTSClient()
        client.generate_audio("你好，这是一段测试音频。", output_path="test_audio.mp3")
    except Exception as e:
        print(f"Test failed: {e}")
