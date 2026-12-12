"""Format recognition and field extraction for common production log layouts."""
import json
import re
from src.privacy import redact_json_record
from datetime import datetime, timezone

ACCESS = re.compile(
    r'^\S+ \S+ \S+ \[(?P<time>[^\]]+)\] "(?P<request>[^"]*)" '
    r'(?P<status>[1-5][0-9]{2}) (?:\d+|-)(?: "[^"]*" "[^"]*")?$'
)
SYSLOG = re.compile(
    r'^<(?P<priority>\d{1,3})>1 (?P<time>\S+) (?P<host>\S+) (?P<app>\S+) '
    r'\S+ \S+ (?P<body>.*)$'
)
# Structured-data values can contain escaped quotes and closing brackets.
STRUCTURED_DATA = re.compile(r'(?:\[(?:\\.|[^\]\\])*\])+')
MONTHS = {name: i for i, name in enumerate(
    'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split(), 1
)}
ACCESS_TIME = re.compile(r'(\d{2})/([A-Za-z]{3})/(\d{4}):(\d\d:\d\d:\d\d) ([+-]\d{4})')


def access_timestamp(value):
    match = ACCESS_TIME.fullmatch(value)
    if not match or match[2] not in MONTHS:
        raise ValueError('Invalid access-log timestamp')
    day, month, year, clock, offset = match.groups()
    return f'{year}-{MONTHS[month]:02d}-{day}T{clock}{offset}'


def syslog_message(body):
    if body == '-' or body.startswith('- '):
        return body[2:]
    match = STRUCTURED_DATA.match(body)
    if not match or body[match.end():match.end()+1] not in ('', ' '):
        raise ValueError('Invalid syslog structured data')
    return body[match.end()+1:]


def json_fields(obj):
    pino = (isinstance(obj.get('level'), int) and not isinstance(obj['level'], bool)
            and ('time' in obj or 'pid' in obj or 'hostname' in obj))
    stamp = obj.get('timestamp', obj.get('time', obj.get('asctime', obj.get('created'))))
    if isinstance(stamp, (float, int)) and not isinstance(stamp, bool):
        stamp = datetime.fromtimestamp(stamp / (1000 if pino else 1), timezone.utc).isoformat()
    level = obj.get('level', obj.get('severity', obj.get('levelname', obj.get('levelno', 'UNKNOWN'))))
    if isinstance(level, int) and not isinstance(level, bool):
        mapping = {10:'TRACE',20:'DEBUG',30:'INFO',40:'WARN',50:'ERROR',60:'FATAL'} if pino else {
            10:'DEBUG',20:'INFO',30:'WARN',40:'ERROR',50:'CRITICAL'
        }
        level = mapping.get(level, 'UNKNOWN')
    service = obj.get('service', obj.get('service_name', obj.get('name', '')))
    message = next((obj[key] for key in ('message', 'msg', 'event', 'body')
                    if obj.get(key) is not None and str(obj[key]).strip()), '')
    if isinstance(message, (dict, list)):
        message = redact_json_record(json.dumps(message))
    else:
        message = str(message)
    error = obj.get('err', obj.get('error', obj.get('exc_text')))
    if isinstance(error, dict):
        error = error.get('stack') or error.get('message')
    if isinstance(error, str) and error and error != message:
        message = f'{message}\n{error}' if message else error
    if isinstance(service, (dict, list)):
        service = ''
    return stamp, str(level).upper(), str(service or ''), str(message)
