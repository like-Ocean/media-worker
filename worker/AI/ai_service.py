import json

import httpx
from core.config import settings
from .summary_prompts import summary_messages
from contracts.summary_schemas import SummarySection


class AIServiceError(RuntimeError):
    """Public error without provider response bodies or credentials."""


class AIService:
    def __init__(self, config=None, transport=None):
        self.config = config if config is not None else settings
        self.transport = transport

    def _connection(self):
        config = self.config
        if config.AI_PROVIDER == 'openrouter':
            if not config.OPENROUTER_API_KEY.strip() or not config.OPENROUTER_MODEL.strip():
                raise AIServiceError('OpenRouter requires OPENROUTER_API_KEY and OPENROUTER_MODEL')
            return (f'{config.OPENROUTER_BASE_URL.rstrip("/")}/chat/completions',
                    config.OPENROUTER_API_KEY, config.OPENROUTER_MODEL)
        if not config.TIMEWEB_AGENT_ACCESS_ID.strip():
            raise AIServiceError('Timeweb requires TIMEWEB_AGENT_ACCESS_ID')
        return (f'{config.TIMEWEB_FULL_BASE_URL.rstrip("/")}/v1/chat/completions',
                config.TIMEWEB_API_KEY, config.TIMEWEB_MODEL)

    async def _complete(self, messages, max_tokens=None, temperature=None):
        endpoint, key, model = self._connection()
        headers = {'Content-Type': 'application/json'}
        if key:
            headers['Authorization'] = f'Bearer {key}'
        payload = {
            'model': model, 'messages': messages,
            'max_tokens': max_tokens or self.config.AI_MAX_TOKENS,
            'temperature': self.config.AI_TEMPERATURE if temperature is None else temperature
        }
        try:
            async with httpx.AsyncClient(timeout=self.config.AI_TIMEOUT, transport=self.transport) as client:
                response = await client.post(endpoint, headers=headers, json=payload)
            if response.status_code != 200:
                raise AIServiceError(f'AI provider returned HTTP {response.status_code}')
            data = response.json()
            if data.get('error'):
                raise AIServiceError('AI provider reported an error')
            choice = data['choices'][0]
            if choice.get('finish_reason') == 'length':
                raise AIServiceError('AI response exceeded the token limit')
            content = choice['message']['content']
            if not isinstance(content, str) or not content.strip():
                raise ValueError('Empty content')
            return content.strip()
        except httpx.TimeoutException:
            raise AIServiceError('AI request timeout') from None
        except httpx.RequestError:
            raise AIServiceError('AI provider connection failed') from None
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            raise AIServiceError('Invalid AI response format') from None

    async def summarize_lecture(self, data, *, language='ru', combine=False, max_tokens=1600):
        content = await self._complete(
            summary_messages(data, language, combine=combine), max_tokens=max_tokens, temperature=0.2
        )
        try:
            return SummarySection.model_validate(self._parse_json_response(content))
        except (ValueError, TypeError):
            raise AIServiceError('Invalid lecture summary structure') from None

    @staticmethod
    def _parse_json_response(content: str):
        content = content.strip()
        if content.startswith('```json'):
            content = content[7:]
        elif content.startswith('```'):
            content = content[3:]
        if content.endswith('```'):
            content = content[:-3]
        return json.loads(content.strip())
