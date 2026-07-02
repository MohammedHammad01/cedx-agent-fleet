"""Real LLM providers — Gemini (default), OpenAI, Claude.

Each is optional: the SDK is imported lazily so the container runs offline in
``deterministic`` mode without any of these packages installed. When ``live``
mode is selected the provider sends ``system`` + JSON payload and expects a JSON
object back, which is parsed into the structured :class:`LLMResponse`.

All three implement the identical :class:`LLMClient` contract, which is the
whole point of the abstraction: swapping providers touches only config.
"""
from __future__ import annotations

import json

from app.llm.base import LLMClient, LLMRequest, LLMResponse, estimate_tokens


def _build_prompt(request: LLMRequest) -> str:
    return (
        f"{request.system}\n\n"
        f"TASK: {request.task} (prompt_version={request.prompt_version})\n"
        f"INPUT (JSON):\n{json.dumps(request.payload, default=str)}\n\n"
        "Respond with a single valid JSON object only."
    )


def _parse_json(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text[text.find("{"):]
    start, end = text.find("{"), text.rfind("}")
    return json.loads(text[start : end + 1])


class GeminiClient(LLMClient):
    name = "gemini"

    def __init__(self, api_key: str) -> None:
        import google.generativeai as genai  # lazy

        genai.configure(api_key=api_key)
        self._genai = genai

    def complete(self, request: LLMRequest, model: str) -> LLMResponse:
        prompt = _build_prompt(request)
        resp = self._genai.GenerativeModel(model).generate_content(prompt)
        text = resp.text
        return LLMResponse(
            content=_parse_json(text), raw_text=text, model=model,
            tokens_in=estimate_tokens(prompt), tokens_out=estimate_tokens(text),
        )


class OpenAIClient(LLMClient):
    name = "openai"

    def __init__(self, api_key: str) -> None:
        from openai import OpenAI  # lazy

        self._client = OpenAI(api_key=api_key)

    def complete(self, request: LLMRequest, model: str) -> LLMResponse:
        prompt = _build_prompt(request)
        resp = self._client.chat.completions.create(
            model=model,
            messages=[{"role": "system", "content": request.system}, {"role": "user", "content": prompt}],
            response_format={"type": "json_object"},
        )
        text = resp.choices[0].message.content or "{}"
        usage = resp.usage
        return LLMResponse(
            content=_parse_json(text), raw_text=text, model=model,
            tokens_in=getattr(usage, "prompt_tokens", estimate_tokens(prompt)),
            tokens_out=getattr(usage, "completion_tokens", estimate_tokens(text)),
        )


class ClaudeClient(LLMClient):
    name = "claude"

    def __init__(self, api_key: str) -> None:
        import anthropic  # lazy

        self._client = anthropic.Anthropic(api_key=api_key)

    def complete(self, request: LLMRequest, model: str) -> LLMResponse:
        prompt = _build_prompt(request)
        msg = self._client.messages.create(
            model=model,
            max_tokens=1024,
            system=request.system,
            messages=[{"role": "user", "content": prompt}],
        )
        text = "".join(block.text for block in msg.content if block.type == "text")
        return LLMResponse(
            content=_parse_json(text), raw_text=text, model=model,
            tokens_in=msg.usage.input_tokens, tokens_out=msg.usage.output_tokens,
        )
