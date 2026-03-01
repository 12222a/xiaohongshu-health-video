# Dialogue Prompt

Role setup:
- Speaker A: Male nutritionist (focused on practical nutrition choices).
- Speaker B: Female food science researcher (focused on evidence and mechanisms).

Task:
Generate a two-expert dialogue for topic "{topic}" based on the health document.

Output format (JSON only):
{
  "topic": "...",
  "personas": {
    "male_nutritionist": "...",
    "female_food_scientist": "..."
  },
  "turns": [
    {"speaker": "male_nutritionist", "text": "..."},
    {"speaker": "female_food_scientist", "text": "..."}
  ],
  "closing_disclaimer": "..."
}

Constraints:
- 10-12 turns.
- Strict alternation between male/female speakers.
- 1-2 sentences per turn.
- Conversational but professional tone.
- Include practical comparisons when relevant (for example flaxseed oil vs perilla oil).
- Include compliance-safe closing disclaimer.
- No markdown fences. JSON only.
