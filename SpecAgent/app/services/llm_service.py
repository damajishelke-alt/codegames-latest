from __future__ import annotations

from app.config import settings


class LLMService:
    def __init__(self):
        self._client = None
        if settings.openai_api_key:
            try:
                from openai import OpenAI

                self._client = OpenAI(api_key=settings.openai_api_key)
            except Exception:
                self._client = None

    def available(self) -> bool:
        return self._client is not None

    def complete(self, prompt: str, system: str = "You are a precise software engineering assistant.") -> str:
        if not self._client:
            return ""
        response = self._client.chat.completions.create(
            model=settings.openai_model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            temperature=0.1,
        )
        return response.choices[0].message.content or ""
