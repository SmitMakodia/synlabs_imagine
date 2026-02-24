# llm/client.py
"""
Unified LLM client supporting Anthropic (Claude), OpenAI (GPT), and Kimi.

The LLMClient provides a consistent interface regardless of which model
provider you're using. The MemoryManager calls this with assembled context
— it doesn't care whether you're using Claude or GPT-4o.

Provider-specific API differences handled internally:
- Anthropic: system prompt is a separate parameter, not a message
- OpenAI:    system prompt is a {"role": "system", ...} message
- Kimi:      OpenAI-compatible API (same format as OpenAI)

Retry logic:
- Exponential backoff on rate limit errors (429)
- Max 3 retries with 2^n second delays (2s, 4s, 8s)
- Non-retryable errors (auth, invalid request) fail immediately

Usage:
    client = LLMClient(
        provider="anthropic",
        api_key="sk-ant-...",
        default_model="claude-3-5-sonnet-20241022",
    )
    response = client.chat(
        system="You are an expert coding assistant.",
        messages=[{"role": "user", "content": "Fix the login bug"}],
        max_tokens=4096,
    )
    print(response.content)
    print(f"Used {response.input_tokens} input + {response.output_tokens} output tokens")
"""

import time
from typing import List, Dict, Optional, Any
from dataclasses import dataclass


@dataclass
class LLMResponse:
    """Standardized response from any LLM provider."""
    content: str                # The text response
    model: str                  # Model that generated it
    input_tokens: int           # Tokens consumed by input
    output_tokens: int          # Tokens consumed by output
    stop_reason: str            # "end_turn", "max_tokens", "stop_sequence"
    raw_response: Any = None    # The provider's original response object


