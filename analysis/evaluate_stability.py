"""Rolling-origin retrospective test of the existing composite-rule design.

Every fold uses the same threshold/selection procedure (no new tuning), with
outcome-blind candidate generation from earlier building-fire records only.
All saved values are aggregate. The published pooled results are not changed.
"""
from collections import Counter, defaultdict
import hashlib
import json
import math

from analysis.analyze import (
    DATA, HASH, iter_nfds_rows, parse_dt, to_float, build_pre_fire_basket,
    p95_threshold, discover, compare,
)
from project_paths import RESULTS

TRAIN_ENDS = (2021, 2022, 2023, 2024)
FIRST_YEAR = 2020
FIELDS = ('장소대:', '장소중:', '구조(기둥벽):', '건물규모:')


def read_source():
    if hashlib.sha256(DATA.read_bytes()).hexdigest() != HASH:
        raise ValueError('원본 데이터 해시 불일치')
    all_props = defaultdict(list)
    rows = []
    for r in iter_nfds_rows(DATA):
        year = parse_dt(r['RCPT_DT'].strip()).year
        prop, cas = to_float(r['PRPT_DAM_AMT']), to_float(r['HNL_DAM_CNT'])
        if prop is None or cas is None or not (math.isfinite(prop) and math.isfinite(cas)):
            raise ValueError('피해값 결측 또는 비유한값')
        if year not in range(FIRST_YEAR, TRAIN_ENDS[-1] + 2):
            raise ValueError('Unexpected year')
        all_props[year].append(prop)
        if r['FIRE_TYPE_NM'].strip() != '건축,구조물':
            continue
        bag = tuple(sorted(i for i in build_pre_fire_basket(r) if i.startswith(FIELDS)))
        rows.append((year, bag, prop, cas))
    if (sum(map(len, all_props.values())), len(rows)) != (230071, 148338):
        raise ValueError('표본 불일치')
    return rows, all_props


def measure(counts, a, b, total):
    stat = compare(counts, a, b)
    groups = stat['groups']
    return {
        **stat,
        'rates': [h / n if n else None for n, h in groups],
        # Coverage refers to the three actual comparison groups; "neither"
        # and unknown constituent fields do not enter the tests.
        'comparison_coverage': sum(n for n, _ in groups) / total,
        'joint_support': groups[0][0] / total,
    }


def run_fold(rows, all_props, train_end):
    train = [(bag, p, c) for y, bag, p, c in rows if FIRST_YEAR <= y <= train_end]
    test = [(bag, p, c) for y, bag, p, c in rows if y == train_end + 1]
    past_amounts = [p for y, amounts in all_props.items()
                    if FIRST_YEAR <= y <= train_end for p in amounts]
    if not train or not test or not past_amounts:
        raise ValueError('Empty fold')
    cut = p95_threshold(past_amounts)
    pairs = discover([bag for bag, _, _ in train])
    alpha = .05 / (2 * len(pairs)) if pairs else None
    fold = {
        'train_years': list(range(FIRST_YEAR, train_end + 1)),
        'test_year': train_end + 1,
        'train_building_fires': len(train),
        'test_building_fires': len(test),
        'train_all_fires': len(past_amounts),
        'test_all_fires': len(all_props[train_end + 1]),
        'property_threshold_thousand_krw': cut,
        'min_support_count': math.ceil(len(train) * .005),
        'candidate_count': len(pairs),
        'alpha_per_pair_target': alpha,
        'targets': {},
    }
    for target in ('prop', 'cas'):
        def counts(part):
            return Counter((bag, p >= cut if target == 'prop' else c > 0)
                           for bag, p, c in part)
        tr, te = counts(train), counts(test)
        rules = []
        for a, b in pairs:
            left, right = measure(tr, a, b, len(train)), measure(te, a, b, len(test))
            selected = left['p'] < alpha
            positive = right['gap'] is not None and right['gap'] > 0
            replicated = selected and right['p'] < alpha
            rules.append({'a': a, 'b': b, 'selected': selected,
                          'next_year_positive': positive,
                          'replicated': replicated, 'train': left, 'test': right})
        rules.sort(key=lambda r: (not r['selected'], r['train']['p'], r['a'], r['b']))
        chosen = [r for r in rules if r['selected']]
        fold['targets'][target] = {
            'train_events': sum(n for (_, y), n in tr.items() if y),
            'test_events': sum(n for (_, y), n in te.items() if y),
            'selected': len(chosen),
            'replicated': sum(r['replicated'] for r in chosen),
            'positive_among_selected': sum(r['next_year_positive'] for r in chosen),
            'undefined_among_selected': sum(r['test']['gap'] is None for r in chosen),
            'retention_rate': (sum(r['replicated'] for r in chosen) / len(chosen)
                               if chosen else None),
            'rules': rules,
        }
    return fold


def across_folds(folds, target):
    # A rule can be absent from the candidate list, tested but not selected,
    # or selected and then fail the one-year replication check. Distinguish.
    pairs = sorted({(r['a'], r['b']) for f in folds
                    for r in f['targets'][target]['rules'] if r['selected']})
    history = []
    for a, b in pairs:
        states = []
        for f in folds:
            record = next((r for r in f['targets'][target]['rules']
                           if (r['a'], r['b']) == (a, b)), None)
            if record is None:
                state = 'not_candidate'
            elif not record['selected']:
                state = 'not_selected'
            elif record['replicated']:
                state = 'replicated'
            else:
                state = 'failed_replication'
            states.append({'test_year': f['test_year'], 'state': state})
        history.append({'a': a, 'b': b, 'states': states,
                        'selected_folds': sum(x['state'] in ('replicated', 'failed_replication')
                                              for x in states),
                        'replicated_folds': sum(x['state'] == 'replicated' for x in states)})
    return history


def main():
    rows, amounts = read_source()
    folds = [run_fold(rows, amounts, end) for end in TRAIN_ENDS]
    output = {
        'scope': 'retrospective rolling-origin sensitivity; 2022–25 already observed; no prospective or independent confirmation',
        'source_sha256': HASH,
        'protocol': {
            'train_start': FIRST_YEAR, 'train_ends': list(TRAIN_ENDS),
            'test': 'following single calendar year',
            'candidate_generation': 'existing outcome-blind valid-composite PCY, training support >= 0.5%',
            'property_target': '95th percentile across all fires in each training period, inclusive',
            'casualty_target': 'human casualty count > 0',
            'pair_test': 'both constituent-only groups, max one-sided Fisher p-value; unknown excluded',
            'selection_and_replication': 'strict p < .05 / (2 * training candidate count) in both train and following year',
            'direction_check': 'both raw risk differences positive in next year; separate from significance',
        },
        'folds': folds,
        'history': {target: across_folds(folds, target) for target in ('prop', 'cas')},
    }
    for fold in folds:
        print(f"{fold['train_years'][0]}–{fold['train_years'][-1]} => {fold['test_year']}: "
              f"{fold['train_building_fires']} / {fold['test_building_fires']}; "
              f"cut {fold['property_threshold_thousand_krw']}; {fold['candidate_count']} pairs")
        for t, v in fold['targets'].items():
            print(t, *(v[x] for x in ['selected', 'positive_among_selected', 'replicated']))
    (RESULTS / 'stability-evaluation.json').write_text(
        json.dumps(output, ensure_ascii=False, separators=(',', ':'), allow_nan=False) + '\n',
        newline='\n',encoding='utf8')


if __name__ == '__main__':
    from project_paths import utf8_stdout
    utf8_stdout()
    main()
