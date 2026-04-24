set -a
source ./.env
set +a

API_URL="https://openrouter.ai/api/v1/chat/completions"
OPENROUTER_URL="http://localhost:3000"
OPENROUTER_SITE_NAME="TOC search"

NLP_MODEL="openai/gpt-oss-20b:free"

curl -X POST "$API_URL" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $OPENROUTER_KEY" \
  -H "HTTP-Referer: $OPENROUTER_URL" \
  -H "X-Title: $OPENROUTER_SITE_NAME" \
  -d '
  {
    "model": "'"$NLP_MODEL"'",
    "messages": [
      {
        "role": "user",
        "content": "what is TOC in geological formations?"
      }
    ],
    "temperature": 0.3,
    "max_tokens": 1000
  }' | jq