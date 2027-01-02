#!/usr/bin/env python3
"""Sealed referee for Japanorama.

Files under races/<id>/sealed/ hold the secret seed, the referee's RSA key, Jeff's session key, the full game
state and the hash-chained log. Claude never opens them; this CLI only prints public information.

  ref.py new    --race R [--level L]     create a race; bot level easy|medium|hard, or choose (Jeff picks on the page)
  ref.py join   --race R --blob B64      Jeff's encrypted setup (session key + entropy + level)
  ref.py orders --race R --player jeff --blob B64
  ref.py run    --race R                 advance to the next decision Jeff owes (the bot plays itself)
  ref.py export --race R                 write DB docs (public + Jeff's encrypted view)
  ref.py result --race R                 public result record (after the finish)
  ref.py reveal --race R                 after the finish: audit bundle
"""
import argparse
import base64
import datetime
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from game import Game, Data, Rand, PLAYERS, NAMES, RULES_VERSION, LEVELS, fmt_t, DATA_FILES, day_of  # noqa: E402
import bot  # noqa: E402
import results  # noqa: E402

from cryptography.hazmat.primitives import hashes, serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import padding, rsa  # noqa: E402
from cryptography.hazmat.primitives.ciphers.aead import AESGCM  # noqa: E402

ROOT = os.path.dirname(HERE)
RACES = os.path.join(ROOT, 'races')
ENGINE_FILES = ('worldlib.py', 'router.py', 'game.py', 'bot.py')
TAG = 'JLJN'


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(',', ':'), ensure_ascii=False)


def sha(b):
    if isinstance(b, str):
        b = b.encode()
    return hashlib.sha256(b).hexdigest()


def b64e(b):
    return base64.b64encode(b).decode()


def b64d(s):
    return base64.b64decode(s.strip())


def engine_sha(d=HERE, files=ENGINE_FILES):
    h = hashlib.sha256()
    for f in files:
        h.update(f.encode() + b'\0' + open(os.path.join(d, f), 'rb').read() + b'\0')
    return h.hexdigest()


def snap_engine(r):
    k = 1
    while os.path.isdir(os.path.join(r.dir, 'engine_v%d' % k)):
        k += 1
    d = os.path.join(r.dir, 'engine_v%d' % k)
    os.makedirs(d)
    for f in ENGINE_FILES:
        shutil.copy(os.path.join(HERE, f), os.path.join(d, f))
    return d


def aes_enc(key, obj, aad):
    iv = os.urandom(12)
    ct = AESGCM(key).encrypt(iv, canon(obj).encode(), aad.encode())
    return b64e(iv + ct)


def aes_dec(key, s, aad):
    raw = b64d(s)
    return json.loads(AESGCM(key).decrypt(raw[:12], raw[12:], aad.encode()))


class Race:
    def __init__(self, rid):
        self.rid = rid
        self.dir = os.path.join(RACES, rid)
        self.sdir = os.path.join(self.dir, 'sealed')
        self.pdir = os.path.join(self.dir, 'public')
        self.D = Data(ROOT)

    def _sp(self, name):
        return os.path.join(self.sdir, name)

    def load(self, check_engine=True):
        self.secret = json.load(open(self._sp('secret.json')))
        st = json.load(open(self._sp('state.json')))
        self.meta, gstate = st['meta'], st['game']
        want = self.meta.get('engine_now', self.meta['engine_sha'])
        if check_engine and engine_sha() != want:
            sys.exit('The rules engine on disk (%s) is not the one in force for race %s (%s). Restore it, or '
                     'switch openly with `rules`.' % (engine_sha()[:12], self.rid, want[:12]))
        if self.D.sha != self.meta['data_sha']:
            sys.exit('The game data on disk is not the data committed for race %s.' % self.rid)
        if self.meta.get('places_sha') and self.meta['places_sha'] != self.D.places_sha:
            sys.exit('The places on disk (data/places.json) are not the ones committed for race %s.' % self.rid)
        self.game = Game(self.D, Rand(self.seed_eff()), gstate) if gstate is not None else None

    def save(self):
        st = {'meta': self.meta, 'game': self.game.s if self.game else None}
        tmp = self._sp('state.json.tmp')
        with open(tmp, 'w') as f:
            f.write(canon(st))
        os.replace(tmp, self._sp('state.json'))

    def bot_key(self):
        return hmac.new(bytes.fromhex(self.secret['S']), ('bot|' + self.rid).encode(), hashlib.sha256).digest()

    def seed_eff(self):
        S = bytes.fromhex(self.secret['S'])
        E = bytes.fromhex(self.secret['E']) if self.secret.get('E') else b''
        return hmac.new(S, b'eff|' + E, hashlib.sha256).digest()

    def log(self, kind, data):
        n = self.meta['log_n']
        e = {'n': n, 'prev': self.meta['log_head'], 'kind': kind, 'data': data}
        h = sha(canon(e))
        e['h'] = h
        with open(self._sp('log.jsonl'), 'a') as f:
            f.write(canon(e) + '\n')
        self.meta['log_head'] = h
        self.meta['log_n'] = n + 1

    def seal_error(self, where):
        with open(self._sp('errors.log'), 'a') as f:
            f.write('--- %s %s\n%s\n' % (datetime.datetime.now(datetime.timezone.utc).isoformat(), where, traceback.format_exc()))