class LLMClient:
    """
    Provider-agnostic LLM client with retry logic and token tracking.

    Supports:
    - Anthropic Claude (claude-3-5-sonnet, claude-3-haiku, etc.)
    - OpenAI GPT (gpt-4o, gpt-4o-mini, etc.)
    - Kimi / Moonshot AI (moonshot-v1-128k, etc.) — OpenAI-compatible

    All providers expose the same interface:
    - chat(): For the primary LLM interactions (code generation)
    - complete(): For compression/extraction tasks (cheaper model)
    """

    SUPPORTED_PROVIDERS = ("anthropic", "openai", "kimi")

    def __init__(
        self,
        provider: str,
        api_key: str,
        default_model: str,
        base_url: Optional[str] = None,
        max_retries: int = 3,
        timeout: int = 120,
    ):
        if provider not in self.SUPPORTED_PROVIDERS:
            raise ValueError(
                f"Unknown provider '{provider}'. "
                f"Supported: {self.SUPPORTED_PROVIDERS}"
            )

        self.provider = provider
        self.api_key = api_key
        self.default_model = default_model
        self.base_url = base_url
        self.max_retries = max_retries
        self.timeout = timeout

        # Running token usage counters for cost tracking
        self._total_input_tokens: int = 0
        self._total_output_tokens: int = 0
        self._total_calls: int = 0

        # Lazy-initialized provider client
        self._client = None

    def _get_client(self):
        """Lazy-initializes the provider's SDK client."""
        if self._client is not None:
            return self._client

        if self.provider == "anthropic":
            try:
                import anthropic
                self._client = anthropic.Anthropic(
                    api_key=self.api_key,
                    timeout=self.timeout,
                )
            except ImportError:
                raise ImportError(
                    "anthropic package not installed. "
                    "Run: pip install anthropic"
                )

        elif self.provider in ("openai", "kimi"):
            try:
                from openai import OpenAI
                kwargs = {"api_key": self.api_key, "timeout": self.timeout}
                if self.base_url:
                    kwargs["base_url"] = self.base_url
                elif self.provider == "kimi":
                    # Kimi uses OpenAI-compatible API at Moonshot's endpoint
                    kwargs["base_url"] = "https://api.moonshot.cn/v1"
                self._client = OpenAI(**kwargs)
            except ImportError:
                raise ImportError(
                    "openai package not installed. Run: pip install openai"
                )

        return self._client

    def chat(
        self,
        messages: List[Dict[str, str]],
        system: Optional[str] = None,
        model: Optional[str] = None,
        max_tokens: int = 8096,
        temperature: float = 0.2,
        stream: bool = False,
    ) -> LLMResponse:
        """
        Primary chat method — used for all code generation interactions.

        This is what the main application loop calls after building context
        with MemoryManager.build_context().

        Args:
            messages:     List of {"role": "user"/"assistant", "content": "..."}
                         Use AssembledContext.to_api_messages() to generate this
            system:       System prompt text
                         Use AssembledContext.system_prompt for this
            model:        Model to use (defaults to self.default_model)
            max_tokens:   Max tokens in the response
            temperature:  Sampling temperature (0.0=deterministic, 1.0=creative)
                         Use 0.1-0.3 for code generation (accuracy over creativity)
            stream:       Whether to stream the response (not yet fully implemented)

        Returns:
            LLMResponse with content, token counts, and stop reason
        """
        use_model = model or self.default_model
        last_error = None

        for attempt in range(self.max_retries):
            try:
                if self.provider == "anthropic":
                    response = self._anthropic_chat(
                        messages, system, use_model, max_tokens, temperature
                    )
                else:
                    response = self._openai_chat(
                        messages, system, use_model, max_tokens, temperature
                    )

                # Track token usage
                self._total_input_tokens += response.input_tokens
                self._total_output_tokens += response.output_tokens
                self._total_calls += 1

                return response

            except Exception as e:
                last_error = e
                error_str = str(e).lower()

                # Rate limit — wait and retry
                if "rate" in error_str or "429" in error_str:
                    wait = 2 ** (attempt + 1)
                    print(f"[LLMClient] Rate limited. Waiting {wait}s...")
                    time.sleep(wait)
                    continue

                # Auth errors — don't retry
                if "auth" in error_str or "401" in error_str or "403" in error_str:
                    raise e

                # Other errors — brief wait and retry
                if attempt < self.max_retries - 1:
                    time.sleep(1)
                    continue

        raise RuntimeError(
            f"LLM call failed after {self.max_retries} attempts. "
            f"Last error: {last_error}"
        )

    def complete(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        max_tokens: int = 600,
        temperature: float = 0.1,
    ) -> str:
        """
        Simple completion — returns just the text content.
        Used internally by the Compressor and RuleExtractor for cheap,
        structured extraction tasks that don't need the full LLMResponse.
        """
        response = self.chat(
            messages=messages,
            model=model,
            max_tokens=max_tokens,
            temperature=temperature,
        )
        return response.content

    def _anthropic_chat(
        self,
        messages: List[Dict],
        system: Optional[str],
        model: str,
        max_tokens: int,
        temperature: float,
    ) -> LLMResponse:
        """
        Calls the Anthropic Messages API.

        Key differences from OpenAI:
        - System prompt is a separate 'system' parameter, not a message
        - Response is in message.content[0].text (not choices[0].message.content)
        - Token counts are in usage.input_tokens / usage.output_tokens
        - Stop reason uses "end_turn" instead of "stop"
        """
        client = self._get_client()

        kwargs = {
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        if system:
            kwargs["system"] = system

        raw = client.messages.create(**kwargs)

        content = ""
        if raw.content and len(raw.content) > 0:
            content = raw.content[0].text

        return LLMResponse(
            content=content,
            model=raw.model,
            input_tokens=raw.usage.input_tokens,
            output_tokens=raw.usage.output_tokens,
            stop_reason=raw.stop_reason or "end_turn",
            raw_response=raw,
        )

    def _openai_chat(
        self,
        messages: List[Dict],
        system: Optional[str],
        model: str,
        max_tokens: int,
        temperature: float,
    ) -> LLMResponse:
        """
        Calls the OpenAI Chat Completions API (also used for Kimi).

        System prompt is injected as the first message with role='system'.
        Token counts come from response.usage.
        """
        client = self._get_client()

        # Prepend system message if provided
        full_messages = []
        if system:
            full_messages.append({"role": "system", "content": system})
        full_messages.extend(messages)

        raw = client.chat.completions.create(
            model=model,
            messages=full_messages,
            max_tokens=max_tokens,
            temperature=temperature,
        )

        content = raw.choices[0].message.content or ""
        stop_reason = raw.choices[0].finish_reason or "stop"

        return LLMResponse(
            content=content,
            model=raw.model,
            input_tokens=raw.usage.prompt_tokens,
            output_tokens=raw.usage.completion_tokens,
            stop_reason=stop_reason,
            raw_response=raw,
        )

    def get_usage_stats(self) -> dict:
        """Returns total token usage across all calls in this session."""
        return {
            "total_calls": self._total_calls,
            "total_input_tokens": self._total_input_tokens,
            "total_output_tokens": self._total_output_tokens,
            "total_tokens": self._total_input_tokens + self._total_output_tokens,
        }
