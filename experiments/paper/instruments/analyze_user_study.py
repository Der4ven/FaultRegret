"""Analyse the checklist user study. Input CSV columns: participant,excerpt,condition(with|without),found(semicolon
codes e.g. P1;P3),minutes,confidence. Answer key: answer_key.json {excerpt: [codes]}."""
import csv, json, sys
from scipy.stats import wilcoxon
rows = list(csv.DictReader(open(sys.argv[1] if len(sys.argv) > 1 else 'user_study_responses.csv')))
key = json.load(open('answer_key.json'))
per = {}
for r in rows:
    found = set(x for x in r['found'].split(';') if x); truth = set(key[r['excerpt']])
    rec = len(found & truth) / len(truth) if truth else 1.0
    pre = len(found & truth) / len(found) if found else 1.0
    per.setdefault(r['participant'], {}).setdefault(r['condition'], []).append((rec, pre, float(r['minutes'])))
w = [sum(x[0] for x in v['with']) / len(v['with']) for v in per.values()]
wo = [sum(x[0] for x in v['without']) / len(v['without']) for v in per.values()]
st = wilcoxon(w, wo)
print('mean recall with %.2f without %.2f; Wilcoxon W=%.1f p=%.3f n=%d' % (sum(w) / len(w), sum(wo) / len(wo), st.statistic, st.pvalue, len(w)))
