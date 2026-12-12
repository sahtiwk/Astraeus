"""Build blinded review packets and aggregate two independent ratings."""
import argparse
import hashlib
import json
import random
from pathlib import Path

FIELDS = ('causal_correctness', 'evidence_support', 'abstention', 'next_checks')


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2), encoding='utf-8')


def packet(results, cases, public, key, seed):
    candidates = []
    for row in results['rows']:
        case = cases[row['id']]
        if not case['should_detect']:
            continue
        for mode, value in row['outputs'].items():
            candidates.append((mode, case, value))
    rng = random.Random(seed)
    rng.shuffle(candidates)
    entries, mapping = [], {}
    for index, (mode, case, value) in enumerate(candidates):
        blind_id = hashlib.sha256(f'{seed}:{index}'.encode()).hexdigest()[:12]
        mapping[blind_id] = mode
        report = value.get('report')
        if report:
            report = {k: v for k, v in report.items() if k != 'confidence'}
        entries.append(dict(id=blind_id, input_logs=case['logs'],
                            documented_outcome=case['expected_cause'],
                            should_abstain=case['should_abstain'], status=value['status'],
                            report=report, scores=dict.fromkeys(FIELDS), notes=''))
    if not entries:
        raise ValueError('No incident outputs to review')
    write_json(public, entries)
    write_json(key, mapping)


def aggregate(key, first, second, adjudicated=None):
    def ratings(rows):
        output = {row['id']: row['scores'] for row in rows}
        if set(output) != set(key) or len(rows) != len(key):
            raise ValueError('Review IDs must match the packet exactly')
        for values in output.values():
            if set(values) != set(FIELDS) or any(type(v) is not int or not 0 <= v <= 2 for v in values.values()):
                raise ValueError('Every rubric score must be an integer from 0 to 2')
        return output
    a, b = ratings(first), ratings(second)
    final = ratings(adjudicated) if adjudicated else None
    result = {}
    for mode in sorted(set(key.values())):
        ids = [item for item, value in key.items() if value == mode]
        total = len(ids) * len(FIELDS)
        agree = sum(a[item][field] == b[item][field] for item in ids for field in FIELDS)
        outcome = dict(reports=len(ids), exact_agreement=agree, ratings=total)
        if final is not None:
            outcome['score_totals'] = {field: sum(final[item][field] for item in ids) for field in FIELDS}
            outcome['maximum_per_field'] = 2 * len(ids)
        result[mode] = outcome
    return result


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest='command', required=True)
    prepare = commands.add_parser('packet')
    for name in ('results', 'cases', 'packet', 'key'):
        prepare.add_argument(name)
    prepare.add_argument('--seed', type=int, default=501)
    score = commands.add_parser('score')
    for name in ('key', 'first', 'second', 'output'):
        score.add_argument(name)
    score.add_argument('--adjudicated')
    args = parser.parse_args()
    if args.command == 'packet':
        rows = [json.loads(line) for line in Path(args.cases).read_text(encoding='utf-8').splitlines()]
        packet(read(args.results), {row['id']: row for row in rows}, args.packet, args.key, args.seed)
    else:
        write_json(args.output, aggregate(read(args.key), read(args.first), read(args.second),
                   read(args.adjudicated) if args.adjudicated else None))
