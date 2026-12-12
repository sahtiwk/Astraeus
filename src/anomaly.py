"""Deterministic severity-based detection with bounded incident groups."""
import hashlib
from datetime import datetime
from typing import Iterable
from src.schemas import AnomalyChunk, ParsedLogEvent

CRITICAL_KEYWORDS = ['timeout', 'failed', 'traceback', 'connection refused', 'nullpointerexception', 'oom', 'exception']


def detect_anomalies(events: Iterable[ParsedLogEvent], window_size: int = 50,
                     step_size: int = 25, score_threshold: int = 15,
                     source_id: str = '', max_gap_seconds: int = 60) -> list[AnomalyChunk]:
    # step_size remains for benchmark compatibility. Evidence is emitted once.
    if min(window_size, step_size, score_threshold, max_gap_seconds) <= 0:
        raise ValueError('Detection parameters must be positive')
    groups = {}
    chunks = []

    def finish(group):
        if not group:
            return
        is_access = group[0].log_format == "access"
        if is_access and len(group) < 3:
            return
        keywords = sorted({k for e in group for k in CRITICAL_KEYWORDS if k in e.message.lower()})
        critical = any(e.level in ('FATAL', 'CRITICAL') for e in group)
        errors = len(group) if is_access else sum(e.level == 'ERROR' for e in group)
        # INFO keywords do not trigger incidents. WARN requires a meaningful keyword.
        score = 15 * errors + 3 * (len(group) - errors) + 5 * len(keywords)
        if not critical and score < score_threshold:
            return
        severity = 'HIGH' if critical or errors >= 3 else 'MEDIUM' if errors else 'LOW'
        text = '\n'.join(' '.join(filter(None, (f'[{e.level}]', e.host, e.service, e.message)))
                         for e in group)
        identity = source_id + '\n' + '\n'.join(f'{e.record_id}:{e.timestamp}:{e.raw_line}' for e in group)
        chunks.append(AnomalyChunk(chunk_id=hashlib.sha256(identity.encode()).hexdigest(),
            start_ts=group[0].timestamp, end_ts=group[-1].timestamp, severity=severity,
            keywords=keywords, chunk_text=text, source_id=source_id,
            record_ids=[e.record_id for e in group if e.record_id],
            evidence_ranges=[(e.line_number, e.end_line or e.line_number) for e in group if e.line_number]))

    for event in events:
        is_access = event.log_format == 'access'
        if is_access and (event.http_status is None or event.http_status < 500 or event.parse_warning):
            continue
        if not is_access and event.level not in ('ERROR', 'FATAL', 'CRITICAL', 'WARN'):
            continue
        if event.level == 'WARN' and not any(k in event.message.lower() for k in CRITICAL_KEYWORDS):
            continue
        key = (is_access, event.host, event.service)
        group = groups.setdefault(key, [])
        if group:
            try:
                current = datetime.fromisoformat(event.timestamp)
                gap = (current - datetime.fromisoformat(group[-1].timestamp)).total_seconds()
                span = (current - datetime.fromisoformat(group[0].timestamp)).total_seconds()
            except ValueError:
                gap = span = max_gap_seconds + 1
            # Slide incomplete HTTP candidates instead of discarding recent 5xx
            # rows when the oldest row expires. Emit confirmed groups once.
            if (is_access and len(group) < 3 and 0 <= gap <= max_gap_seconds
                    and span > max_gap_seconds):
                group.pop(0)
            elif len(group) >= window_size or gap < 0 or gap > max_gap_seconds or span > max_gap_seconds:
                finish(group)
                group = groups[key] = []
        group.append(event)
    for group in groups.values():
        finish(group)
    order = {'HIGH': 0, 'MEDIUM': 1, 'LOW': 2}
    return sorted(chunks, key=lambda c: (order[c.severity], c.start_ts, c.chunk_id))
