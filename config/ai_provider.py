"""
AI provider abstraction — routes to Anthropic (preferred) or Groq (fallback).
If neither is configured, returns a filled template string and logs a warning.

Usage:
    from config.ai_provider import ai
    text = ai.generate("Write a 2-sentence trend description for {trend}.", max_tokens=120)
"""
from __future__ import annotations

import logging
import time

from config.settings import config, features

logger = logging.getLogger(__name__)

# Minimum seconds between consecutive AI calls (Groq free tier: 30 req/min)
_GROQ_MIN_INTERVAL = 2.0


class AIProvider:
    """Provider-agnostic text generation. Thread-unsafe (single-threaded use only)."""

    def __init__(self) -> None:
        self._client = None
        self._provider: str = "none"
        self._last_call: float = 0.0
        self._init_client()

    def _init_client(self) -> None:
        if features.anthropic_enabled:
            import anthropic
            self._client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
            self._provider = "anthropic"
            logger.info("AI provider: Anthropic Claude")
        elif features.groq_enabled:
            from groq import Groq
            self._client = Groq(api_key=config.GROQ_API_KEY)
            self._provider = "groq"
            logger.info("AI provider: Groq (free tier)")
        else:
            self._provider = "none"
            logger.warning(
                "No AI provider configured. Set GROQ_API_KEY or ANTHROPIC_API_KEY "
                "in .env to enable AI-generated text."
            )

    def generate(
        self,
        prompt: str,
        max_tokens: int = 200,
        temperature: float = 0.7,
        fallback: str = "",
    ) -> str:
        """
        Generate text from a prompt.

        Args:
            prompt: The full prompt string (already filled with template values).
            max_tokens: Maximum tokens in the response.
            temperature: Sampling temperature.
            fallback: Returned as-is when no AI provider is available.

        Returns:
            Generated text string, or fallback if no provider is configured.
        """
        if self._provider == "none":
            return fallback or "[AI text unavailable — configure GROQ_API_KEY or ANTHROPIC_API_KEY]"

        # Rate-limit for Groq free tier
        if self._provider == "groq":
            elapsed = time.monotonic() - self._last_call
            if elapsed < _GROQ_MIN_INTERVAL:
                time.sleep(_GROQ_MIN_INTERVAL - elapsed)

        try:
            if self._provider == "anthropic":
                response = self._client.messages.create(
                    model="claude-haiku-4-5-20251001",  # fast + cheap for bulk text
                    max_tokens=max_tokens,
                    temperature=temperature,
                    messages=[{"role": "user", "content": prompt}],
                )
                return response.content[0].text.strip()

            elif self._provider == "groq":
                response = self._client.chat.completions.create(
                    model="llama-3.3-70b-versatile",
                    max_tokens=max_tokens,
                    temperature=temperature,
                    messages=[{"role": "user", "content": prompt}],
                )
                self._last_call = time.monotonic()
                return response.choices[0].message.content.strip()

        except Exception as exc:
            logger.error("AI generation failed (%s): %s", self._provider, exc)
            return fallback or f"[AI generation error: {exc}]"

        return fallback


# Module-level singleton
ai = AIProvider()
