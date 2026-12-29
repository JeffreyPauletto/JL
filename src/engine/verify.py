#!/usr/bin/env python3
"""Verify a Japanorama audit bundle.

  python3 engine/verify.py            (run from inside the unzipped bundle)
  python3 engine/verify.py <bundle>   (an unzipped bundle folder, from anywhere)
  python3 engine/verify.py <race>     (a race id: races/<race>/audit under the project root)
With an argument, the bundle's own engine/verify.py is run, so the check always uses the engine in the bundle.

Checks:
 1. the commitment published before the race matches the revealed seed, salt, data, deck and engine;
 2. the log is an unbroken hash chain;
 3. Jeff's setup blob and every orders blob decrypt to what the log records (and the bot level is his pick);
 4. replaying every logged order through the engine reproduces every logged state digest, every bot move
    and every published public document.
"""
import base64
import hashlib
import hmac
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
B = os.path.dirname(HERE)
if __name__ == '__main__' and len(sys.argv) > 1:
    arg = sys.argv[1]
    tgt = arg if os.path.isdir(arg) else os.path.join(B, 'races', arg, 'audit')
    tgt = os.path.abspath(tgt)
    vp = os.path.join(tgt, 'engine', 'verify.py')
    if not os.path.exists(os.path.join(tgt, 'commit.json')) or not os.path.exists(vp):
        sys.exit('No audit bundle at %s (expected commit.json and engine/verify.py). Run `ref.py reveal --race <id>` '
                 'first, or pass an unzipped bundle folder.' % tgt)
    if tgt != B:
        os.execv(sys.executable, [sys.executable, '-I', vp])
elif __name__ == '__main__' and not os.path.exists(os.path.join(B, 'commit.json')):
    sys.exit('This verify.py is not inside an audit bundle. Pass a race id (`verify.py j6`) or an unzipped bundle folder.')
sys.path.insert(0, HERE)
from game import Game, Data, Rand, LEVELS  # noqa: E402
import bot  # noqa: E402

TAG = 'JLJN'
ORDER_KEYS = ('plan', 'keep_plan', 'vote', 'keep', 'discard', 'respond', 'choose', 'live', 'to')


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(',', ':'), ensure_ascii=False)


def sha(b):
    if isinstance(b, str):
        b = b.encode()
    return hashlib.sha256(b).hexdigest()


def engine_sha_of(d, names):
    h = hashlib.sha256()
    for f in names:
        h.update(f.encode() + b'\0' + open(os.path.join(d, f), 'rb').read() + b'\0')
    return h.hexdigest()


