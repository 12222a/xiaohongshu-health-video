
import os
import logging
import base64
from typing import Optional
from openai import OpenAI
import requests

logger = logging.getLogger(__name__)

class ImageClient:
    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.getenv("OPENAI_API_KEY") # User provided sk- key
        self.base_url = os.getenv("OPENAI_BASE_URL") # Optional base url
        
        if not self.api_key:
            raise ValueError("OPENAI_API_KEY is not set (required for Nano Banana/Image Gen)")
        
        # Initialize OpenAI client
        self.client = OpenAI(
            api_key=self.api_key,
            base_url=self.base_url
        )
        self.model = "dall-e-3" # Default to dall-e-3 compatible, or custom model name

    def generate_image(self, prompt: str, output_path: str = "output.png", aspect_ratio: str = "9:16") -> str:
        """
        Generate an image using OpenAI-compatible API.
        Returns the path to the saved image file.
        """
        # Adjust size string for DALL-E 3 standard
        size = "1024x1792" if aspect_ratio == "9:16" else "1024x1024"

        logger.info(f"Generating image (OpenAI/Nano) for: {prompt[:30]}...")
        
        try:
            # Request b64_json to avoid URL access issues with local endpoints
            response = self.client.images.generate(
                model=self.model,
                prompt=prompt,
                size=size,
                quality="standard",
                n=1,
                response_format="b64_json" 
            )
            
            if response.data:
                item = response.data[0]
                
                # Ensure directory exists
                os.makedirs(os.path.dirname(output_path), exist_ok=True)

                if hasattr(item, 'b64_json') and item.b64_json:
                    # Decode base64
                    img_data = base64.b64decode(item.b64_json)
                    with open(output_path, "wb") as f:
                        f.write(img_data)
                elif hasattr(item, 'url') and item.url:
                    # Fallback to URL
                    img_data = requests.get(item.url).content
                    with open(output_path, "wb") as f:
                        f.write(img_data)
                else:
                     raise Exception("No image data (b64_json or url) returned")

                logger.info(f"Image saved to {output_path}")
                return output_path
            else:
                raise Exception("No image returned from API")

        except Exception as e:
            logger.error(f"Image Gen Error: {e}")
            raise

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    try:
        from dotenv import load_dotenv
        load_dotenv()
        client = ImageClient()
        client.generate_image("极简风格的牛油果摄影，白色背景", output_path="test_cogview.png")
    except Exception as e:
        print(f"Test failed: {e}")
