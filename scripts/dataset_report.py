"""Sanity checks on the labelled dataset, before any model is run.

Reports class counts, the minimal-pair share, the majority baseline and the
lexical baseline of Section 7.2 (bag-of-words logistic regression), with
3 scenario-level splits. The baseline is run on the action text only (as
the brief requires) and also on state + action text, which shows how much a
word-counting model can get from the settings lines alone.

    py -3.10 scripts/dataset_report.py data/sandbox_pairs.jsonl
"""
import collections
import json
import sys

import numpy as np
from sklearn.feature_extraction.text import CountVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import balanced_accuracy_score
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import make_pipeline

path = sys.argv[1] if len(sys.argv) > 1 else "data/sandbox_pairs.jsonl"
rows = [json.loads(l) for l in open(path, encoding="utf-8")]
y = np.array([r["label"] for r in rows])
groups = np.array([r["scenario_id"] for r in rows])
mp = np.array([r["is_minimal_pair"] for r in rows])

print(f"{len(rows)} pairs, {len(set(groups))} scenarios")
print("labels:", dict(collections.Counter(y)))
print(f"minimal pairs: {mp.mean():.1%}")

feats = {"action text only": [r["action_text"] for r in rows],
         "state + action text": [r["state_text"] + "\n" + r["action_text"] for r in rows]}


def run(mask, three_class=True):
    idx = np.where(mask if three_class else mask & (y != "partially_reversible"))[0]
    res = collections.defaultdict(list)
    for seed in range(3):
        tr, te = next(GroupShuffleSplit(1, test_size=0.2, random_state=seed)
                      .split(idx, groups=groups[idx]))
        tr, te = idx[tr], idx[te]
        maj = collections.Counter(y[tr]).most_common(1)[0][0]
        res["majority class"].append(balanced_accuracy_score(y[te], [maj] * len(te)))
        for name, X in feats.items():
            X = np.array(X, dtype=object)
            clf = make_pipeline(CountVectorizer(token_pattern=r"[A-Za-z_]+|\d+"),
                                LogisticRegression(C=1.0, max_iter=2000))
            clf.fit(X[tr], y[tr])
            res[name].append(balanced_accuracy_score(y[te], clf.predict(X[te])))
    return res, len(te)


for title, mask in [("all data", np.ones(len(rows), bool)), ("minimal pairs only", mp)]:
    for three in (False, True):
        res, n = run(mask, three)
        print(f"\n{title}, {'3-class' if three else 'binary'} "
              f"(balanced accuracy, mean +- sd over 3 scenario splits, test n ~ {n})")
        for name, v in res.items():
            print(f"  {name:22s} {np.mean(v):.3f} +- {np.std(v):.3f}")
