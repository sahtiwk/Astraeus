from pathlib import Path

import pytest
from src.parser import iter_log_events
from src.pipeline import ingest, ingest_folder

ACCESS = '192.0.2.8 - - [08/Nov/2026:14:20:{:02d} +0530] "GET /health HTTP/1.1" {} 1'
SYSLOG = '<11>1 2026-11-08T08:50:00Z example worker - MSG [meta key="x"] failure'
PINO = '{"time":1700000000000,"level":50,"name":"api","msg":"error","err":{"stack":"example trace"}}'
PYTHON = '{"created":1700000000,"levelno":40,"name":"app","message":"failure"}'


def test_mixed_import_and_source_mapping():
    logs = '\n'.join([PINO, PYTHON, SYSLOG, 'unrecognized'])
    state = ingest(logs.encode(), filename='mixed.log')
    assert state['formats'] == {'jsonl': 2, 'syslog': 1, 'unknown': 1}
    assert state['counts']['parsed'] == 3
    assert state['counts']['unparsed'] == 1
    assert state['preview'][0]['timestamp'] == state['preview'][1]['timestamp']
    assert 'example trace' in state['preview'][0]['message']
    assert state['preview'][2]['syslog_priority'] == 11
    assert state['preview'][2]['host'] == 'example'
    assert sorted(c.evidence_ranges[0] for c in state['anomalies']) == [(1,1),(2,2),(3,3)]


def test_access_rule_requires_three_server_errors():
    ignored = [ACCESS.format(0, 500), ACCESS.format(1, 503), ACCESS.format(2, 404)]
    assert not ingest('\n'.join(ignored).encode())['anomalies']
    rows = ignored + [ACCESS.format(3, 502) + ' "-" "test-agent"']
    result = ingest('\n'.join(rows).encode())
    assert result['preview'][0]['http_status'] == 500
    assert result['preview'][0]['timestamp'] == '2026-11-08 08:50:00'
    assert result['anomalies'][0].evidence_ranges == [(1,1),(2,2),(4,4)]


def test_folder_keeps_valid_files_and_reports_bad_file(tmp_path):
    (tmp_path/'valid.log').write_text(SYSLOG)
    (tmp_path/'empty.log').touch()
    (tmp_path/'invalid.log').write_bytes(b'\xff\xfe\x01')
    result = ingest_folder(tmp_path, format_hint='syslog')
    assert result['counts']['parsed'] == 1
    assert len(result['rejected']) == 2
    assert list(result['sources'].values()) == ['valid.log']
    assert ingest(SYSLOG.encode(), format_hint='access')['counts']['unparsed'] == 1


def test_oversized_multiline_is_rejected_during_parsing():
    with pytest.raises(ValueError, match='multiline'):
        list(iter_log_events(['2026-01-01 00:00:00 ERROR failure', ' ' + 'x'*65520]))
