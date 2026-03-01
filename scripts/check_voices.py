import requests, os, sys
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))

key = os.getenv('ELEVENLABS_API_KEY')
r = requests.get('https://api.elevenlabs.io/v1/voices', headers={'xi-api-key': key})
voices = r.json().get('voices', [])
for v in voices[:20]:
    labels = v.get('labels', {})
    lang = labels.get('language', 'unknown')
    desc = labels.get('description', '')
    print(f"{v['voice_id']} | {v['name']} | {lang} | {desc}")