def main():
    ok = True

    def check(cond, msg):
        nonlocal ok
        print(('PASS ' if cond else 'FAIL ') + msg)
        ok = ok and cond

    commit = json.load(open(os.path.join(B, 'commit.json')))
    secret = json.load(open(os.path.join(B, 'secret.json')))
    log = [json.loads(l) for l in open(os.path.join(B, 'log.jsonl'))]
    D = Data(B)
    race = commit['race']
    names = tuple(commit['engine_files'])
    level = commit.get('level')
    esha_final = engine_sha_of(HERE, names)
    v1 = os.path.join(B, 'engine_v1')
    esha = engine_sha_of(v1, names) if os.path.isdir(v1) else esha_final
    switches = [e['data'] for e in log if e['kind'] == 'engine']
    if switches:
        check(switches[-1]['engine_sha'] == esha_final, 'final engine matches the logged mid-race switch (%s)' % '; '.join(
            x['note'] for x in switches))
    else:
        check(esha_final == commit['engine_sha'], 'replay engine is the committed one (no mid-race rule changes)')
    check(esha == commit['engine_sha'], 'rules engine (%s) matches the commitment record' % ' + '.join(names))
    check(D.sha == commit['data_sha'], 'game data (%s) matches the commitment record' % ' + '.join(commit['data_files']))
    check(D.deck_sha == commit['deck_sha'], 'power-up deck matches the commitment record')
    if commit.get('patch_sha'):
        check(D.patch_sha == commit['patch_sha'], 'challenge corrections (chal_patch.json) match the record published at the start')
    if commit.get('any_sha'):
        check(D.any_sha == commit['any_sha'], 'Anywhere challenges (any_chals.json) match the record published at the start')
    if commit.get('deck2_sha'):
        check(getattr(D, 'deck2_sha', None) == commit['deck2_sha'], 'deck rework (deck2.json) matches the record published at the start')
    if commit.get('deck3_sha'):
        check(getattr(D, 'deck3_sha', None) == commit['deck3_sha'], 'doubled decks (deck3.json) match the record published at the start')
    if commit.get('live_sha'):
        check(getattr(D, 'live_sha', None) == commit['live_sha'], 'how attempts unfold (live.json) matches the record published at the start')
        check(getattr(D, 'places_sha', None) == commit['places_sha'], 'real places (places.json) match the record published at the start')
    if commit.get('commit_fmt') == TAG + '6':
        c = sha('%s6|%s|%s|%s|%s|%s|%s|%s|%s|%s|%s|%s|%s|%s' % (TAG, commit['data_sha'], commit['deck_sha'], commit['patch_sha'], commit['any_sha'],
                                                                commit['deck2_sha'], commit['deck3_sha'], commit['live_sha'], commit['places_sha'],
                                                                commit['engine_sha'], race, level, secret['salt'], secret['S']))
    elif commit.get('commit_fmt') == TAG + '5':
        c = sha('%s5|%s|%s|%s|%s|%s|%s|%s|%s|%s|%s|%s' % (TAG, commit['data_sha'], commit['deck_sha'], commit['patch_sha'], commit['any_sha'],
                                                          commit['deck2_sha'], commit['deck3_sha'], commit['engine_sha'], race, level,
                                                          secret['salt'], secret['S']))
    elif commit.get('commit_fmt') == TAG + '4':
        c = sha('%s4|%s|%s|%s|%s|%s|%s|%s|%s|%s|%s' % (TAG, commit['data_sha'], commit['deck_sha'], commit['patch_sha'], commit['any_sha'],
                                                       commit['deck2_sha'], commit['engine_sha'], race, level, secret['salt'], secret['S']))
    elif commit.get('commit_fmt') == TAG + '3':
        c = sha('%s3|%s|%s|%s|%s|%s|%s|%s|%s|%s' % (TAG, commit['data_sha'], commit['deck_sha'], commit['patch_sha'], commit['any_sha'],
                                                    commit['engine_sha'], race, level, secret['salt'], secret['S']))
    elif commit.get('commit_fmt') == TAG + '2':
        c = sha('%s2|%s|%s|%s|%s|%s|%s|%s|%s' % (TAG, commit['data_sha'], commit['deck_sha'], commit['patch_sha'], commit['engine_sha'],
                                                 race, level, secret['salt'], secret['S']))
    else:
        c = sha('%s1|%s|%s|%s|%s|%s|%s|%s' % (TAG, commit['data_sha'], commit['deck_sha'], commit['engine_sha'], race, level,
                                              secret['salt'], secret['S']))
    check(c == commit['commit'], 'seed + salt reproduce the published commitment %s' % commit['commit'][:16])

    prev = '0' * 64
    chain_ok = True
    for e in log:
        h = e.pop('h')
        if e['prev'] != prev or sha(canon(e)) != h:
            chain_ok = False
        e['h'] = h
        prev = h
    check(chain_ok, 'log hash chain intact (%d entries, head %s)' % (len(log), prev[:16]))

    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    K = bytes.fromhex(secret.get('K0') or secret['K'])       # the key Jeff joined with; later keys come from logged re-key blobs
    n_rekey = 0
    E = bytes.fromhex(secret['E'])
    blobs_dir = os.path.join(B, 'jeff_blobs')
    S_eff = hmac.new(bytes.fromhex(secret['S']), b'eff|' + E, hashlib.sha256).digest()
    bot_key = hmac.new(bytes.fromhex(secret['S']), ('bot|' + race).encode(), hashlib.sha256).digest()
    g = None
    n_orders = n_states = n_docs = n_bot = 0
    bad = []
    for e in log:
        k, d = e['kind'], e['data']
        if g is not None:
            g = Game(D, Rand(S_eff), json.loads(canon(g.s)))     # the referee reloads from JSON before each command
        if k == 'join':
            if sha(E) != d['E_sha'] or sha(K) != d['K_sha']:
                bad.append('join hashes')
            if level == 'choose':
                from cryptography.hazmat.primitives import hashes, serialization
                from cryptography.hazmat.primitives.asymmetric import padding
                blob = open(os.path.join(blobs_dir, 'setup.txt')).read().strip()
                key = serialization.load_pem_private_key(secret['pem'].encode(), None)
                o = json.loads(key.decrypt(base64.b64decode(blob), padding.OAEP(
                    mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None)))
                picked = o.get('level') if o.get('level') in LEVELS else 'medium'
                if sha(blob) != d['setup_blob_sha'] or picked != d['level']:
                    bad.append('bot level %s is not the one in Jeff\'s setup blob' % d['level'])
                else:
                    print('PASS bot level %s is the one Jeff picked in his sealed setup blob' % d['level'])
                level = d['level']
            g = Game.initial(D, Rand(S_eff), race, level, rules=commit.get('rules', 'jn-rules-1'))
            if d.get('names'):                  # the player's name (offline app profiles, 19 Dec 2026)
                g.s['names'] = d['names']
        elif k == 'orders':
            P = g.P(d['pl'])
            if d.get('bot'):
                again = bot.turn(Game(D, Rand(S_eff), json.loads(canon(g.s))), level, bot_key)
                if canon(again) != canon(d['orders']):
                    bad.append('bot orders at log entry %d differ from what the bot decides' % e['n'])
                n_bot += 1
                o = dict(d['orders'])
            else:
                o = dict(d['orders'])
                o['t'] = d['t']
                bp = os.path.join(blobs_dir, '%s.txt' % d.get('blob_seq', d['seq']))
                if os.path.exists(bp):
                    blob = open(bp).read().strip()
                    raw = base64.b64decode(blob)
                    pt = json.loads(AESGCM(K).decrypt(raw[:12], raw[12:], ('%s|%s|orders' % (TAG, race)).encode()))
                    if d.get('followup'):      # the plan Jeff sent along with his previous decision
                        if sha(blob) != d['blob_sha'] or pt.get('plan_next') != d['orders'].get('plan'):
                            bad.append('jeff follow-up plan %s' % d['seq'])
                    elif sha(blob) != d['blob_sha'] or any(pt.get(x) != d['orders'].get(x) for x in ORDER_KEYS):
                        bad.append('jeff blob %s' % d['seq'])
                else:
                    bad.append('missing jeff blob %s' % d['seq'])
            okk, errs, warns = g.submit(d['pl'], o)
            if not okk:
                bad.append('orders rejected on replay: %s' % errs)
            if d['pl'] == 'jeff':
                P['oseq'] = int(d['seq'])
            else:
                P['oseq'] += 1
            n_orders += 1
        elif k == 'rekey':
            from cryptography.hazmat.primitives import hashes, serialization
            from cryptography.hazmat.primitives.asymmetric import padding
            blob = open(os.path.join(blobs_dir, 'rekey-%d.txt' % d['n'])).read().strip()
            key = serialization.load_pem_private_key(secret['pem'].encode(), None)
            o = json.loads(key.decrypt(base64.b64decode(blob), padding.OAEP(
                mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None)))
            K = base64.b64decode(o['k'])
            n_rekey = d['n']
            if sha(blob) != d['blob_sha'] or sha(K) != d['K_sha'] or o.get('race') != race:
                bad.append('re-key %d' % d['n'])
            else:
                print('PASS key re-issue #%d matches its sealed blob' % d['n'])
        elif k == 'rejected':
            g.P(d['pl'])['oseq'] = int(d['seq'])
        elif k == 'engine':
            g.announce(d['t'], 'rules', d['note'])
            g.s.update(d.get('set') or {})
            if hasattr(g, 'after_rules'):
                g.after_rules(d['t'])
        elif k == 'dropplan':          # a referee correction agreed with Jeff: the team's remaining plan cleared
            g.announce(d['t'], 'referee', d['note'])
            g.P(d['pl'])['plan'] = []
        elif k == 'state':
            if n_states > 0:
                g.advance()
            if sha(canon(g.s)) != d['digest']:
                bad.append('state digest at log entry %d' % e['n'])
            n_states += 1
        elif k == 'export':
            pub = g.public()
            pub.update({k2: commit[k2] for k2 in ('commit', 'pubkey', 'data_sha', 'deck_sha', 'engine_sha', 'rules')})
            pub.update({'log_head': e['prev'], 'log_n': e['n'], 'v': d['v'], 'race': race})
            if n_rekey:
                pub['rekeys'] = n_rekey
            pub['awaiting'] = [pl for pl in g.s['awaiting'] if g.P(pl)['orders'] is None]
            if sha(canon(pub)) != d['public_sha']:
                bad.append('public doc v%d' % d['v'])
            n_docs += 1
    check(not bad, 'replayed %d orders (%d re-derived bot moves), %d state digests and %d public docs%s' % (
        n_orders, n_bot, n_states, n_docs, '' if not bad else ': ' + '; '.join(bad[:5])))
    if g is not None:
        print('Result:', g.s['result'])
    print('VERIFIED' if ok else 'NOT VERIFIED')
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
