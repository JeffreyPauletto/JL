import base64, glob, hashlib, io, json, os, sys, tarfile
src, root = sys.argv[1], sys.argv[2]
only = sys.argv[3] if len(sys.argv) > 3 else None
parts = {}
for f in glob.glob(os.path.join(src, '**', '*.json'), recursive=True):
    d = json.load(open(f))
    d = d.get('data', d) if isinstance(d.get('data'), dict) else d
    if 'b64' in d and (only is None or d.get('race') == only):
        parts.setdefault((d.get('race'), d['what']), {})[d['i']] = d
for (race, what), ch in sorted(parts.items(), key=lambda kv: (str(kv[0][0]), kv[0][1] != 'static')):
    n = next(iter(ch.values()))['n']
    assert sorted(ch) == list(range(n)), (race, what, sorted(ch), n)
    raw = base64.b64decode(''.join(ch[i]['b64'] for i in range(n)))
    assert hashlib.sha256(raw).hexdigest() == ch[0]['sha'], (race, what)
    with tarfile.open(fileobj=io.BytesIO(raw), mode='r:gz') as tf:
        tf.extractall(root, filter='data')
    print('restored', race, what, len(raw), 'bytes')
