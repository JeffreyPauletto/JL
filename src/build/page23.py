"""Race page for rules 23 (18 Dec 2026): the live page (Version 56, page/race.live_v56.html, rebuilt from a full copy
of Version 55 plus Version 56's one edit) with the doubled decks' data and the page logic for the new card kinds.
Writes page/race.html. Every inline script must parse."""
import json, os, re, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'engine'))
from game import Data, RULES_VERSION  # noqa: E402

D = Data(ROOT)
s = open(os.path.join(ROOT, 'page', 'race.live_v56.html'), encoding='utf-8').read()


def rep(old, new, cnt=1):
    global s
    n = s.count(old)
    assert n == cnt, (n, old[:100])
    s = s.replace(old, new)


def const(name, fn):
    global s
    m = re.search(r'\nconst %s=(.*?);\n' % name, s, re.S)
    assert m, name
    obj = json.loads(m.group(1))
    obj = fn(obj)
    s = s[:m.start(1)] + json.dumps(obj, ensure_ascii=False, separators=(',', ':')) + s[m.end(1):]


def add_ch(CH):
    for cid, c in D.deck3['extra'].items():
        CH[cid] = {k: c[k] for k in ('name', 'text', 'reward', 'where', 'attempt', 'p', 'retry', 'water', 'source') if k in c}
    for c in D.deck3['any']['challenges']:
        CH[c['id']] = {k: c[k] for k in ('name', 'text', 'reward', 'where', 'attempt', 'p', 'retry', 'slot') if k in c}
    return CH


def add_ct(CT):
    CT.update(D.deck3['types'])
    return CT


def upd_c(C):
    C['RULES'] = RULES_VERSION
    return C


const('CH', add_ch)
const('CT', add_ct)
const('C', upd_c)

JS_HELPERS = r"""
// rules 23 (deck3): card conditions shared by Unlock cards ('cond'), Shinkansen cards ('frm') and 2x Reward ('in')
function prefFits(cond,p,OU){if(!cond||cond==='any')return true;if(cond==='opp'){const b=BOT();return !!(b&&b.unlocked.includes(p))||!!(OU&&OU.has(p))}
  if(cond==='landlocked')return !!PF[p][2];if(cond==='kanto')return !!PF[p][3];if(cond.startsWith('ends_'))return PF[p][4]===cond.slice(5);
  if(cond.startsWith('region:'))return cond.slice(7).split('|').includes(PF[p][5]);return false}
function condPhrase(cond){if(cond.startsWith('ends_'))return 'in a prefecture ending in '+cond.slice(5).toUpperCase();if(cond.startsWith('region:'))return 'in '+cond.slice(7).split('|').join(' or ');return cond}
function condRefusal(cond,p){if(cond==='opp')return 'The bot has not unlocked '+pn(p);if(cond==='landlocked')return pn(p)+' is not landlocked';if(cond==='kanto')return pn(p)+' is not in Kanto';
  if(cond.startsWith('ends_'))return pn(p)+' does not end in '+cond.slice(5).toUpperCase();return pn(p)+' is not '+condPhrase(cond)}
function frmTxt(f){const old={opp:'from an opponent prefecture',landlocked:'from a landlocked prefecture',ends_i:'from a prefecture ending in I'};if(old[f])return old[f];
  const t=Object.values(CT).find(x=>x.kind==='sk'&&x.frm===f);return t?t.name.replace(/^Shinkansen: unlimited /,''):'from '+condPhrase(f)}
function deck3On(){return !!(S.pub&&S.pub.deck3)}
function lateExtra(){return 60*effectsOn('jeff','late').length}
"""
rep("function skBoardOk(cfg,p){", JS_HELPERS.lstrip('\n') + "function skBoardOk(cfg,p){")
rep("if(cfg.frm==='ends_i')return PF[p][4]==='i';return true}", "if(cfg.frm==='ends_i')return PF[p][4]==='i';return prefFits(cfg.frm,p)}")
rep("""    if(ty.cond==='opp'&&!bot.unlocked.includes(here)&&!(OU&&OU.has(here)))return 'The bot has not unlocked '+pn(here)+'.';
    if(ty.cond==='landlocked'&&!PF[here][2])return pn(here)+' is not landlocked.';
    if(ty.cond==='kanto'&&!PF[here][3])return pn(here)+' is not in Kanto.'}
  if(ty.id==='triple'&&PF[here][4]!=='e')return '3x Reward only works in a prefecture ending in E (Iwate, Mie, Ehime).';""",
    """    if(!prefFits(ty.cond,here,OU))return condRefusal(ty.cond,here)+'.'}
  if(ty.id==='triple'&&PF[here][4]!=='e')return '3x Reward only works in a prefecture ending in E (Iwate, Mie, Ehime).';
  if(ty.mult&&!prefFits(ty.in,here))return ty.name+' only works '+(ty.where_txt||condPhrase(ty.in))+'.';""")
rep("""      if(ct.frm==='ends_i'&&PF[here][4]!=='i')return {err:'This pass needs you to board in a prefecture ending in I.',dep,arr};pa.t0=dep}""",
    """      if(ct.frm==='ends_i'&&PF[here][4]!=='i')return {err:'This pass needs you to board in a prefecture ending in I.',dep,arr};
      if(ct.frm&&!['opp','landlocked','ends_i'].includes(ct.frm)&&!prefFits(ct.frm,here))return {err:'This pass needs you to board '+condPhrase(ct.frm)+'.',dep,arr};pa.t0=dep}""")
