"""A minimal client for any OpenAI-compatible chat endpoint (vLLM, SlotServe, Ollama, hosted APIs)."""
from __future__ import annotations

import os
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Protocol


class Chat(Protocol):
    def __call__(self, system: str, user: str, max_tokens: int, seed: int) -> str: ...


class OpenAIChat:
    def __init__(self, base_url: str, model: str, api_key: str | None = None, temperature: float = 0.7,
                 timeout: float = 300.0, retries: int = 3):
        import httpx

        self.url = base_url.rstrip("/") + "/chat/completions"
        self.model, self.temperature, self.retries = model, temperature, retries
        key = api_key or os.environ.get("OPENAI_API_KEY", "none")
        self.http = httpx.Client(timeout=timeout, headers={"Authorization": f"Bearer {key}"})

    def __call__(self, system: str, user: str, max_tokens: int, seed: int) -> str:
        messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": user}]
        body = {"model": self.model, "messages": messages, "max_tokens": max_tokens,
                "temperature": self.temperature, "seed": seed}
        for attempt in range(self.retries):
            try:
                r = self.http.post(self.url, json=body)
                if r.status_code == 429 or r.status_code >= 500:
                    raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
                r.raise_for_status()
                return r.json()["choices"][0]["message"]["content"] or ""
            except Exception:
                if attempt == self.retries - 1:
                    raise
                time.sleep(2 ** attempt)
        raise AssertionError("unreachable")


def parallel(fn, items: list, workers: int = 16) -> list:
    """Map in threads, keeping order. A server batches concurrent requests, so this is what makes runs fast."""
    with ThreadPoolExecutor(workers) as pool:
        return list(pool.map(fn, items))
