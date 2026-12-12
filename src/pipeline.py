"""Bounded ingestion shared by the UI and tests."""
import hashlib
import io
from collections import Counter
from pathlib import Path
from src.parser import iter_log_events
from src.anomaly import detect_anomalies
from src.privacy import HostAliases, redact, redact_json_record

MAX_BYTES = 50 * 1024 * 1024
MAX_EVENTS = 500000


def decode_bytes(data: bytes) -> str:
    if not data or len(data) > MAX_BYTES:
        raise ValueError('Choose a nonempty file no larger than 50 MB')
    if data.startswith((b'\xff\xfe', b'\xfe\xff')):
        return data.decode('utf-16')
    try:
        return data.decode('utf-8-sig')
    except UnicodeDecodeError:
        return data.decode('latin-1')


def ingest(data: bytes, *, format_hint="auto", filename="", max_events=MAX_EVENTS):
    source_id=hashlib.sha256(data).hexdigest()
    text=decode_bytes(data)
    preview=[]
    warnings=[]
    counts={'events':0, 'warnings':0, 'parsed':0, 'unparsed':0}
    formats = Counter()
    aliases = HostAliases()
    def events():
        for event in iter_log_events(io.StringIO(text),source_id,format_hint):
            counts['events'] += 1
            if counts['events'] > max_events:
                raise ValueError('File exceeds 500,000 events; split it before importing')
            if len(event.message) > 65536:
                raise ValueError('A log record exceeds 64 KB; split or trim oversized records')
            parsed = event.timestamp != 'UNKNOWN'
            counts['parsed' if parsed else 'unparsed'] += 1
            formats[event.log_format] += 1
            event.host = aliases.label(event.host)
            event.service = redact(event.service)
            if event.parse_warning:
                counts['warnings'] += 1
                if len(warnings)<20:
                    warnings.append(f'Line {event.line_number}: {event.parse_warning}')
            event.message=redact(event.message)
            event.raw_line = (redact_json_record(event.raw_line) if event.log_format == 'jsonl'
                              else redact(event.raw_line))
            if len(preview)<50:
                preview.append(event.model_dump())
            yield event
    chunks=detect_anomalies(events(),source_id=source_id)
    return dict(source_id=source_id, preview=preview, warnings=warnings,
                counts=counts, anomalies=chunks, formats=dict(formats),
                sources={source_id: redact(filename)} if filename else {}, rejected=[])


def ingest_folder(folder, *, format_hint="auto"):
    if not str(folder).strip():
        raise ValueError('Enter a local folder path')
    root = Path(folder).expanduser().resolve()
    if not root.is_dir():
        raise ValueError('Choose an existing local folder')
    paths = []
    for path in root.rglob('*'):
        if path.suffix.lower() in ('.log', '.txt', '.jsonl', '.json', '.syslog') and path.is_file():
            paths.append(path)
            if len(paths) > 50:
                raise ValueError('Folder import supports up to 50 files and 50 MB total')
    if not paths:
        raise ValueError('No supported log files found')
    result = dict(source_ids=[], preview=[], warnings=[], rejected=[], anomalies=[], sources={},
                  counts=dict(events=0, warnings=0, parsed=0, unparsed=0))
    formats = Counter()
    consumed = 0
    for path in sorted(paths):
        name = redact(path.relative_to(root).as_posix())
        try:
            if not path.resolve().is_relative_to(root):
                raise ValueError('File points outside the selected folder')
            remaining = MAX_BYTES - consumed
            if path.stat().st_size > remaining:
                raise ValueError('File exceeds remaining folder byte budget')
            with path.open('rb') as stream:
                content = stream.read(remaining + 1)
            if len(content) > remaining:
                consumed = MAX_BYTES
                raise ValueError('File exceeds remaining folder byte budget')
            consumed += len(content)
            if hashlib.sha256(content).hexdigest() in result['sources']:
                continue
            data = ingest(content, format_hint=format_hint, filename=name,
                          max_events=MAX_EVENTS - result['counts']['events'])
        except (OSError, ValueError) as exc:
            reason = str(exc) if isinstance(exc, ValueError) else 'Cannot read file'
            result['rejected'].append(f'{name}: {reason}')
            continue
        result['source_ids'].append(data['source_id'])
        result['sources'].update(data['sources'])
        for key, count in data['counts'].items():
            result['counts'][key] += count
        formats.update(data['formats'])
        result['preview'].extend(data['preview'][:50-len(result['preview'])])
        result['warnings'].extend([f'{name}: {warning}' for warning in data['warnings']][:20-len(result['warnings'])])
        result['anomalies'].extend(data['anomalies'])
    result['formats'] = dict(formats)
    result['source_id'] = hashlib.sha256(''.join(result['source_ids']).encode()).hexdigest()
    return result