def cmd_new(a):
    r = Race(a.race)
    if os.path.exists(r.dir):
        sys.exit('race %s already exists' % a.race)
    os.makedirs(r.sdir)
    os.makedirs(os.path.join(r.pdir, 'docs'))
    S = secrets.token_bytes(32)
    salt = secrets.token_hex(16)
    key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption()).decode()
    pub = b64e(key.public_key().public_bytes(serialization.Encoding.DER,
                                             serialization.PublicFormat.SubjectPublicKeyInfo))
    esha = engine_sha()
    level = a.level
    if level not in LEVELS + ('choose',):
        sys.exit('level must be one of %s, or choose' % ', '.join(LEVELS))
    any_sha = getattr(r.D, 'any_sha', None)
    fmt3 = bool(any_sha) and int(RULES_VERSION.rsplit('-', 1)[-1]) >= 8
    d2_sha = getattr(r.D, 'deck2_sha', None)
    fmt4 = fmt3 and bool(d2_sha) and int(RULES_VERSION.rsplit('-', 1)[-1]) >= 11
    d3_sha = getattr(r.D, 'deck3_sha', None)
    fmt5 = fmt4 and bool(d3_sha) and int(RULES_VERSION.rsplit('-', 1)[-1]) >= 23
    lv_sha, pl_sha = getattr(r.D, 'live_sha', None), getattr(r.D, 'places_sha', None)
    fmt6 = fmt5 and bool(lv_sha and pl_sha) and int(RULES_VERSION.rsplit('-', 1)[-1]) >= 25
    if fmt6:              # format 6 (rules 25) also commits to how attempts unfold and to the real places (data/live.json, places.json)
        commit = sha('%s6|%s|%s|%s|%s|%s|%s|%s|%s|%s|%s|%s|%s|%s' % (TAG, r.D.sha, r.D.deck_sha, r.D.patch_sha, any_sha, d2_sha, d3_sha, lv_sha, pl_sha,
                                                                     esha, a.race, level, salt, S.hex()))
    elif fmt5:            # format 5 (rules 23) also commits to the doubled decks (data/deck3.json)
        commit = sha('%s5|%s|%s|%s|%s|%s|%s|%s|%s|%s|%s|%s' % (TAG, r.D.sha, r.D.deck_sha, r.D.patch_sha, any_sha, d2_sha, d3_sha, esha,
                                                               a.race, level, salt, S.hex()))
    elif fmt4:              # format 4 (rules 11) also commits to the deck rework (data/deck2.json)
        commit = sha('%s4|%s|%s|%s|%s|%s|%s|%s|%s|%s|%s' % (TAG, r.D.sha, r.D.deck_sha, r.D.patch_sha, any_sha, d2_sha, esha, a.race,
                                                            level, salt, S.hex()))
    elif fmt3:              # format 3 (rules 8) also commits to the Anywhere challenges the race starts with
        commit = sha('%s3|%s|%s|%s|%s|%s|%s|%s|%s|%s' % (TAG, r.D.sha, r.D.deck_sha, r.D.patch_sha, any_sha, esha, a.race, level,
                                                         salt, S.hex()))
    elif r.D.patch_sha:   # format 2 also commits to the challenge corrections the race starts with
        commit = sha('%s2|%s|%s|%s|%s|%s|%s|%s|%s' % (TAG, r.D.sha, r.D.deck_sha, r.D.patch_sha, esha, a.race, level, salt, S.hex()))
    else:
        commit = sha('%s1|%s|%s|%s|%s|%s|%s|%s' % (TAG, r.D.sha, r.D.deck_sha, esha, a.race, level, salt, S.hex()))
    r.secret = {'S': S.hex(), 'salt': salt, 'pem': pem, 'K': None, 'E': None}
    with open(r._sp('secret.json'), 'w') as f:
        f.write(canon(r.secret))
    created = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0, tzinfo=None).isoformat() + 'Z'
    r.meta = {'race': a.race, 'commit': commit, 'pubkey': pub, 'data_sha': r.D.sha, 'deck_sha': r.D.deck_sha,
              'engine_sha': esha, 'engine_files': list(ENGINE_FILES), 'data_files': list(DATA_FILES), 'level': level,
              'commit_fmt': TAG + ('6' if fmt6 else '5' if fmt5 else '4' if fmt4 else '3' if fmt3 else '2' if r.D.patch_sha else '1'), 'patch_sha': r.D.patch_sha,
              'any_sha': any_sha if fmt3 else None, 'deck2_sha': d2_sha if fmt4 else None, 'deck3_sha': d3_sha if fmt5 else None, **({'live_sha': lv_sha, 'places_sha': pl_sha} if fmt6 else {}), 'rules': RULES_VERSION, 'created': created, 'log_head': '0' * 64, 'log_n': 0,
              'doc_v': 0, 'phase': 'setup', 'jeff_errors': [], 'jeff_warns': []}
    if getattr(a, 'name', None) and a.name != NAMES['jeff']:
        r.meta['names'] = {'jeff': a.name}
    r.game = None
    snap_engine(r)
    r.log('create', {'commit': commit, 'data_sha': r.D.sha, 'deck_sha': r.D.deck_sha, 'engine_sha': esha,
                     'level': level, 'engine_files': list(ENGINE_FILES),
                     'referee_sha': sha(open(os.path.join(HERE, 'ref.py'), 'rb').read()),
                     'pubkey_sha': sha(pub), 'created': created})
    r.save()
    pubdoc = {k: r.meta[k] for k in ('race', 'commit', 'pubkey', 'data_sha', 'deck_sha', 'engine_sha', 'rules',
                                      'created', 'level', 'engine_files', 'data_files', 'commit_fmt', 'patch_sha')}
    if fmt3:
        pubdoc['any_sha'] = any_sha
    if fmt4:
        pubdoc['deck2_sha'] = d2_sha
    if fmt5:
        pubdoc['deck3_sha'] = d3_sha
    if fmt6:
        pubdoc.update({'live_sha': lv_sha, 'places_sha': pl_sha})
    with open(os.path.join(r.pdir, 'commit.json'), 'w') as f:
        f.write(canon(pubdoc))
    print('Race %s created (bot level: %s).' % (a.race, level if level != 'choose' else 'Jeff chooses when he joins'))
    print('commitment  %s' % commit)
    print('data   %s\ndeck   %s\nengine %s' % (r.D.sha, r.D.deck_sha, esha))


