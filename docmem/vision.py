"""Anthropic-compatible vision API for document and Visio extraction."""

import base64
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

import anthropic

from . import egress
from .llm import api_token


PROMPT = (
    'Describe the engineering information visible in this document image. '
    'Identify components, labels, connections, tables and relevant values. '
    'State uncertainty and do not infer unreadable details.')
GIVE_UP_AFTER = 3  # pictures in a row that failed


def media_type(data: bytes) -> str:
    """The type of a picture that vision models take; '' for any other."""
    if data[:8] == b'\x89PNG\r\n\x1a\n':
        return 'image/png'
    if data[:3] == b'\xff\xd8\xff':
        return 'image/jpeg'
    if data[:4] == b'GIF8':
        return 'image/gif'
    return 'image/webp' if data[:4] == b'RIFF' and data[8:12] == b'WEBP' else ''


class Describer:
    """Describes pictures with any model that has ``complete_with_image`` and keeps each answer in a private folder, so that
    the next scan does not ask again. What goes wrong with one picture is told and does not stop the scan, except
    when the server refuses the login; after some failures in a row no more pictures are tried."""

    def __init__(self, chat, folder: Path | None = None):
        self.chat = chat
        self.folder = folder or Path(os.environ.get('DOCMEM_DESCRIPTIONS_DIR') or '~/.cache/docmem/descriptions').expanduser()
        self.asked = self.kept = self.failed = self.in_a_row = 0

    def describe(self, picture, identity: str, context: str, label: str) -> str:
        """The description of the picture that ``picture()`` gives, or ''. ``identity`` names its content."""
        key = hashlib.sha256('\0'.join((str(getattr(self.chat, 'model', '')), PROMPT, identity, context)).encode()).hexdigest()
        kept = self.folder / f'{key}.json'
        try:
            said = json.loads(kept.read_text(encoding='utf-8'))['description']
            self.kept += 1
            return said
        except (OSError, ValueError, KeyError, TypeError):
            pass
        if self.in_a_row >= GIVE_UP_AFTER:
            self.failed += 1
            return ''
        try:
            data = picture()
            if not data:
                return ''
            if not media_type(data):
                import pymupdf

                data = pymupdf.Pixmap(data).tobytes('png')
            with tempfile.TemporaryDirectory() as folder:
                file = Path(folder) / ('picture.' + media_type(data).removeprefix('image/'))
                file.write_bytes(data)
                said = ' '.join(self.chat.complete_with_image(PROMPT, context, file, max_tokens=1600).split())
            if not said:
                raise ValueError('an empty description')
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as e:
            raise SystemExit(f'docmem scan: the vision model refused the login: {e}') from None
        except Exception as e:  # one picture: LibreOffice, a format, the server
            self.failed += 1
            self.in_a_row += 1
            print(f'docmem scan: no description of {label}: {type(e).__name__}: {e}', file=sys.stderr)
            if self.in_a_row == GIVE_UP_AFTER:
                print(f'docmem scan: {GIVE_UP_AFTER} pictures in a row failed; no more are described in this scan', file=sys.stderr)
            return ''
        self.asked += 1
        self.in_a_row = 0
        self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        fd, tmp = tempfile.mkstemp(dir=self.folder)  # only its owner can read it
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump({'description': said, 'model': str(getattr(self.chat, 'model', ''))}, f, ensure_ascii=False)
        os.replace(tmp, kept)
        return said

    def summary(self) -> str:
        return f'pictures described: {self.asked} now, {self.kept} known from before, {self.failed} without a description'


class ApiVision:
    def __init__(self, model: str, base_url: str):
        self.model = model
        self.base_url = base_url.rstrip('/')
        egress.check_url(self.base_url + '/v1/messages', role='llm', method='POST')

    def complete_with_image(self, system: str, user: str, image_path: Path,
                            max_tokens: int = 1024) -> str:
        token = os.environ.get('ANTHROPIC_AUTH_TOKEN') or api_token(None)
        if token == 'none':
            raise RuntimeError('Vision extraction requires ANTHROPIC_AUTH_TOKEN, DOCMEM_AUTH=token-cmd, or DOCMEM_API_KEY')
        client = anthropic.Anthropic(base_url=self.base_url, auth_token=token,
                                     default_headers={'X-Application-ID': 'docmem'})
        raw = image_path.read_bytes()
        data = base64.standard_b64encode(raw).decode('ascii')
        response = client.messages.create(
            model=self.model, max_tokens=max_tokens, system=system,
            messages=[{'role': 'user', 'content': [
                {'type': 'image', 'source': {'type': 'base64', 'media_type': media_type(raw) or 'image/png', 'data': data}},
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
