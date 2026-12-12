"""Generate a controlled review corpus with held-out workload groups."""
import json
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

from evaluation.generate_cases import TERMS, exercise

GROUPS = {
    'python-config': ('missing_config', 'invalid_config', 'healthy', 'unresolved'),
    'sqlite-writer': ('database_locked', 'unique_violation', 'healthy', 'unresolved'),
    'web-access': ('connection_refused', 'healthy', 'unresolved', 'pool_exhausted'),
    'pino-service': ('pool_exhausted', 'connection_refused', 'healthy', 'unresolved'),
    'syslog-worker': ('missing_file', 'invalid_config', 'healthy', 'unresolved'),
}
SPLITS = {
    'python-config': 'train', 'sqlite-writer': 'train', 'web-access': 'validation',
    'pino-service': 'test', 'syslog-worker': 'test',
}


def render(group, family, stamp, message):
    healthy = family == 'healthy'
    if group == 'web-access':
        status = 200 if healthy else 503
        # Access logs show the response pattern. The cause requires other telemetry.
        return '\n'.join(
            f'192.0.2.10 - - [{stamp:%d}/Jan/{stamp:%Y}:{stamp:%H:%M}:{second:02d} +0000] "GET /health HTTP/1.1" {status} 10'
            for second in range(3)
        )
    if group == 'syslog-worker':
        priority = 14 if healthy else 11
        return f'<{priority}>1 {stamp.isoformat()}Z example worker - event - {message}'
    if group == 'pino-service':
        millis = int((stamp - datetime(1970, 1, 1)).total_seconds() * 1000)
        return json.dumps(dict(time=millis, level=30 if healthy else 50,
                               name=group, msg='Request result', err={'message': message}))
    return json.dumps(dict(asctime=stamp.isoformat()+'Z', levelno=20 if healthy else 40,
                           name=group, message=message))


def generate(path):
    rows = []
    for group, families in GROUPS.items():
        for index, family in enumerate(families * 3):
            with tempfile.TemporaryDirectory() as directory:
                message, cause, method = exercise(family, index, Path(directory))
            stamp = datetime(2026, 1, 1) + timedelta(days=index)
            abstain = family == 'unresolved' or (group == 'web-access' and family != 'healthy')
            rows.append(dict(
                id=f'{group}-{index:02d}', family=family, application=group, split=SPLITS[group],
                logs=render(group, family, stamp, message), should_detect=family != 'healthy',
                should_abstain=abstain, expected_cause=cause, expected_terms=TERMS[family],
                provenance={'method': method, 'source': 'controlled workload; rendered log format'},
            ))
    Path(path).write_text(''.join(json.dumps(row)+'\n' for row in rows), encoding='utf-8')
    return rows


if __name__ == '__main__':
    generate(Path(__file__).with_name('review_cases.jsonl'))
