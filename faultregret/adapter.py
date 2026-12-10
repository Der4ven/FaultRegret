"""The adapter contract: the only part of a FaultRegret study that changes between systems.

An adapter file (YAML) fills five slots - decision, cost, phases, data path and fault model,
classical measure - names the five branch choices, and points to the plug-ins that implement them.
"""
import os

import yaml

SLOTS = ['decision', 'cost', 'phases', 'data_path', 'classical']
BRANCHES = ['domain', 'architecture', 'decision_model', 'study_type', 'role']
LAYERS = ['F1', 'F2', 'F3', 'F4', 'F5']


class AdapterError(ValueError):
    pass


def load(path):
    a = yaml.safe_load(open(path))
    a['_dir'] = os.path.dirname(os.path.abspath(path))
    validate(a)
    return a


def validate(a):
    errs = []
    c = a.get('contract', {})
    for s in SLOTS:
        if s not in c:
            errs.append('contract slot missing: %s' % s)
    b = a.get('branches', {})
    for s in BRANCHES:
        if s not in b:
            errs.append('branch choice missing: %s' % s)
    if c.get('data_path', {}).get('layer') not in LAYERS:
        errs.append('data_path.layer must be one of %s' % LAYERS)
    for k in ['domain', 'injector', 'overhead', 'designs']:
        if k not in a:
            errs.append('section missing: %s' % k)
    ap = a.get('applicability', {})
    for q in ['output_informs_decision', 'cost_can_be_stated', 'data_path_can_fail']:
        if ap.get(q) is not True:
            errs.append('applicability check not passed: %s (FaultRegret does not apply)' % q)
    if errs:
        raise AdapterError('; '.join(errs))
    return True


def resolve(a, rel):
    return rel if os.path.isabs(rel) else os.path.join(a['_dir'], rel)