def cmd_join(a):
    r = Race(a.race)
    r.load()
    if r.meta['phase'] != 'setup':
        sys.exit('race already started')
    try:
        key = serialization.load_pem_private_key(r.secret['pem'].encode(), None)
        pt = key.decrypt(b64d(a.blob), padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None))
        o = json.loads(pt)
        K = b64d(o['k'])
        E = b64d(o['e'])
        assert o.get('race') == a.race and len(K) == 32 and len(E) >= 16
    except Exception:
        r.seal_error('join')
        sys.exit('Setup blob rejected (could not decrypt or wrong race). Nothing was stored.')
    level = r.meta.get('level')
    if level == 'choose':
        level = o.get('level') if o.get('level') in LEVELS else 'medium'
        r.meta['level_commit'] = 'choose'
        r.meta['level'] = level
    r.secret['K'] = K.hex()
    r.secret['E'] = E.hex()
    os.makedirs(r._sp('jeff_blobs'), exist_ok=True)
    with open(os.path.join(r._sp('jeff_blobs'), 'setup.txt'), 'w') as f:
        f.write(a.blob.strip())
    with open(r._sp('secret.json'), 'w') as f:
        f.write(canon(r.secret))
    r.game = Game.initial(r.D, Rand(r.seed_eff()), a.race, level, rules=r.meta.get('rules', 'jn-rules-1'))
    names = r.meta.get('names')            # offline app profiles (19 Dec 2026): the player's name, from `new --name`
    if names:
        r.game.s['names'] = names
    r.meta['phase'] = 'running'
    jd = {'E_sha': sha(E), 'K_sha': sha(K), 'setup_blob_sha': sha(a.blob.strip()), 'level': level}
    if names:
        jd['names'] = names
    r.log('join', jd)
    r.log('state', {'digest': sha(canon(r.game.s)), 'now': r.game.s['now']})
    r.save()
    print('Jeff joined race %s against the %s bot. Both teams are at Nishi-Ōyama at 08:00 on day 1.' % (a.race, level))


def cmd_rekey(a):
    """Jeff lost his key (browser storage gone, no recovery code): accept a new one, sealed to the race's public key.
    Logged and counted in the public document, so a key change can never happen unseen."""
    r = Race(a.race)
    r.load()
    if r.meta['phase'] != 'running':
        sys.exit('A key can only be re-issued while the race is running.')
    try:
        key = serialization.load_pem_private_key(r.secret['pem'].encode(), None)
        o = json.loads(key.decrypt(b64d(a.blob), padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None)))
        K = b64d(o['k'])
        assert o.get('race') == a.race and o.get('rekey') is True and len(K) == 32
    except Exception:
        r.seal_error('rekey')
        sys.exit('Re-key blob rejected (could not decrypt or wrong race). Nothing was changed.')
    n = r.meta.get('rekeys', 0) + 1
    r.secret.setdefault('K0', r.secret['K'])
    r.secret['K'] = K.hex()
    with open(os.path.join(r._sp('jeff_blobs'), 'rekey-%d.txt' % n), 'w') as f:
        f.write(a.blob.strip())
    with open(r._sp('secret.json'), 'w') as f:
        f.write(canon(r.secret))
    r.meta['rekeys'] = n
    r.meta['queued'] = None
    r.log('rekey', {'n': n, 'K_sha': sha(K), 'blob_sha': sha(a.blob.strip())})
    r.save()
    print("Jeff's key re-issued (#%d). Run export so his view is sealed with the new key." % n)


