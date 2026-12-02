"""Anthropic-compatible vision API for document and Visio extraction."""

import base64
import os
from pathlib import Path

import anthropic
import cognee_egress

from .llm import api_token


class ApiVision:
    def __init__(self, model: str, base_url: str):
        self.model = model
        self.base_url = base_url.rstrip('/')
        cognee_egress.check_url(self.base_url + '/v1/messages', role='llm', method='POST')

    def complete_with_image(self, system: str, user: str, image_path: Path,
                            max_tokens: int = 1024) -> str:
        token = os.environ.get('ANTHROPIC_AUTH_TOKEN') or api_token(None)
        if token == 'none':
            raise RuntimeError('Vision extraction requires ANTHROPIC_AUTH_TOKEN, DOCMEM_AUTH=token-cmd, or DOCMEM_API_KEY')
        client = anthropic.Anthropic(base_url=self.base_url, auth_token=token,
                                     default_headers={'X-Application-ID': 'docmem'})
        data = base64.standard_b64encode(image_path.read_bytes()).decode('ascii')
        response = client.messages.create(
            model=self.model, max_tokens=max_tokens, system=system,
            messages=[{'role': 'user', 'content': [
                {'type': 'image', 'source': {'type': 'base64', 'media_type': 'image/png', 'data': data}},
                {'type': 'text', 'text': user},
            ]}], metadata={'application': 'docmem'})
        result = ''.join(block.text for block in response.content if block.type == 'text').strip()
        if not result:
            raise ValueError('Vision model returned an empty description')
        return result


def build_vision_chat(*, vision_model: str | None = None, base_url: str | None = None):
    url = base_url or os.environ.get('ANTHROPIC_BASE_URL') or os.environ.get('DOCMEM_API_BASE')
    if not url:
        raise RuntimeError('Vision extraction requires --api-base, ANTHROPIC_BASE_URL, or DOCMEM_API_BASE')
    model = vision_model or os.environ.get('ANTHROPIC_MODEL') or os.environ.get('DOCMEM_VISION_MODEL') or 'claude-haiku-4-5'
    return ApiVision(model, url)
