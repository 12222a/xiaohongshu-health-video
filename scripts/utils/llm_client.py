
import os
import json
import logging
from typing import Dict, List, Optional
from zhipuai import ZhipuAI
from dotenv import load_dotenv

# Try to import from references, handle relative import if run as script
try:
    from references.prompt_templates import HEALTH_SCRIPT_SYSTEM_PROMPT, HEALTH_SCRIPT_USER_PROMPT_TEMPLATE
except ImportError:
    import sys
    sys.path.append(os.path.join(os.path.dirname(__file__), '../../'))
    from references.prompt_templates import HEALTH_SCRIPT_SYSTEM_PROMPT, HEALTH_SCRIPT_USER_PROMPT_TEMPLATE

load_dotenv()
logger = logging.getLogger(__name__)

class LLMClient:
    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.getenv("ZHIPUAI_API_KEY")
        if not self.api_key:
            raise ValueError("ZHIPUAI_API_KEY is not set")
        self.client = ZhipuAI(api_key=self.api_key)
        self.model = "glm-4"

    def generate_script(self, topic: str) -> Dict:
        """
        Generate a video script for the given topic using GLM-4.
        Returns a dictionary parsed from the JSON response.
        """
        user_prompt = HEALTH_SCRIPT_USER_PROMPT_TEMPLATE.format(topic=topic)
        
        try:
            logger.info(f"Sending request to ZhipuAI (Model: {self.model}) for topic: {topic}")
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": HEALTH_SCRIPT_SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt}
                ],
                top_p=0.7,
                temperature=0.8,
                max_tokens=2000, 
                stream=False
            )
            
            content = response.choices[0].message.content
            logger.debug(f"Raw LLM response: {content}")
            
            # Clean up markdown code blocks if present
            clean_content = content.replace("```json", "").replace("```", "").strip()
            
            script_data = json.loads(clean_content)
            return script_data
            
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse JSON from LLM response: {e}")
            raise ValueError("LLM did not return valid JSON")
        except Exception as e:
            logger.error(f"Error calling ZhipuAI: {e}")
            raise

if __name__ == "__main__":
    # Test the client
    logging.basicConfig(level=logging.INFO)
    try:
        client = LLMClient()
        result = client.generate_script("每天喝八杯水的真相")
        print(json.dumps(result, indent=2, ensure_ascii=False))
    except Exception as e:
        print(f"Test failed: {e}")
