import httpx

from pydantic import ValidationError

from app.agent.llm.schemas import LLMInterpretation
from app.agent.llm.prompts import (
    SYSTEM_PROMPT,
    build_user_prompt
)
from app.integrations.tms.retry import parse_retry_after


class LLMError(Exception):
    pass


class LLMClient:

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        timeout: float = 15
    ):

        if not base_url or not api_key or not model:
            raise ValueError("LLM configuration is incomplete")

        self.model = model

        self.client = httpx.AsyncClient(
            base_url=base_url.rstrip("/") + "/",
            timeout=timeout
        )

        self.api_key = api_key

    async def close(self):
        await self.client.aclose()

    async def interpret(
        self,
        message: str,
        language: str,
        context: list[str] | None = None
    ) -> LLMInterpretation:

        payload = {
            "model": self.model,
            "temperature": 0,
            "max_tokens": 500,
            "response_format": {
                "type": "json_object"
            },
            "messages": [
                {
                    "role": "system",
                    "content": SYSTEM_PROMPT
                },
                {
                    "role": "user",
                    "content": build_user_prompt(
                        message,
                        language,
                        context or []
                    )
                }
            ]
        }

        try:

            response = await self.client.post(
                "chat/completions",
                json=payload,
                headers={
                    "Authorization": f"Bearer {self.api_key}"
                }
            )

            response.raise_for_status()

            body = response.json()

            content = body["choices"][0]["message"]["content"]

            return LLMInterpretation.model_validate_json(
                content
            )

        except (
            httpx.TimeoutException,
            httpx.RequestError,
            httpx.HTTPStatusError,
            ValidationError,
            KeyError,
            ValueError,
            TypeError
        ) as exc:

            # Never expose credentials or raw customer text
            # in the exception.
            raise LLMError(
                f"LLM interpretation failed: {type(exc).__name__}"
            ) from exc