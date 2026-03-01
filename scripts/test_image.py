
import os
import sys
import logging
from dotenv import load_dotenv

# Add project root path
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(project_root)

try:
    from scripts.utils.image_client import ImageClient
except ImportError:
    # Fallback if running from within scripts dir
    sys.path.append(os.path.join(project_root, 'scripts'))
    from utils.image_client import ImageClient

# Setup logging
logging.basicConfig(level=logging.INFO)

# Load env
load_dotenv('f:/antgravity project/xhs-health-video/.env')

print(f"Key: {os.getenv('OPENAI_API_KEY')[:10]}...")

try:
    client = ImageClient()
    print("Client initialized. Generating image...")
    path = client.generate_image("A futuristic banana", output_path="test_banana.png")
    print(f"Success! Image saved to {path}")
except Exception as e:
    print(f"Error: {e}")
