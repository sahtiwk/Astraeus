"""Best-effort redaction for local evidence, previews and reports."""
from ipaddress import ip_address
import json
import re

# Quoted values may contain escaped delimiters and spaces. On an unfinished
# quote, conservatively consume the rest of the line.
SECRET = re.compile(
    r"""(?ix)(\b(?:(?:access|refresh|id|auth)[_-]?token|api[_-]?key|"""
    r"""client[_-]?secret|token|password|passwd|secret)\b["']?\s*[:=]\s*)(?:"""
    r'''"(?:\\[^\n]|[^"\\\n])*(?:"|(?=\n|$))'''
    r"""|'(?:\\[^\n]|[^'\\\n])*(?:'|(?=\n|$))"""
    r"""|[^\s,"';&}]+)"""
)
IPV6 = re.compile(r'(?<![\w:])(?:[0-9a-fA-F]{0,4}:){2,8}[0-9a-fA-F:.]{0,24}(?![\w:])')
PATTERNS = [
    (re.compile(r'(?i)\b(bearer\s+)[A-Za-z0-9._~+/-]+=*'), r'\1[REDACTED]'),
    (SECRET, r'\1[REDACTED]'),
    (re.compile(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b'), '[EMAIL]'),
    (re.compile(r'\b(?:\d{1,3}\.){3}\d{1,3}\b'), '[IP]'),
    (re.compile(r'(?<!\d)\d(?:[ -]?\d){12,18}(?!\d)'), '[CARD]'),
]


def _mask_ipv6(match):
    value = match[0].rstrip('.')
    try:
        ip_address(value)
    except ValueError:
        return match[0]
    return '[IP]' + match[0][len(value):]


def redact(text: str) -> str:
    if '::' in text or text.count(':') >= 7:
        text = IPV6.sub(_mask_ipv6, text)
    for pattern, replacement in PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def redact_json_record(raw: str) -> str:
    """Decode JSON escapes before masking values, including nested objects."""
    first, _, continuation = raw.partition('\n')
    try:
        record = json.loads(first)
    except (ValueError, RecursionError):
        return '[Invalid JSON record omitted]'

    def clean(value, field=None):
        if isinstance(value, dict):
            return {redact(key): '[REDACTED]' if SECRET.fullmatch(key + '=x') else clean(item, key)
                    for key, item in value.items()}
        if isinstance(value, list):
            return [clean(item) for item in value]
        if isinstance(value, str):
            return redact(value)
        if (isinstance(value, int) and 13 <= len(str(value)) <= 19
                and field not in ('time', 'timestamp', 'created')):
            return '[CARD]'
        return value

    try:
        safe = json.dumps(clean(record), ensure_ascii=True)
    except RecursionError:
        return '[Deep JSON record omitted]'
    return safe + ('\n' + redact(continuation) if continuation else '')


class HostAliases:
    """Number IP hosts in first-seen order within one file only."""

    def __init__(self):
        self._labels = {}

    def label(self, host: str) -> str:
        if not host:
            return ''
        if ':' not in host and '.' not in host:
            return redact(host)
        try:
            address = ip_address(host.removeprefix('[').removesuffix(']'))
        except ValueError:
            return redact(host)
        if address not in self._labels:
            self._labels[address] = f'[HOST_{len(self._labels) + 1:03d}]'
        return self._labels[address]
