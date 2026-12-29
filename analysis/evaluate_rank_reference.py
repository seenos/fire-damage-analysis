"""Compare percentile references without modifying or retraining the deployed model design.

Run: python evaluate_rank_reference.py --repo PATH --source PATH --output PATH
Raw data and repository are only read. Output uses aggregate feature-profile labels
and rates, and does not include event-level rows or API keys.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
from scipy.sparse import csr_matrix
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.preprocessing import MultiLabelBinarizer


def percentile(logits, score):
    return float(100 * ((logits < score).mean() + .5 * (logits == score).mean()))


def ranks_for(logits, score, references):
    raw = {name: percentile(logits[mask], score) for name, mask in references.items()}
    return {name: round(value, 1) for name, value in raw.items()}, raw


def color_bin(rank):
    """Exact five-bin rule in web/app.js, including rank == 100."""
    return min(4, int(rank // 20)) + 1


def summarize(profiles, references, with_colors):
    out = {}
    for name in references:
        absolute = [round(abs(row['ranks'][name] - row['ranks']['all_train']), 1)
                    for row in profiles]
        worst = max(range(len(absolute)), key=absolute.__getitem__)
        out[name] = dict(max_abs_percentile_points=absolute[worst],
                         worst_profile=profiles[worst]['attrs'],
                         max_abs_unrounded_points=max(abs(row['unrounded_ranks'][name]-row['unrounded_ranks']['all_train']) for row in profiles),
                         all_train_rank=profiles[worst]['ranks']['all_train'],
                         rank=profiles[worst]['ranks'][name],
                         changed_displayed_rank_count=sum(x != 0 for x in absolute))
        if with_colors:
            out[name]['changed_color_bin_count'] = sum(
                color_bin(row['ranks'][name]) != color_bin(row['ranks']['all_train'])
                for row in profiles)
    return out


def evaluate_main(a, repo, source):
    a.DATA = source
    rows, cut = a.load()
    train = [r for r in rows if r[0] <= 2023]
    bags = [r[1] for r in train]
    freq = Counter(bags)
    keys = {b for b, n in freq.items() if len(b) == 4 and n >= 30}
    references = dict(all_train=np.ones(len(train), dtype=bool),
                      all_four_encoded=np.array([len(b) == 4 for b in bags]),
                      four_encoded_supported_30=np.array([b in keys for b in bags]))
    out = dict(reference_n={k: int(v.sum()) for k, v in references.items()},
               training_profiles=len(keys), target={}, damage_cut=cut,
               color_bin_note="Five map bins using min(4, floor(displayed_rank/20)) + 1.")
    ml = MultiLabelBinarizer()
    X = ml.fit_transform(bags).astype(np.int32)
    index = {x: i for i, x in enumerate(ml.classes_)}
    pairs = a.discover(bags)
    ia, ib = np.array([(index[u], index[v]) for u, v in pairs]).T
    Xp = np.c_[X, X[:, ia] * X[:, ib]]
    inds = {b: i for i, b in enumerate(bags) if b in keys}
    previous = json.loads((repo / 'results/profiles.json').read_text(encoding='utf-8'))
    previous = {tuple(x['items']): x for x in previous}
    assert set(previous) == keys, 'Published profile keys mismatch'
    for target in ('prop', 'cas'):
        labels = np.array([int(p >= cut if target == 'prop' else c > 0)
                           for _, _, p, c in train])
        x = Xp if target == 'prop' else X
        model = LogisticRegression(C=1., max_iter=500, tol=1e-6).fit(csr_matrix(x), labels)
        logits = np.round(model.decision_function(csr_matrix(x)), 9)
        records = []
        for k in sorted(keys):
            v = logits[inds[k]]
            ranks, raw_ranks = ranks_for(logits, v, references)
            if ranks['all_train'] != previous[k][target]['rank']:
                raise ValueError(f'Published rank not reproduced: {target} {k}')
            records.append(dict(attrs=list(k), train_n=freq[k], ranks=ranks, unrounded_ranks=raw_ranks,
                                color_bins={name: color_bin(v) for name, v in ranks.items()}))
        out['target'][target] = dict(model='pairs' if target == 'prop' else 'single',
                                     published_ranks_reproduced=len(records),
                                     differences=summarize(records, references, True),
                                     profiles=records)
    return out


def evaluate_supplement(a, s, repo, source):
    train, test = [], []
    for r in a.iter_nfds_rows(source):
        if r['FIRE_TYPE_NM'].strip() != '건축,구조물':
            continue
        y = a.parse_dt(r['RCPT_DT'].strip()).year
        row = (y, s.group(r), a.to_float(r['PRPT_DAM_AMT']), a.to_float(r['HNL_DAM_CNT']))
        (train if y <= 2023 else test).append(row)
    # Identical threshold to main, which itself uses all fire types in 2020–23.
    # Main has already verified the full raw CSV and produced its threshold.
    freq = Counter(r[1] for r in train)
    supported = {k for k, n in freq.items() if n >= 30 and all(k)}
    keys = {k for k in supported if k[0] in s.EXTRA_USES or k[1] in s.EXTRA_WALLS}
    references = dict(all_train=np.ones(len(train), dtype=bool),
                      all_three_encoded=np.array([all(r[1]) for r in train]),
                      expanded_supported_30=np.array([r[1] in supported for r in train]),
                      supplement_only_supported_30=np.array([r[1] in keys for r in train]))
    previous = json.loads((repo / 'results/supplement.json').read_text(encoding='utf-8'))
    cut = previous['cut']
    previous = {tuple(x['attrs']): x for x in previous['profiles']}
    assert set(previous) == keys, 'Published supplement profile keys mismatch (regenerate against reviewed code if changed)'
    out = dict(reference_n={k: int(v.sum()) for k, v in references.items()},
               supplement_profiles=len(keys), expanded_supported_profiles=len(supported),
               added_uses=sorted(s.EXTRA_USES), added_walls=sorted(s.EXTRA_WALLS), target={},
               reference_note="Supplement uses its own model's all_train score distribution; it is purple on the map, not a 5-color rank bin.")
    X = MultiLabelBinarizer().fit_transform([[f'{i}:{v}' for i, v in enumerate(k)]
                                           for _, k, _, _ in train])
    inds = {k: i for i, (_, k, _, _) in enumerate(train) if k in keys}
    test = [r for r in test if r[1] in keys]
    for target in ('prop', 'cas'):
        labels = np.array([int(p >= cut if target == 'prop' else c > 0)
                           for _, _, p, c in train])
        model = LogisticRegression(max_iter=500, tol=1e-6).fit(X, labels)
        logits = model.decision_function(X).round(9)
        records = []
        for k in sorted(keys):
            v = logits[inds[k]]
            ranks, raw_ranks = ranks_for(logits, v, references)
            if ranks['all_train'] != previous[k][target]['rank']:
                raise ValueError(f'Published supplement rank not reproduced: {target} {k}')
            records.append(dict(attrs=list(k), train_n=freq[k], ranks=ranks, unrounded_ranks=raw_ranks))
        by_key = {tuple(r['attrs']): r for r in records}
        truth = [p >= cut if target == 'prop' else c > 0 for _, _, p, c in test]
        aucs = {name: float(roc_auc_score(truth, [by_key[k]['ranks'][name] for _, k, _, _ in test]))
                for name in references}
        out['target'][target] = dict(published_ranks_reproduced=len(records),
                                     differences=summarize(records, references, False),
                                     displayed_rank_auc_n=len(test),
                                     displayed_rank_auc=aucs, profiles=records)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path, required=True)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--source-commit', default=None)
    args = parser.parse_args()
    repo, source, output = (x.resolve() for x in (args.repo, args.source, args.output))
    sys.path.insert(0, str(repo))
    from analysis import analyze as a, train_supplement as s
    source_sha256 = hashlib.sha256(source.read_bytes()).hexdigest()
    if source_sha256 != a.HASH:
        raise ValueError('Unexpected raw CSV checksum')
    results = dict(source_commit=args.source_commit, data_sha256=source_sha256,
                   reviewed_files_sha256={name: hashlib.sha256((repo / name).read_bytes()).hexdigest()
                                          for name in ('analysis/analyze.py','analysis/train_supplement.py','results/profiles.json','results/supplement.json')},
                   scope="Retrospective sensitivity of displayed ranks only; models, candidate and support rules unchanged.",
                   main=evaluate_main(a, repo, source))
    results['supplement'] = evaluate_supplement(a, s, repo, source)
    # Do not replace the project's actual profiles or model outputs.
    if output == repo / 'results/profiles.json' or output == repo / 'results/supplement.json':
        raise ValueError('Output cannot overwrite the reviewed published rank artifact')
    output.write_text(json.dumps(results, ensure_ascii=False, indent=2, allow_nan=False) + '\n',
                      encoding='utf-8', newline='\n')


if __name__ == '__main__':
    main()