def cmd_orders(a):
    r = Race(a.race)
    r.load()
    g = r.game
    if g is None or g.s['phase'] != 'running':
        sys.exit('race not running')
    aad = '%s|%s|orders' % (TAG, a.race)
    try:
        o = aes_dec(bytes.fromhex(r.secret['K']), a.blob, aad)
    except Exception:
        r.seal_error('orders-decrypt')
        sys.exit("Jeff's orders could not be decrypted (corrupted copy?). Nothing stored.")
    P = g.P('jeff')
    with open(os.path.join(r._sp('jeff_blobs'), '%s.txt' % int(o.get('seq', 0))), 'w') as f:
        f.write(a.blob.strip())
    if int(o.get('seq', 0)) <= P['oseq']:
        print("Jeff's orders blob is stale (sequence %s already processed). Ignored." % o.get('seq'))
        return
    try:
        ok, errs, warns = g.submit('jeff', o)
    except Exception:
        r.seal_error('orders-submit')
        ok, errs, warns = False, ['The referee hit an internal error checking these orders.'], []
    P['oseq'] = int(o['seq'])
    r.meta['jeff_errors'] = errs
    r.meta['jeff_warns'] = warns
    prev_q = r.meta.get('queued')
    r.meta['queued'] = None
    if ok:
        r.log('orders', {'pl': 'jeff', 't': P['decision_t'], 'seq': o['seq'],
                         'orders': {k: o[k] for k in ('plan', 'keep_plan', 'vote', 'keep', 'discard', 'respond', 'choose', 'live', 'to') if k in o},
                         'blob_sha': sha(a.blob.strip())})
        if 'plan' not in o and 'keep_plan' not in o and isinstance(o.get('plan_next'), list) and o['plan_next']:
            # a plan drafted alongside a card choice / vote / response: it starts at Jeff's next decision if that is a plan
            # on the same day and his current plan has nothing left after the activity he is in (so he is free again: right
            # away, when the ride, attempt or wait he is in ends, or after a morning vote when his day begins, 08:00 plus
            # any carry-over from arriving after 20:00)
            vote = o.get('vote') or []
            gone = [st.get('c') for st in o['plan_next'] if isinstance(st, dict) and st.get('op') == 'chal' and st.get('c') in vote]
            if gone:  # a challenge the team votes to remove may be gone after the vote: never queue a plan that relies on it
                r.meta['jeff_warns'] = list(warns) + ['Your drafted plan was not queued: it attempts %s, which you voted to remove, '
                                                      'so it could be gone after the vote. Send a plan when your day begins.'
                                                      % ', '.join('"%s"' % g.D.chals[c]['name'] for c in dict.fromkeys(gone))]
            else:
                q = {'seq': o['seq'], 'plan': o['plan_next'], 't': P['decision_t'], 'blob_sha': sha(a.blob.strip()),
                     # steps of Jeff's current plan still to run after the activity he is in (ride, attempt or wait)
                     'left': len(P['plan']) - (1 if P['mode'] in ('ride', 'chal', 'wait') else 0)}
                if 'vote' in o:
                    q['t_wake'] = P['decision_t'] + P['debt']
                r.meta['queued'] = q
        if r.meta['queued'] is None and prev_q and prev_q.get('deferred') and ('keep' in o or 'respond' in o) \
                and 'plan_next' not in o:
            # (24 Nov 2026) a second card choice or response at the same moment, sent without a draft of its own: the plan
            # drafted with the first one stays queued for the plan that follows (j6, Day 5 16:23: reward pick + stolen card)
            r.meta['queued'] = prev_q
        print("Jeff's orders accepted (seq %s)%s." % (o['seq'], ' with a plan to follow' if r.meta['queued'] else
                                                       ' (his drafted plan was not queued; the reason is in his view)'
                                                       if isinstance(o.get('plan_next'), list) and o['plan_next'] and 'plan' not in o
                                                       and 'keep_plan' not in o else ''))
    else:
        r.log('rejected', {'pl': 'jeff', 'seq': o['seq'], 'blob_sha': sha(a.blob.strip())})
        print("Jeff's orders were rejected; the reasons are in his encrypted view.")
    r.save()


def play_bot(r, g):
    """If the bot team owes a decision, make it (logged; re-derivable by verify.py)."""
    P = g.P('claude')
    if 'claude' not in g.s['awaiting'] or P['orders'] is not None or P['finished'] is not None:
        return False
    g2 = Game(r.D, Rand(r.seed_eff()), json.loads(canon(g.s)))
    orders = bot.turn(g2, r.meta['level'], r.bot_key())
    ok, errs, warns = g.submit('claude', orders)
    if not ok:
        raise RuntimeError('bot orders rejected after the engine check: %s' % errs)
    P['oseq'] += 1
    r.log('orders', {'pl': 'claude', 'bot': True, 't': P['decision_t'], 'seq': P['oseq'], 'orders': orders})
    return True


def queued_problem(P, q):
    """Why a drafted plan can't start at Jeff's current decision (None if it can)."""
    if q.get('left', 0) > 0:
        return 'Your drafted plan was not used: your current plan still had steps to run after that decision.'
    if P['need'] != 'plan':
        return 'Your drafted plan was not used: a card choice, vote or response came before your next plan.'
    if day_of(P['decision_t']) != day_of(q['t']) and not (q.get('t_wake') is not None and abs(P['decision_t'] - q['t_wake']) <= 0.01):
        return 'Your drafted plan was not used: your next move came on a later day.'
    return None


