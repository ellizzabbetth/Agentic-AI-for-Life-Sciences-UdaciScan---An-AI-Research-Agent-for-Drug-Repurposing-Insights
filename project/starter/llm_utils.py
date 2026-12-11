# Utility functions for interacting with LLMs, ensuring reliable JSON output.
import os, json, re
from typing import Any, Dict, List
from openai import OpenAI
from config import load_settings
from dotenv import load_dotenv

load_dotenv()
settings = load_settings()
_client = OpenAI()

def _strip_code_fences(text: str) -> str:
    t = text.strip()
    if t.startswith("```"):
        t = re.sub(r"^```(?:json|JSON)?", "", t).strip()
        if t.endswith("```"):
            t = t[:-3].strip()
    return t

def chat_json(system: str, user: str, temperature: float = 0.2, max_retries: int = 1) -> Dict[str, Any]:
    """LLM call that MUST return JSON; does a light fence-strip retry."""
    model = settings.model
    for attempt in range(max_retries + 1):
        resp = _client.chat.completions.create(
            model=model,
            temperature=temperature,
            messages=[
                {"role": "system", "content": system + " Always respond with STRICT JSON only."},
                {"role": "user", "content": user},
            ],
        )
        content = resp.choices[0].message.content or "{}"
        try:
            return json.loads(content)
        except Exception:
            try:
                return json.loads(_strip_code_fences(content))
            except Exception:
                if attempt >= max_retries:
                    raise
    return {}


def embed(texts: List[str], batch_size: int = 128) -> List[List[float]]:
    out = []
    for i in range(0, len(texts), batch_size):
        chunk = texts[i:i+batch_size]
        resp = _client.embeddings.create(model=settings.embed_model, input=chunk)
        out.extend([d.embedding for d in resp.data])
    return out
