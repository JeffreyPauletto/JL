"""Rules 25 through the referee: a whole race with Jeff's seat played through sealed orders (offline.py, as in the app), checking
at every turn that his view holds nothing from the future and nothing of what the bot is attempting (rules 26); then the close-out, the luck record and verify.py under three hash
seeds.   python3 tests/t_live_ref.py [race id] [level]"""
import sys, os, json, base64, shutil, subprocess, time, collections
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RID, LEVEL = (sys.argv[1:] + ['lr1', 'medium'][len(sys.argv) - 1:])[:2]
T = '/tmp/lr_' + RID
shutil.rmtree(T, ignore_errors=True)
for d in ('engine', 'data', 'stats', 'statspage'):
    shutil.copytree(os.path.join(ROOT, d), os.path.join(T, d), ignore=shutil.ignore_patterns('raw', '__pycache__', 'att_*', 'db'))
sys.path.insert(0, os.path.join(T, 'engine'))
import offline, ref  # noqa: E402
from cryptography.hazmat.primitives import hashes, serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import padding  # noqa: E402
K, E = os.urandom(32), os.urandom(32)
r = offline.new_race(RID)
pub = serialization.load_der_public_key(base64.b64decode(r['docs']['public']['pubkey']))
blob = base64.b64encode(pub.encrypt(json.dumps({'k': base64.b64encode(K).decode(), 'e': base64.b64encode(E).decode(), 'race': RID, 'level': LEVEL}).encode(),
                                    padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None))).decode()
r = offline.join(RID, {'race': RID, 'blob': blob})
kb = base64.b64encode(K).decode()
needs, secs, bad, states = collections.Counter(), [], [], []
hid = collections.Counter()
ATT = ('chal_start', 'chal_fail')
for turn in range(400):
    d = r['docs']
    if d['public']['phase'] != 'running':
        break
    V = ref.aes_dec(K, d['jeff']['ct'], 'JLJN|%s|jeffdoc' % RID)
    needs[V['need']] += 1
    t = V['t']
    for k in ('live', 'last'):
        for e in (V.get(k) or {}).get('ev') or []:
            if e[0] > t:
                bad.append((k, t, e))
    s = json.dumps(V)
    if '"next"' in s or '"pk"' in s:
        bad.append(('future state in view', t))
    pd, B = d['public'], None
    if pd.get('hide_att'):
        B = json.load(open(os.path.join(T, 'races', RID, 'sealed', 'state.json')))['game']['players']['claude']
        hid['bot attempting'] += B['mode'] == 'chal'
        b, me = pd['teams']['claude'], V['mine']
        if any(e.get('pl') == 'claude' and e['kind'] in ATT for e in pd['news'] + V['news']) or any(e['kind'] in ATT for e in pd['news']):
            bad.append(('bot attempt in the news', t))
        if b['where']['mode'] not in ('ride', 'idle', 'night', 'done') or 'c' in b['where'] or set(b) & {'once', 'tried', 'debt', 'need', 'awaiting'} or 'chal_n' in b['stats']:
            bad.append(('bot attempt in its entry', t, b['where']))
        if 'rival' in s or 'used' in json.dumps(pd['effects'] + V['effects']):
            bad.append(('hint', t))
        hid['own attempts in his news'] = sum(1 for e in V['news'] if e['kind'] in ATT)
        if [e['n'] for e in pd['news']] != list(range(len(pd['news']))) or not all(k in me for k in ('where', 'once', 'tried', 'debt', 'apprentice', 'stats')):
            bad.append(('numbering or own entry', t))
    if V['need'] == 'live':
        o = V['opts']
        if V['live']['ev'][-1][0] > t or (o['go'] and o['go']['end'] < t):
            bad.append(('stop', t, o))
    # bot: what the page must not show (page/app/test/hidden.py)
    states.append({'pub': d['public'], 'V': V, 'bot': B['act']['c'] if B and B['mode'] == 'chal' and B['act'] else None})
    t0 = time.time()
    r = offline.orders(RID, offline.bot_orders(RID, kb))
    secs.append(time.time() - t0)
    if V['need'] == 'live' and not any('accepted' in x for x in r['log']):
        bad.append(('refused', t, r['log'][:1]))
fin = r['docs']['public']
hid['bot attempts shown after the race'] = sum(1 for e in fin['news'] if e['kind'] == 'chal_start' and e['pl'] == 'claude')
if fin.get('hide_att') and (not hid['bot attempts shown after the race'] or r['docs']['result']['news'] != fin['news']):
    bad.append(('after the race everything should show',))
print('hidden:', dict(hid))
print('turns', turn, dict(needs), 'result', r['docs']['public']['result'], 'mean %.2f s, longest %.2f s' % (sum(secs) / len(secs), max(secs)))
json.dump(states, open('/tmp/lab/states_%s.json' % RID, 'w'), ensure_ascii=False)
f = offline.finish(RID)
att = json.load(open(os.path.join(T, 'persist', 'stats', 'att_%s.json' % RID)))
print('luck record: %d attempts' % len(att), json.dumps(att[3], ensure_ascii=False)[:420])
out = []
for h in ('1', '2', '3'):
    q = subprocess.run([sys.executable, '-I', os.path.join(T, 'races', RID, 'audit', 'engine', 'verify.py')], capture_output=True, text=True, env=dict(os.environ, PYTHONHASHSEED=h))
    out.append(q.stdout.strip().split('\n')[-1])
    if h == '1':
        print('\n'.join(x for x in q.stdout.split('\n') if 'unfold' in x or 'places' in x or 'replayed' in x))
print('audit zip', os.path.getsize(os.path.join(T, 'races', RID, 'jljn-%s-audit.zip' % RID)), out)
print('bad:', bad[:5])
print('PASS' if not bad and all(x == 'VERIFIED' for x in out) else 'FAIL')
