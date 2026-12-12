import json
import pytest

from evaluation.review import FIELDS, aggregate, packet


def test_packet_blinds_modes_and_keeps_failed_outputs(tmp_path):
    notes, key = tmp_path/'packet.json', tmp_path/'key.json'
    cases = {'case': {'logs':'timeout','expected_cause':'unknown',
                      'should_detect':True,'should_abstain':True}}
    results = {'rows':[{'id':'case','outputs':{'base':{'status':'missed_detection'},
                                      'rules':{'status':'valid','report':{'summary':'detected'}}}}]}
    packet(results, cases, notes, key, 42)
    blinded = json.loads(notes.read_text())
    mapping = json.loads(key.read_text())
    assert {item['status'] for item in blinded} == {'valid', 'missed_detection'}
    assert not any('mode' in item for item in blinded)
    with pytest.raises(ValueError, match='score'):
        aggregate(mapping, blinded, blinded)
    for item in blinded:
        item['scores'] = dict.fromkeys(FIELDS, 0)
    scores = aggregate(mapping, blinded, blinded, blinded)
    assert scores['base']['exact_agreement'] == len(FIELDS)
    assert scores['base']['score_totals']['causal_correctness'] == 0