def try_queued(r, g):
    """Start the plan Jeff sent together with his last card choice / vote / response at his next decision, if that is a
    plan on the same day."""
    q = r.meta.get('queued')
    P = g.P('jeff')
    if not q or 'jeff' not in g.s['awaiting'] or P['orders'] is not None:
        return False
    if P['need'] == 'live':                  # rules 25: his attempt stopped for a choice; the draft waits for the plan after it
        return False
    if P['need'] in ('pick', 'respond') and abs(P['decision_t'] - q['t']) <= 0.01 and q.get('left', 0) <= 0:
        # (24 Nov 2026) another card choice or response came up at the same moment (two cards owed after one challenge,
        # or a stolen card): keep the draft for the plan after it instead of dropping it
        q['deferred'] = True
        return False
    r.meta['queued'] = None
    why = queued_problem(P, q)
    if why:
        r.meta['jeff_errors'] = [why]
        return False
    o = {'plan': q['plan'], 't': P['decision_t']}
    ok, errs, warns = g.submit('jeff', o)
    if not ok:
        r.meta['jeff_errors'] = ['Your drafted plan could not start: ' + '; '.join(errs)]
        return False
    r.meta['jeff_errors'], r.meta['jeff_warns'] = [], warns
    e = {'pl': 'jeff', 't': P['decision_t'], 'seq': q['seq'], 'orders': {'plan': q['plan']}, 'blob_sha': q['blob_sha'], 'followup': True}
    if int(P['oseq']) != int(q['seq']):
        # a draft kept across a later card choice: the log keeps Jeff's latest sequence number, and names the blob it came from
        e['seq'], e['blob_seq'] = P['oseq'], q['seq']
    r.log('orders', e)
    print("Jeff's drafted plan started (seq %s)." % q['seq'])
    return True


def cmd_requeue(a):
    """Queue again the plan Jeff drafted with his latest card choice / vote / response, when an earlier rule dropped it
    and he is still waiting for his next plan that day; `run` then starts it, logged as a follow-up of that sealed blob."""
    r = Race(a.race)
    r.load()
    g = r.game
    if g is None or g.s['phase'] != 'running':
        sys.exit('race not running')
    P = g.P('jeff')
    if r.meta.get('queued'):
        sys.exit('A drafted plan is already queued.')
    if 'jeff' not in g.s['awaiting'] or P['orders'] is not None:
        sys.exit('Jeff is not waiting for a decision, so there is nothing to start.')
    seq = int(a.seq)
    if seq != int(P['oseq']):
        sys.exit("Only the plan sent with Jeff's latest orders (seq %s) can be queued again." % P['oseq'])
    log = [json.loads(x) for x in open(r._sp('log.jsonl'))]
    mine = [e['data'] for e in log if e['kind'] == 'orders' and e['data'].get('pl') == 'jeff' and int(e['data'].get('seq', -1)) == seq]
    if not mine or any(d.get('followup') for d in mine):
        sys.exit('Those orders were not accepted, or their drafted plan already started.')
    bp = os.path.join(r._sp('jeff_blobs'), '%d.txt' % seq)
    blob = open(bp).read().strip()
    o = aes_dec(bytes.fromhex(r.secret['K']), blob, '%s|%s|orders' % (TAG, a.race))
    if 'plan' in o or 'keep_plan' in o or not isinstance(o.get('plan_next'), list) or not o['plan_next']:
        sys.exit('Those orders carried no drafted plan.')
    vote = o.get('vote') or []
    if any(isinstance(st, dict) and st.get('op') == 'chal' and st.get('c') in vote for st in o['plan_next']):
        sys.exit('That drafted plan attempts a challenge Jeff voted to remove; it is never queued.')
    q = {'seq': seq, 'plan': o['plan_next'], 't': mine[0]['t'], 'blob_sha': sha(blob)}
    why = queued_problem(P, q)
    if why:
        sys.exit(why)
    r.meta['queued'] = q
    r.log('requeue', {'seq': seq, 't': P['decision_t'], 'note': a.note})
    r.save()
    print("Jeff's drafted plan (seq %d) is queued again; `run` starts it." % seq)


def cmd_run(a):
    r = Race(a.race)
    r.load()
    g = r.game
    n0 = len(g.s['public'])
    try:
        for _ in range(5000):
            play_bot(r, g)
            g.advance()
            r.log('state', {'digest': sha(canon(g.s)), 'now': g.s['now'], 'awaiting': g.s['awaiting'], 'phase': g.s['phase']})
            if g.s['phase'] != 'running':
                break
            if try_queued(r, g):
                continue
            if not ('claude' in g.s['awaiting'] and g.P('claude')['orders'] is None):
                break
    except Exception:
        r.seal_error('advance')
        r.save()
        sys.exit('The referee hit an internal error while advancing (details sealed in errors.log).')
    r.save()
    for e in g.s['public'][n0:]:
        print('NEWS', fmt_t(e['t']), e['text'])
    if g.s['phase'] == 'finished':
        print('RACE FINISHED:', g.s['result'])
        write_result(r, g)
    print('AWAITING:', ', '.join(pl for pl in g.s['awaiting'] if g.P(pl)['orders'] is None) or '-')


def write_result(r, g, status=None):
    doc = results.result_doc(g, r.meta, status)
    out = os.path.join(r.pdir, 'docs', 'result.json')
    with open(out, 'w') as f:
        f.write(canon(doc))
    print('result record:', out)


def cmd_result(a):
    r = Race(a.race)
    r.load(check_engine=False)
    if r.game is None:
        sys.exit('race never started')
    if r.game.s['phase'] != 'finished' and not a.abandoned:
        sys.exit('race still running; pass --abandoned once it has been given up and revealed')
    write_result(r, r.game, 'abandoned' if r.game.s['phase'] != 'finished' else 'finished')


