"""Zero-SDK hybrid LLM adapter supporting Gemini, OpenAI, and offline fallback.

Uses plain httpx REST calls so it works cleanly on Python 3.15+ without heavy
SDK or native-extension dependencies. If no API key is configured (or if a
remote call fails), callers cleanly fall back to the built-in heuristic mode.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _extract_json_block(text: str) -> Any:
    """Parse JSON directly or extract the first JSON object/array from text."""
    stripped = text.strip()
    try:
        return json.loads(stripped)
    except json.JSONDecodeError:
        pass

    fenced = re.search(r"```(?:json)?\s*(.*?)```", stripped, flags=re.DOTALL | re.IGNORECASE)
    if fenced:
        try:
            return json.loads(fenced.group(1).strip())
        except json.JSONDecodeError:
            pass

    for opener, closer in (("{", "}"), ("[", "]")):
        start = stripped.find(opener)
        end = stripped.rfind(closer)
        if start != -1 and end > start:
            try:
                return json.loads(stripped[start : end + 1])
            except json.JSONDecodeError:
                continue

    raise ValueError("Model response did not contain valid JSON")


class LLMClient:
    """Lightweight JSON/text client for optional Gemini or OpenAI backends."""

    def __init__(self, backend: str | None = None, timeout: float = 30.0) -> None:
        load_dotenv(PROJECT_ROOT / ".env")
        self.timeout = timeout
        self.gemini_api_key = os.getenv("GEMINI_API_KEY", "").strip()
        self.gemini_model = os.getenv("GEMINI_MODEL", "gemini-flash-lite-latest").strip()
        self.openai_api_key = os.getenv("OPENAI_API_KEY", "").strip()
        self.openai_base_url = os.getenv(
            "OPENAI_BASE_URL", "https://api.openai.com/v1"
        ).rstrip("/")
        self.openai_model = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip()

        requested = (backend or os.getenv("AGENT_BACKEND", "auto")).strip().lower()
        self.backend = self._resolve_backend(requested)

    def _resolve_backend(self, requested: str) -> str:
        if requested == "heuristic":
            return "heuristic"
        if requested == "gemini":
            return "gemini" if self.gemini_api_key else "heuristic"
        if requested == "openai":
            return "openai" if self.openai_api_key else "heuristic"
        # "auto"
        if self.gemini_api_key:
            return "gemini"
        if self.openai_api_key:
            return "openai"
        return "heuristic"

    @property
    def llm_enabled(self) -> bool:
        return self.backend in {"gemini", "openai"}

    async def complete_text(self, system_prompt: str, user_prompt: str) -> str | None:
        """Return generated text, or None if disabled or call fails."""
        if not self.llm_enabled:
            return None
        try:
            if self.backend == "gemini":
                return await self._call_gemini(system_prompt, user_prompt, json_mode=False)
            if self.backend == "openai":
                return await self._call_openai(system_prompt, user_prompt, json_mode=False)
        except (httpx.RequestError, httpx.HTTPStatusError, ValueError, KeyError, IndexError):
            return None
        return None

    async def complete_json(self, system_prompt: str, user_prompt: str) -> Any | None:
        """Return parsed JSON from the configured LLM, or None on fallback."""
        if not self.llm_enabled:
            return None
        try:
            if self.backend == "gemini":
                raw = await self._call_gemini(system_prompt, user_prompt, json_mode=True)
            elif self.backend == "openai":
                raw = await self._call_openai(system_prompt, user_prompt, json_mode=True)
            else:
                return None
            return _extract_json_block(raw)
        except (httpx.RequestError, httpx.HTTPStatusError, ValueError, KeyError, IndexError):
            return None

    async def _call_gemini(
        self, system_prompt: str, user_prompt: str, *, json_mode: bool
    ) -> str:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.gemini_model}:generateContent"
        )
        generation_config: dict[str, Any] = {"temperature": 0.1}
        if json_mode:
            generation_config["responseMimeType"] = "application/json"

        payload: dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": generation_config,
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                url,
                params={"key": self.gemini_api_key},
                json=payload,
            )
            response.raise_for_status()
            data = response.json()
        return data["candidates"][0]["content"]["parts"][0]["text"]

    async def _call_openai(
        self, system_prompt: str, user_prompt: str, *, json_mode: bool
    ) -> str:
        url = f"{self.openai_base_url}/chat/completions"
        payload: dict[str, Any] = {
            "model": self.openai_model,
            "temperature": 0.1,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        headers = {
            "Authorization": f"Bearer {self.openai_api_key}",
            "Content-Type": "application/json",
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(url, headers=headers, json=payload)
            response.raise_for_status()
            data = response.json()
        return data["choices"][0]["message"]["content"]
