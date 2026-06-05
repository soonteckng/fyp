"""
Thin wrapper around the Groq API for text completions.

Provides two core methods:
  - complete()      → returns raw text
  - json_complete() → returns parsed dict/list, or None on failure

Singleton pattern: import and use `llm_client` directly, or call
GroqClient() which returns the same instance on every call.
"""

import json
import os
import re
from pathlib import Path
from typing import Optional, Union

from dotenv import load_dotenv

# Load .env from the backend/ folder root, regardless of where this module is imported from
_ENV_PATH = Path(__file__).parent.parent / ".env"
load_dotenv(_ENV_PATH)

DEFAULT_MODEL = "llama-3.3-70b-versatile"


class GroqClient:
    """
    Wrapper around the Groq Python SDK.

    Designed as a singleton — call get_client() to get the shared instance.
    All public methods return None on failure instead of raising.
    """

    _instance: Optional["GroqClient"] = None

    def __init__(self, model: str = DEFAULT_MODEL):
        self._model = model
        self._client = None
        self._ready = False

        api_key = os.getenv("GROQ_API_KEY")
        if not api_key:
            print("[GroqClient] WARNING: GROQ_API_KEY not set — client unavailable.")
            return

        try:
            from groq import Groq
            self._client = Groq(api_key=api_key)
            self._ready = True
        except ImportError:
            print("[GroqClient] WARNING: 'groq' package not installed. Run: pip install groq")
        except Exception as e:
            print(f"[GroqClient] WARNING: Failed to initialize Groq client: {e}")

    # ------------------------------------------------------------------
    # Singleton factory
    # ------------------------------------------------------------------

    @classmethod
    def get_client(cls, model: str = DEFAULT_MODEL) -> "GroqClient":
        """Return the shared singleton, creating it on first call."""
        if cls._instance is None:
            cls._instance = cls(model=model)
        return cls._instance

    # ------------------------------------------------------------------
    # Availability check
    # ------------------------------------------------------------------

    @classmethod
    def is_available(cls) -> bool:
        """True if the API key was found and the client initialized successfully."""
        return cls.get_client()._ready

    # ------------------------------------------------------------------
    # Core methods
    # ------------------------------------------------------------------

    def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int = 1000,
        temperature: float = 0.4,
    ) -> Optional[str]:
        """
        Send a chat completion request and return the response text.

        Returns None if the client is unavailable or the API call fails.
        """
        if not self._ready:
            print("[GroqClient] WARNING: complete() called but client is not available.")
            return None

        try:
            response = self._client.chat.completions.create(
                model=self._model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                max_tokens=max_tokens,
                temperature=temperature,
            )
            return response.choices[0].message.content
        except Exception as e:
            print(f"[GroqClient] WARNING: API call failed: {e}")
            return None

    def json_complete(
        self,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int = 1000,
        temperature: float = 0.2,
    ) -> Optional[Union[dict, list]]:
        """
        Like complete(), but instructs the model to return only valid JSON
        and parses the result into a Python dict or list.

        Strips markdown code fences (```json ... ```) before parsing.
        Returns None if the call fails or the response is not valid JSON.
        """
        json_system = (
            system_prompt.rstrip()
            + "\n\nIMPORTANT: Respond with ONLY valid JSON. "
            "No explanation, no markdown, no code fences — just the raw JSON object or array."
        )

        raw = self.complete(
            system_prompt=json_system,
            user_prompt=user_prompt,
            max_tokens=max_tokens,
            temperature=temperature,
        )
        if raw is None:
            return None

        # Strip markdown code fences if present (```json ... ``` or ``` ... ```)
        cleaned = re.sub(r"^```(?:json)?\s*", "", raw.strip(), flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned.strip())

        try:
            return json.loads(cleaned)
        except json.JSONDecodeError as e:
            print(f"[GroqClient] WARNING: JSON parse failed ({e}). Raw response:\n{raw[:300]}")
            return None


# ------------------------------------------------------------------
# Module-level singleton for easy import
# ------------------------------------------------------------------

# Usage: from backend.ml.llm_client import llm_client
llm_client = GroqClient.get_client()


# ------------------------------------------------------------------
# Quick smoke test
# ------------------------------------------------------------------

if __name__ == "__main__":
    print("=" * 50)
    print("GroqClient smoke test")
    print("=" * 50)

    client = GroqClient.get_client()
    print(f"Available: {GroqClient.is_available()}")

    if GroqClient.is_available():
        result = client.complete(
            system_prompt="You are a helpful assistant.",
            user_prompt="Say hello in 5 words",
        )
        print(f"Response: {result}")
    else:
        print("Skipping test — client not available.")
