"""Conservative streaming parser. Ambiguous plain messages are preserved."""
import hashlib
import io
import json
import re
from datetime import datetime, timezone
from typing import Iterable, Iterator
from src.schemas import ParsedLogEvent
from src.log_formats import ACCESS, SYSLOG, access_timestamp, json_fields, syslog_message

FORMATS = ("auto", "jsonl", "access", "syslog", "hdfs", "iso")
MAX_RECORD_CHARS = 65536

LEVELS = r"INFO|WARNING|WARN|ERROR|FATAL|DEBUG|TRACE|CRITICAL"
ISO = re.compile(
    rf"^(?:\[?(?P<before>{LEVELS})\]?\s+)?"
    r"(?P<ts>\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(?:[.,]\d+)?(?:Z|[+-]\d{2}:?\d{2})?)\s+"
    rf"(?:\[?(?P<after>{LEVELS})\]?\s+)?(?P<body>.*)$", re.I)
HDFS = re.compile(rf"^(?P<ts>\d{{6}} \d{{6}})\s+\d+\s+(?P<level>{LEVELS})\s+(?P<service>\S+):\s*(?P<body>.*)$", re.I)
CONTINUATION = re.compile(r'^\s+|^Traceback \(|^Caused by:|^During handling|^[\w.]+(?:Error|Exception):|^\.{3} \d+ more')


def normalize_timestamp(value: str) -> str:
    dt = datetime.fromisoformat(value.replace('Z', '+00:00').replace(',', '.'))
    if dt.tzinfo:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt.isoformat(sep=' ')


def _parse(line: str, number: int, source_id: str, format_hint: str) -> ParsedLogEvent:
    timestamp, level, service, message, warning = 'UNKNOWN', 'UNKNOWN', '', line, ''
    kind, host, status, priority = 'unknown', '', None, None
    try:
        if format_hint in ('auto', 'jsonl') and line.lstrip().startswith('{'):
            kind = 'jsonl'
            obj = json.loads(line)
            stamp, level, service, message = json_fields(obj)
            timestamp = normalize_timestamp(str(stamp))
            if not message.strip():
                message = '[Missing JSON message]'
                warning = 'Missing JSON message or error detail'
        elif format_hint in ('auto', 'access') and (match := ACCESS.fullmatch(line)):
            kind = 'access'
            timestamp = normalize_timestamp(access_timestamp(match['time']))
            status = int(match['status'])
            service, level = 'http-access', 'INFO'
            message = f"HTTP {status} {match['request']}"
        elif format_hint in ('auto', 'syslog') and (match := SYSLOG.fullmatch(line)):
            kind = 'syslog'
            priority = int(match['priority'])
            if priority > 191:
                raise ValueError('Invalid syslog priority')
            stamp = match['time']
            if not re.search(r'(?:Z|[+-]\d{2}:\d{2})$', stamp):
                raise ValueError('Syslog timestamp requires a timezone')
            timestamp = normalize_timestamp(stamp)
            level = ('FATAL','CRITICAL','CRITICAL','ERROR','WARN','INFO','INFO','DEBUG')[priority % 8]
            host = '' if match['host'] == '-' else match['host']
            service = '' if match['app'] == '-' else match['app']
            message = syslog_message(match['body'])
        elif format_hint in ("auto", "hdfs") and (match := HDFS.match(line)):
            kind = "hdfs"
            timestamp = datetime.strptime(match['ts'], '%y%m%d %H%M%S').isoformat(sep=' ')
            level, service, message = match['level'].upper(), match['service'], match['body']
        elif format_hint in ("auto", "iso") and (match := ISO.match(line)):
            kind = "iso"
            timestamp = normalize_timestamp(match['ts'])
            level = (match['after'] or match['before'] or 'UNKNOWN').upper()
            message = match['body']
            # Only explicit service syntax is consumed; a bare first word is ambiguous.
            service_match = re.match(r'^(?:\[(?P<bracket>[^\]]+)\]|(?P<colon>[\w.$-]+):|(?P<named>[\w.$]+[-_][\w.$-]+))\s+(?P<msg>.*)$', message)
            if service_match:
                service = service_match['bracket'] or service_match['colon'] or service_match['named']
                message = service_match['msg']
        else:
            warning = 'Unsupported record format'
        if level == 'WARNING':
            level = 'WARN'
        if level not in LEVELS.split('|'):
            level = 'UNKNOWN'
            warning = warning or 'Missing or unsupported severity'
    except (ValueError, TypeError, OverflowError, OSError, RecursionError):
        timestamp, level, service, message = 'UNKNOWN', 'UNKNOWN', '', line
        warning = 'Invalid JSON or timestamp' if kind in ('jsonl','iso','hdfs') else 'Invalid log record'
    rid = hashlib.sha256(f'{source_id}:{number}:{line}'.encode()).hexdigest()[:20]
    return ParsedLogEvent(timestamp=timestamp, level=level, service=service,
        message=message, raw_line=line, record_id=rid, line_number=number, parse_warning=warning, log_format=kind,
        host=host, http_status=status, syslog_priority=priority, end_line=number)


def iter_log_events(lines: Iterable[str], source_id: str = '', format_hint: str = 'auto') -> Iterator[ParsedLogEvent]:
    if format_hint not in FORMATS:
        raise ValueError("Unsupported format override")
    pending = None
    for number, raw in enumerate(lines, 1):
        line = raw.rstrip('\r\n')
        if not line.strip():
            continue
        if len(line) > MAX_RECORD_CHARS:
            raise ValueError("A log record exceeds 64 KB; split or trim oversized records")
        event = _parse(line, number, source_id, format_hint)
        if pending is not None and event.parse_warning == 'Unsupported record format' and CONTINUATION.match(line):
            if max(len(pending.message), len(pending.raw_line)) + len(line) + 1 > MAX_RECORD_CHARS:
                raise ValueError('A multiline log record exceeds 64 KB')
            pending.end_line = number
            pending.message += '\n' + line
            pending.raw_line += '\n' + line
        else:
            if pending is not None:
                yield pending
            pending = event
    if pending is not None:
        yield pending


def parse_log_text(raw_text: str, source_id: str = '') -> list[ParsedLogEvent]:
    return list(iter_log_events(io.StringIO(raw_text), source_id))