def cmd_export(a):
    r = Race(a.race)
    r.load()
    g = r.game
    r.meta['doc_v'] += 1
    v = r.meta['doc_v']
    d = os.path.join(r.pdir, 'docs')
    hdr = {k: r.meta[k] for k in ('commit', 'pubkey', 'data_sha', 'deck_sha', 'engine_sha', 'rules')}
    hdr.update({'log_head': r.meta['log_head'], 'log_n': r.meta['log_n'], 'v': v, 'race': a.race})
    if r.meta.get('rekeys'):
        hdr['rekeys'] = r.meta['rekeys']
    if g is None:
        pub = dict(hdr, phase='setup', level=r.meta.get('level'), news=[], result=None)
        with open(os.path.join(d, 'public.json'), 'w') as f:
            f.write(canon(pub))
        r.save()
        print('export v%d (setup phase): public %d bytes' % (v, len(canon(pub))))
        print(os.path.join(d, 'public.json'))
        return
    pub = g.public()
    pub.update(hdr)
    pub['awaiting'] = [pl for pl in g.s['awaiting'] if g.P(pl)['orders'] is None]
    jv = g.view('jeff')
    own = g.att_hidden()         # rules 26: what the public doc leaves out of his own team, news and curses comes with his view
    me = jv['teams']['jeff']
    for k in ('board', 'teams', 'mirror', 'apprentice_on') + (() if own else ('effects', 'news')):
        jv.pop(k, None)          # these are in the public doc already
    jv['oseq'] = g.P('jeff')['oseq']
    PJ = g.P('jeff')
    jv['mine'] = {'hand': list(PJ['hand']), 'pass': PJ['pass'], 'triple': PJ['triple'],   # Jeff's own cards (private)
                  **{k: list(PJ[k]) for k in ('mults', 'luckies') if PJ.get(k)}}
    if own:
        jv['mine'].update({k: me[k] for k in ('where', 'stats', 'once', 'tried', 'debt', 'apprentice', 'need', 'awaiting')})
    jv['errors'] = r.meta.get('jeff_errors') or []
    jv['warnings'] = r.meta.get('jeff_warns') or []
    jdoc = {'v': v, 'race': a.race, 'ct': aes_enc(bytes.fromhex(r.secret['K']), jv, '%s|%s|jeffdoc' % (TAG, a.race))}
    for name, doc in (('public', pub), ('jeff', jdoc)):
        s = canon(doc)
        with open(os.path.join(d, '%s.json' % name), 'w') as f:
            f.write(s)
        with open(os.path.join(d, '%s.v%03d.json' % (name, v)), 'w') as f:
            f.write(s)
    r.log('export', {'v': v, 'public_sha': sha(canon(pub)), 'jeff_sha': sha(canon(jdoc))})
    r.save()
    print('export v%d: public %d bytes, jeff %d bytes (encrypted); log head %s n=%d' % (
        v, len(canon(pub)), len(canon(jdoc)), r.meta['log_head'][:16], r.meta['log_n']))
    print(os.path.join(d, 'public.json'))
    print(os.path.join(d, 'jeff.json'))


def cmd_reveal(a):
    r = Race(a.race)
    r.load(check_engine=False)
    if r.game.s['phase'] != 'finished' and not a.force:
        sys.exit('race still running; use --force only if the race is abandoned')
    want = r.meta.get('engine_now', r.meta['engine_sha'])
    src = None
    for name in sorted(os.listdir(r.dir)):
        p = os.path.join(r.dir, name)
        if name.startswith('engine_v') and os.path.isdir(p) and engine_sha(p) == want:
            src = p
    if src is None and engine_sha() == want:
        src = HERE
    if src is None:
        sys.exit('No copy of the engine in force (%s) was found; a verifiable bundle cannot be built.' % want[:12])
    r.log('reveal', {'phase': r.game.s['phase'], 'result': r.game.s['result']})
    r.save()
    out = os.path.join(r.dir, 'audit')
    if os.path.exists(out):
        shutil.rmtree(out)
    os.makedirs(out)
    for f in ('secret.json', 'state.json', 'log.jsonl'):
        shutil.copy(r._sp(f), os.path.join(out, f))
    if os.path.exists(r._sp('jeff_blobs')):
        shutil.copytree(r._sp('jeff_blobs'), os.path.join(out, 'jeff_blobs'))
    if os.path.exists(r._sp('errors.log')):
        shutil.copy(r._sp('errors.log'), os.path.join(out, 'errors.log'))
    shutil.copytree(os.path.join(r.pdir, 'docs'), os.path.join(out, 'docs'))
    shutil.copy(os.path.join(r.pdir, 'commit.json'), os.path.join(out, 'commit.json'))
    if os.path.isdir(os.path.join(r.dir, 'engine_v1')):
        shutil.copytree(os.path.join(r.dir, 'engine_v1'), os.path.join(out, 'engine_v1'))
    os.makedirs(os.path.join(out, 'engine'))
    for f in ENGINE_FILES:
        shutil.copy(os.path.join(src, f), os.path.join(out, 'engine', f))
    for f in ('ref.py', 'verify.py', 'results.py'):
        if os.path.exists(os.path.join(HERE, f)):
            shutil.copy(os.path.join(HERE, f), os.path.join(out, 'engine', f))
    os.makedirs(os.path.join(out, 'data'))
    for f in DATA_FILES + ('powerups.json',):
        shutil.copy(os.path.join(ROOT, 'data', f), os.path.join(out, 'data', f))
    if r.meta.get('patch_sha'):
        shutil.copy(os.path.join(ROOT, 'data', 'chal_patch.json'), os.path.join(out, 'data', 'chal_patch.json'))
    if r.meta.get('any_sha'):
        shutil.copy(os.path.join(ROOT, 'data', 'any_chals.json'), os.path.join(out, 'data', 'any_chals.json'))
    if r.meta.get('deck2_sha'):
        shutil.copy(os.path.join(ROOT, 'data', 'deck2.json'), os.path.join(out, 'data', 'deck2.json'))
    if r.meta.get('deck3_sha'):
        shutil.copy(os.path.join(ROOT, 'data', 'deck3.json'), os.path.join(out, 'data', 'deck3.json'))
    if r.meta.get('live_sha'):
        for f in ('live.json', 'places.json'):
            shutil.copy(os.path.join(ROOT, 'data', f), os.path.join(out, 'data', f))
    zp = shutil.make_archive(os.path.join(r.dir, 'jljn-%s-audit' % a.race), 'zip', out)
    print('audit bundle:', zp)


