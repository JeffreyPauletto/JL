"""Two races played turn about in one process (offline.py keeps the static data in memory, 29 Dec 2026): each must still be
exactly the race a clean process works out.   python3 tests/t_two_races.py [levelA levelB]"""
import sys, os, json, base64, shutil, subprocess, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LV = (sys.argv[1:3] + ['medium', 'hard'][len(sys.argv) - 1:])[:2]
T = '/tmp/lr_two'
shutil.rmtree(T, ignore_errors=True)
for d in ('engine', 'data', 'stats', 'statspage'):
    shutil.copytree(os.path.join(ROOT, d), os.path.join(T, d), ignore=shutil.ignore_patterns('raw', '__pycache__', 'att_*', 'db'))
sys.path.insert(0, os.path.join(T, 'engine'))
import offline, ref  # noqa: E402
from cryptography.hazmat.primitives import hashes, serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import padding  # noqa: E402
R = {}
for rid, lv in zip(('ta', 'tb'), LV):
    K, E = os.urandom(32), os.urandom(32)
    r = offline.new_race(rid)
    pub = serialization.load_der_public_key(base64.b64decode(r['docs']['public']['pubkey']))
    blob = base64.b64encode(pub.encrypt(json.dumps({'k': base64.b64encode(K).decode(), 'e': base64.b64encode(E).decode(), 'race': rid, 'level': lv}).encode(),
                                        padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None))).decode()
    R[rid] = [offline.join(rid, {'race': rid, 'blob': blob}), base64.b64encode(K).decode(), 0]
t0 = time.time()
while any(x[0]['docs']['public']['phase'] == 'running' for x in R.values()):
    for rid, x in R.items():
        if x[0]['docs']['public']['phase'] == 'running':
            x[0] = offline.orders(rid, offline.bot_orders(rid, x[1])); x[2] += 1
n = sum(x[2] for x in R.values())
print({rid: (x[2], x[0]['docs']['public']['result']) for rid, x in R.items()}, '%.2f s a turn (both seats)' % ((time.time() - t0) / n))
ok = True
for rid in R:
    offline.finish(rid)
    for h in ('1', '2'):
        q = subprocess.run([sys.executable, '-I', os.path.join(T, 'races', rid, 'audit', 'engine', 'verify.py')], capture_output=True, text=True, env=dict(os.environ, PYTHONHASHSEED=h))
        v = q.stdout.strip().split('\n')[-1]; ok &= v == 'VERIFIED'
        print(rid, h, v, q.stderr[-300:])
print('PASS' if ok else 'FAIL')
