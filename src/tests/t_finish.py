"""The finish screen's achievements and records (app 1.11), three races in a new player's season, checked against the
season page's own data before and after each race.   python3 tests/t_finish.py"""
import sys, os, json, base64, shutil, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = '/tmp/lr_fin'
shutil.rmtree(T, ignore_errors=True)
for d in ('engine', 'data', 'stats', 'statspage'):
    shutil.copytree(os.path.join(ROOT, d), os.path.join(T, d), ignore=shutil.ignore_patterns('raw', '__pycache__', 'att_*', 'db'))
sys.path.insert(0, os.path.join(T, 'engine'))
import offline, ref  # noqa: E402
from cryptography.hazmat.primitives import hashes, serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import padding  # noqa: E402


def play(rid, lv):
    K, E = os.urandom(32), os.urandom(32)
    r = offline.new_race(rid)
    pub = serialization.load_der_public_key(base64.b64decode(r['docs']['public']['pubkey']))
    blob = base64.b64encode(pub.encrypt(json.dumps({'k': base64.b64encode(K).decode(), 'e': base64.b64encode(E).decode(), 'race': rid, 'level': lv}).encode(),
                                        padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None))).decode()
    x = offline.join(rid, {'race': rid, 'blob': blob})
    while x['docs']['public']['phase'] == 'running':
        x = offline.orders(rid, offline.bot_orders(rid, base64.b64encode(K).decode()))
    return x['docs']['public']['result']


def page():
    f = os.path.join(offline.STATS, 'page_data.json')
    if not os.path.exists(f):
        return {}
    return {r['title']: sorted({(i['race'], i['pl'], i['value']) for i in r['items']}) for r in json.load(open(f))['records']}


offline.add_profile('Tess')
ok = True


def check(what, c):
    global ok
    ok &= bool(c)
    print('ok  ' if c else 'FAIL', what)


KEEP = {}
for rid, lv in (('fa', 'easy'), ('fb', 'medium'), ('fc', 'hard')):
    res = play(rid, lv)
    b = page()
    t0 = time.time()
    F = offline.finish(rid)['fin']
    a = page()
    KEEP[rid] = F
    print(rid, res, '%.1f s' % (time.time() - t0), 'achievements', [(x['name'], len(x['before'])) for x in F['ach']])
    if rid == 'fa':
        check('first race: every record, so none are listed', F['first'] and not F['rec'])
        continue
    want = {}
    for t, items in a.items():
        mine = [i for i in items if i[0] == rid]
        if mine and mine[0][2] != 'Did not finish':
            want[t] = (all(i[0] == rid for i in items), sorted({i[1] for i in mine}, reverse=True), mine[0][2])
    got = {r['title']: (r['new'], r['pls'], r['value']) for r in F['rec']}
    print('   ', got)
    check('records as the season page has them', want == got)
    check('what a new one replaced', all(sorted({(p['race'], p['pl'], p['value']) for p in r['prev']}) == b.get(r['title'], []) for r in F['rec'] if r['new']))
    check('who else holds an equalled one', all(sorted({(p['race'], p['pl'], p['value']) for p in r['prev']}) == [i for i in a[r['title']] if i[0] != rid] for r in F['rec'] if not r['new']))
    check('each says what it is', all(r['about'].endswith('.') for r in F['rec']) and all(x['rule'] for x in F['ach']))
    check('achievements had before are earlier races', all(set(x['before']) <= set(KEEP) - {rid} for x in F['ach']))
for rid, F in KEEP.items():
    check('%s opened again later: the same' % rid, json.dumps(offline.fin_race(rid)) == json.dumps(F))
offline._RECORDS.clear()
check('and after a restart', all(json.dumps(offline.fin_race(r)) == json.dumps(F) for r, F in KEEP.items()))
os.remove(os.path.join(offline.STATS, 'before.json'))
check('and for races closed out before app 1.11', all(json.dumps(offline.fin_race(r)) == json.dumps(F) for r, F in KEEP.items()))
check('a race of another season has no summary here', offline.fin_race('zz') is None)
offline.set_active('jeff', 'main')
check('with another player chosen: still from its own season', json.dumps(offline.fin_race('fb')) == json.dumps(KEEP['fb']) and offline._active() == ('jeff', 'main'))
print('PASS' if ok else 'FAIL')