def cmd_backup(a):
    """Sealed backup as JSON chunk files under races/<race>/backup/<what>/. Since 19 Nov 2026 they are not written to the
    race page's DB: build/bk_single.py joins them into one file, which is uploaded to the backup store artifact and
    indexed in DB doc bkidx/all (project doc jn-backups.md). Contents need not be read."""
    import io
    import tarfile
    r = Race(a.race)
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode='w:gz') as tf:
        if a.what == 'static':
            for rel in ['engine/%s' % f for f in ENGINE_FILES + ('ref.py', 'verify.py', 'results.py')] + \
                       ['data/%s' % f for f in DATA_FILES + ('powerups.json', 'chal_patch.json', 'any_chals.json', 'deck2.json', 'deck3.json', 'live.json', 'places.json')] + \
                       ['page/race.template.html', 'page/race.live_v56.html', 'page/rplan_ref.py', 'build/any_chals.py', 'build/deck2.py',
                        'build/deck2_extra.json', 'build/deck2_any.json', 'build/deck2_tune.json', 'build/deck3.py', 'build/page23.py', 'build/live.py', 'build/places.py', 'build/osm_fetch.py']:
                if os.path.exists(os.path.join(ROOT, rel)):
                    tf.add(os.path.join(ROOT, rel), arcname=rel)
        else:
            tf.add(r.dir, arcname='races/' + a.race,
                   filter=lambda ti: None if ('/backup' in ti.name or '/audit' in ti.name or ti.name.endswith('.zip')
                                              or re.search(r'\.v\d+\.json$', ti.name)) else ti)
    raw = buf.getvalue()
    b = b64e(raw)
    size = 180000
    chunks = [b[i:i + size] for i in range(0, len(b), size)]
    out = os.path.join(r.dir, 'backup', a.what)
    os.makedirs(out, exist_ok=True)
    for f in os.listdir(out):
        os.remove(os.path.join(out, f))
    for i, c in enumerate(chunks):
        pth = os.path.join(out, '%s-%d.json' % (a.what, i))
        with open(pth, 'w') as f:
            f.write(canon({'race': a.race, 'what': a.what, 'i': i, 'n': len(chunks), 'sha': sha(raw), 'b64': c}))
        print(pth)
    print('backup %s: %d bytes gz, %d chunk(s), sha %s' % (a.what, len(raw), len(chunks), sha(raw)[:16]))


def replay_check(r):
    """Replay the whole log with the engine now on disk; compare every state digest. Prints nothing private."""
    log = [json.loads(l) for l in open(r._sp('log.jsonl'))]
    S_eff = r.seed_eff()
    g = None
    n_states = bad = 0
    for e in log:
        if g is not None:
            g = Game(r.D, Rand(S_eff), json.loads(canon(g.s)))
        k, d = e['kind'], e['data']
        if k == 'join':
            g = Game.initial(r.D, Rand(S_eff), r.rid, r.meta.get('level'), rules=r.meta.get('rules', 'jn-rules-1'))
            if d.get('names'):
                g.s['names'] = d['names']
        elif k == 'orders':
            o = dict(d['orders'])
            o['t'] = d['t']
            okk, errs, warns = g.submit(d['pl'], o)
            if not okk:
                bad += 1
            if d['pl'] == 'jeff':
                g.P('jeff')['oseq'] = int(d['seq'])
            else:
                g.P('claude')['oseq'] += 1
        elif k == 'rejected':
            g.P(d['pl'])['oseq'] = int(d['seq'])
        elif k == 'state':
            if n_states > 0:
                g.advance()
            if sha(canon(g.s)) != d['digest']:
                bad += 1
            n_states += 1
        elif k == 'engine':
            g.announce(d['t'], 'rules', d['note'])
            g.s.update(d.get('set') or {})
            if hasattr(g, 'after_rules'):
                g.after_rules(d['t'])
        elif k == 'dropplan':
            g.announce(d['t'], 'referee', d['note'])
            g.P(d['pl'])['plan'] = []
    return bad == 0, n_states