rep("if(ty.cond==='kanto')return !!PF[K][3];return true}", "if(ty.cond==='kanto')return !!PF[K][3];return prefFits(ty.cond,K)}")
rep("(ty.cond==='opp'?'The bot has not unlocked '+pn(K):ty.cond==='landlocked'?pn(K)+' is not landlocked':pn(K)+' is not in Kanto')",
    "condRefusal(ty.cond,K)", 2)
rep("t=d*DAY+C.T_START+(firstNight?(me.debt||0):0);", "t=d*DAY+C.T_START+(firstNight?((me.debt||0)+lateExtra()):0);", 2)
rep("function wakeT(V){return V&&V.need==='vote'?V.t+((ME()||{}).debt||0):0}", "function wakeT(V){return V&&V.need==='vote'?V.t+((ME()||{}).debt||0)+lateExtra():0}")
rep("const UNL_ORDER={opp:0,landlocked:1,kanto:2,any:3};",
    "const UNL_ORDER={opp:0,landlocked:1,kanto:2,'region:Tohoku':2,'region:Kyushu':2,'region:Kansai':2,'region:Chubu':2,'region:Chugoku|Shikoku':2,ends_a:2.5,any:3};")
# route planner: 15-minute row and 15/90 card combos, the new unlimited cards (only in races on the doubled decks)
rep("const RP_COMBO={};(function(){const v=[30,45,60];", "const RP_COMBO={},RP_COMBO3={};[[RP_COMBO,[30,45,60]],[RP_COMBO3,[15,30,45,60,90]]].forEach(([RP_COMBO,v])=>{")
rep("rec(0,C.HAND_MAX,[],0)})();", "rec(0,C.HAND_MAX,[],0)});")
rep("function rpCards(m){const cs=RP_COMBO[m]||[];", "function rpCards(m){const cs=(deck3On()?RP_COMBO3:RP_COMBO)[m]||[];")
rep("RP_MINS.map(m=>({k:'m'+m,", "(deck3On()?[15].concat(RP_MINS):RP_MINS).map(m=>({k:'m'+m,")
rep("[['opp','sk_opp'],['landlocked','sk_land'],['ends_i','sk_i']].map(([f,id])=>",
    "[['opp','sk_opp'],['landlocked','sk_land'],['ends_i','sk_i']].concat(deck3On()?[['region:Chubu','sk_chubu'],['region:Kyushu','sk_kyushu'],['ends_o','sk_o']]:[]).map(([f,id])=>")
rep("...[...hand.frm].map(f=>'unlimited '+({opp:'from an opponent prefecture',landlocked:'from a landlocked prefecture',ends_i:'from a prefecture ending in I'})[f])",
    "...[...hand.frm].map(f=>'unlimited '+frmTxt(f))")
# rules tab
rep("""  (S.pub&&S.pub.deck2?'<p><b>Challenge deck.</b> 90 challenges: the 45 from the show plus 45 more (30 made up for this game, 15 adapted from kinds of challenge in earlier Jet Lag seasons). None averages more than 3 hours at a typical station.</p>':'')+""",
    """  (S.pub&&S.pub.deck2?(deck3On()?'<p><b>Challenge deck.</b> 180 challenges: the 45 from the show plus 135 more (45 from rules 11, of which 30 were made up for this game and 15 adapted from kinds of challenge in earlier Jet Lag seasons; and 90 made up for this game in rules 23, 21 of them at named places). None averages more than 3 hours at a typical station. 16 Anywhere challenges.</p>'+
    '<p><b>Power-up deck.</b> 120 cards, 39 kinds: the 23 from the show plus 16 made up for this game. New Shinkansen cards: 15 and 90 minutes, and unlimited from a Chubu prefecture, a Kyushu prefecture or a prefecture ending in O. New Unlock cards: a Tohoku, Kyushu, Kansai, Chubu, or Chugoku or Shikoku prefecture, or one ending in A. 2x Reward: draw twice the cards and keep two, in a prefecture ending in O. Lucky Charm: your next attempt has one and a half times the chance per try (at most 95%). Curses: Butterfingers (half the chance per try on the other team’s next attempt), the Late Start (their next day starts an hour late) and the Lost Ticket (they lose their Shinkansen pass, or else a Shinkansen card).</p>':'<p><b>Challenge deck.</b> 90 challenges: the 45 from the show plus 45 more (30 made up for this game, 15 adapted from kinds of challenge in earlier Jet Lag seasons). None averages more than 3 hours at a typical station.</p>'):'')+""")
open(os.path.join(ROOT, 'page', 'race.html'), 'w', encoding='utf-8').write(s)
for i, js in enumerate(re.findall(r'<script>(.*?)</script>', s, re.S)):
    with tempfile.NamedTemporaryFile('w', suffix='.js', delete=False) as f:
        f.write(js)
    r = subprocess.run(['node', '--check', f.name], capture_output=True, text=True)
    os.unlink(f.name)
    if r.returncode:
        raise SystemExit('script %d does not parse:\n%s' % (i, r.stderr[:1500]))
print('race.html %d KB' % (len(s.encode()) // 1024))
