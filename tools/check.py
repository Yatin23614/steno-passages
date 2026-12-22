"""Stops a damaged or shrunken library from being saved. Usage: check.py OLD_DIR NEW_DIR"""
import json, os, sys
old, new = sys.argv[1:]
for l in ('en', 'hi'):
    a, b = (json.load(open(os.path.join(d, l + '.json'), encoding='utf-8')) for d in (old, new))
    assert len(b) >= min(len(a), 600), f'{l}: went from {len(a)} to {len(b)} passages'
    assert len({x['id'] for x in b}) == len(b), f'{l}: repeated passage'
    for x in b:
        assert set(x) == set('itdknp') - {'i'} | {'id'}, f'{l}: wrong fields in {x.get("id")}'
        assert isinstance(x['id'], int) and x['n'] >= 100 and all(isinstance(x[k], str) and x[k] for k in 'tdkp'), f'{l}: bad entry {x["id"]}'
assert isinstance(json.load(open(os.path.join(new, 'version.json')))['stamp'], str)
print('library is sound')