def cmd_dropplan(a):
    """Referee correction, agreed with Jeff: clear the steps left in a team's plan (e.g. a step a page bug built wrongly)
    while that team is waiting for a decision. Logged, announced, and re-applied by verify.py."""
    r = Race(a.race)
    r.load()
    g = r.game
    if g is None or g.s['phase'] != 'running':
        sys.exit('race not running')
    pl = a.player
    P = g.P(pl)
    if pl not in g.s['awaiting'] or P['orders'] is not None:
        sys.exit('%s is not waiting for a decision.' % NAMES[pl])
    if not P['plan']:
        sys.exit('%s has no plan steps left.' % NAMES[pl])
    n = len(P['plan'])
    t = P['decision_t']
    g.announce(t, 'referee', a.note)
    P['plan'] = []
    r.log('dropplan', {'pl': pl, 't': t, 'n': n, 'note': a.note})
    r.save()
    print('Cleared %d plan step(s) of %s. Announced: %s' % (n, NAMES[pl], a.note))


def cmd_rules(a):
    """Switch to the engine now on disk mid-race, after proving it replays history identically."""
    r = Race(a.race)
    r.load(check_engine=False)
    g = r.game
    old = r.meta.get('engine_now', r.meta['engine_sha'])
    new = engine_sha()
    if new == old and not a.settings:
        sys.exit('The engine on disk is the one already in force (use --settings to change settings only).')
    if new != old and a.settings:
        sys.exit('The engine on disk has changed; switch it without --settings.')
    ok, n = replay_check(r)
    if not ok:
        sys.exit('Replaying the log with the new engine changes history; switch refused.')
    if new != old:
        snap_engine(r)
    t = min([g.P(p)['decision_t'] for p in g.s['awaiting']] or [g.s['now']])
    sets = {}
    for kv in (a.set or []):
        k, _, v = kv.partition('=')
        try:
            sets[k] = json.loads(v)
        except ValueError:
            sets[k] = v
    for kv in (a.set_file or []):
        k, _, path = kv.partition('=')
        sets[k] = json.load(open(path))
    g.announce(t, 'rules', a.note)
    g.s.update(sets)
    if hasattr(g, 'after_rules'):
        g.after_rules(t)
    r.meta['engine_now'] = new
    if a.settings and not sets:
        sys.exit('Nothing to change: give --set or --set-file.')
    r.log('engine', {'engine_sha': new, 'prev': old, 'note': a.note, 't': t, 'set': sets})
    r.save()
    if new == old:
        print('Settings changed (%s), engine %s unchanged, after replaying %d state digests. Announced: %s' % (', '.join(sorted(sets)), new[:12], n, a.note))
    else:
        print('Engine switched %s -> %s after replaying %d state digests unchanged. Announced: %s' % (old[:12], new[:12], n, a.note))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    for name in ('new', 'join', 'orders', 'run', 'export', 'reveal', 'backup', 'result', 'rules', 'rekey', 'requeue', 'dropplan'):
        p = sub.add_parser(name)
        p.add_argument('--race', required=True)
        if name in ('join', 'orders', 'rekey'):
            p.add_argument('--blob')
            p.add_argument('--doc-file', help='DB document saved by ArtifactData (out_dir); blob read from it')
        if name == 'orders':
            p.add_argument('--player', default='jeff', choices=('jeff',))
        if name == 'new':
            p.add_argument('--level', default='choose', help='bot level: easy, medium, hard, or choose (Jeff picks)')
            p.add_argument('--name', help='the player\'s name in this race (offline app profiles); default Jeff')
        if name == 'result':
            p.add_argument('--abandoned', action='store_true')
        if name == 'reveal':
            p.add_argument('--force', action='store_true')
        if name == 'backup':
            p.add_argument('--what', choices=('static', 'race'), default='race')
        if name == 'dropplan':
            p.add_argument('--player', default='jeff', choices=('jeff', 'claude'))
            p.add_argument('--note', required=True)
        if name == 'requeue':
            p.add_argument('--seq', required=True)
            p.add_argument('--note', required=True)
        if name == 'rules':
            p.add_argument('--note', required=True)
            p.add_argument('--set', action='append', help='state setting switched on with the new rules, key=json')
            p.add_argument('--set-file', action='append', help='state setting from a JSON file, key=path')
            p.add_argument('--settings', action='store_true', help='change settings only; the engine on disk must be the one in force')
    a = ap.parse_args()
    if getattr(a, 'doc_file', None):
        doc = json.load(open(a.doc_file))
        doc = doc.get('data', doc) if isinstance(doc.get('data'), dict) else doc
        if doc.get('race') not in (None, a.race):
            sys.exit('That document belongs to race %s, not %s.' % (doc.get('race'), a.race))
        a.blob = doc['blob']
    {'new': cmd_new, 'join': cmd_join, 'orders': cmd_orders, 'run': cmd_run, 'export': cmd_export,
     'reveal': cmd_reveal, 'backup': cmd_backup, 'result': cmd_result, 'rules': cmd_rules, 'rekey': cmd_rekey,
     'requeue': cmd_requeue, 'dropplan': cmd_dropplan}[a.cmd](a)


if __name__ == '__main__':
    main()
