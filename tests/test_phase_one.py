import json
import tomllib
import zipfile
from pathlib import Path

import pytest

from scripts.package_release import archive_name, build
from src.pipeline import ingest
from src.privacy import redact
from tests.benchmark_retrieval import validate_fixture
from tests.generate_mock_data import generate_mock_logs


def access(seconds):
    return ingest('\n'.join(
        f'host - - [01/Jan/2026:00:{s//60:02}:{s%60:02} +0000] "GET / HTTP/1.1" 503 10'
        for s in seconds).encode())['anomalies']


def test_window_keeps_unexpired_errors():
    chunks = access([0, 50, 61, 62])
    assert len(chunks) == 1
    assert chunks[0].evidence_ranges == [(2, 2), (3, 3), (4, 4)]
    assert len(access([0, 10, 60])) == 1
    assert not access([0, 10, 61])
    assert len(access([0, 1, 2, 3, 100, 101, 102])) == 2


def test_distinct_ip_hosts_stay_separate():
    hosts = ['192.0.2.1', '192.0.2.2', '192.0.2.1', '2001:db8::1', '2001:db8:0:0:0:0:0:1']
    data = '\n'.join(f'<11>1 2026-01-01T00:00:00Z {h} api - event - failed' for h in hosts)
    state = ingest(data.encode())
    assert [e['host'] for e in state['preview']] == [
        '[HOST_001]', '[HOST_002]', '[HOST_001]', '[HOST_003]', '[HOST_003]']
    assert sorted(len(c.record_ids) for c in state['anomalies']) == [1, 2, 2]
    assert all('[HOST_' in c.chunk_text for c in state['anomalies'])
    assert all(host not in str(state) for host in hosts)


@pytest.mark.parametrize('value', [
    'password="demo value"', "password='demo value'", r'password="demo \"value\""',
    'password="unterminated value', 'access_token=example', 'refresh-token=example',
    'client_secret=example', '2001:db8::1', '::1', '4111111111111111',
    '4111-1111-1111-1111', '4111 1111 1111 1111',
])
def test_sensitive_values(value):
    masked = redact(value)
    assert masked != value
    assert all(s not in masked for s in ['demo', 'value', 'example', '1111', 'db8'])
    assert redact(masked) == masked


def test_keep_timestamps_and_hide_nested_credentials():
    stamp = '2026-12-12T14:32:10Z'
    assert redact(stamp) == stamp
    row = dict(timestamp=stamp, level='ERROR', event='failed', extra={'password': 'private phrase'})
    state = ingest(json.dumps(row).encode())
    assert 'private' not in str(state) and 'phrase' not in str(state)
    assert 'failed' in state['anomalies'][0].chunk_text


def test_missing_json_body_and_error_only():
    row = dict(created=1700000000, levelno=40, message=None)
    missing = ingest(json.dumps(row).encode())
    assert missing['counts']['warnings'] == 1
    assert '[Missing JSON message]' in missing['anomalies'][0].chunk_text
    for key, value in [('body', 'failure'), ('msg', 'failure'), ('err', {'message': 'failure'})]:
        state = ingest(json.dumps(row | {key: value}).encode())
        assert state['preview'][0]['message'] == 'failure'
        assert state['counts']['warnings'] == 0


def test_fixture_rejects_stale_or_missing_labels(tmp_path):
    path = tmp_path / 'sample.log'
    truth = generate_mock_logs(path, num_lines=40, anomaly_frequency=10)
    assert len(validate_fixture(path.read_text(), truth)) == 20
    with pytest.raises(ValueError, match='Missing'):
        validate_fixture(path.read_text(), truth[:-1])
    truth[1]['start_line'] -= 4
    with pytest.raises(ValueError, match='Stale'):
        validate_fixture(path.read_text(), truth)


def test_release_name_and_manifest(tmp_path):
    root = Path(__file__).resolve().parents[1]
    version = tomllib.loads((root / 'pyproject.toml').read_text())['project']['version']
    locked = tomllib.loads((root / 'uv.lock').read_text(encoding='utf8'))['package']
    assert next(p['version'] for p in locked if p['name'] == 'astraeus-local') == version
    assert archive_name() == f'astraeus-{version}-windows-x64.zip'
    assert '0.3.0' not in archive_name()
    with zipfile.ZipFile(build(tmp_path / archive_name())) as archive:
        manifest = json.loads(archive.read('astraeus/RELEASE_MANIFEST.json'))
        assert 'tests/test_phase_one.py' in manifest
        assert {n for n in manifest if n.endswith('.log')} == {
            'data/samples/app_error.log', 'data/samples/nginx_500.log', 'data/samples/db_timeout.log'}
        assert '.env' not in manifest


@pytest.mark.parametrize('message', [
    'password="private phrase"', {'password': 'private phrase'}, 'access_token=private',
])
def test_json_preview_decodes_escaped_credentials(message):
    data = json.dumps(dict(time=1700000000000, level=50, msg=message,
                           extra={'access_token': ['private phrase']}))
    state = ingest(data.encode())
    assert 'private' not in str(state) and 'phrase' not in str(state)
    assert json.loads(state['preview'][0]['raw_line'])['time'] == 1700000000000
