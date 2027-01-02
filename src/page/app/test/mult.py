"""Reward cards on the page (app 1.16): planned, on, adding up, and the late share.   python3 page/app/test/mult.py h1      PORT=8772 OUT=/tmp/ui"""
import asyncio, copy, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lab import Lab
from live import SET
OUT = os.environ.get('OUT', '/tmp/ui'); ok = True
def check(w, c, x=''):
    global ok; ok &= bool(c); print('PASS' if c else 'FAIL', w, '' if c else x)
async def main(r):
    async with Lab(int(os.environ.get('PORT', 8772)), 412, 860, 'light', 1, True) as L:
        g = L.pg
        base = next(s for s in json.load(open('/tmp/lab/states_%s.json' % r))[6:] if s.get('V') and s['V']['need'] == 'plan' and s['pub']['phase'] == 'running' and s['V']['t'] % 1440 < 700)
        him = await g.evaluate("ST.findIndex(s=>s[0]==='Himeji'||s[1]==='Himeji')"); hy = await g.evaluate("i=>spref(i)", him)
        def state(hand, mults, need='plan', pick=None):
            s = copy.deepcopy(base); s['pub']['mult_stack'] = True; s['pub']['rules'] = 'jn-rules-27'
            for T in (s['pub']['teams']['jeff'], s['V'].get('mine') or {}): T.update({'at': him} if 'at' in T else {})
            s['pub']['teams']['jeff']['at'] = him; s['pub']['teams']['jeff']['unlocked'] = [p for p in s['pub']['teams']['jeff']['unlocked'] if p != hy]
            s['V']['mine'].update({'hand': hand, 'triple': (mults or [None])[-1], 'where': {'mode': 'await', 'at': him}}); s['V']['plan'] = []
            if mults: s['V']['mine']['mults'] = mults
            s['V'].update({'need': need, 'pick': pick}); return s
        show = lambda s: g.evaluate(SET, [s, None, False])
        await show(state(['double#1', 'double#2', 'sk30#1'], []))
        cid = await g.evaluate("S.pub.board.find(c=>CH[c].reward&&optionsAt(c,S.pub.teams.jeff.at).length)"); n = await g.evaluate("c=>CH[c].reward", cid); print('   ', cid, n)
        await g.evaluate("c=>{S.plan=[{op:'play',card:'double#1'},{op:'play',card:'double#2'}];renderPlan();S.selC=c;S.tool='chal';renderTool()}", cid)
        T = await g.evaluate("$('planPanel').innerText"); check('planned: the second card says 3x', 'pays 2x' in T and 'pays 3x' in T, T)
        await g.evaluate("c=>{const o=optionsAt(c,S.pub.teams.jeff.at)[0];addChal(S.proj.end,{op:'chal',c,site:o[0],until:bounds(S.proj.end.t)[1]})}", cid)
        T = await g.evaluate("$('planPanel').innerText"); check('planned: what the challenge pays', '%d cards, keep 3' % (3 * n) in T, T); await g.screenshot(path=OUT + '/m_plan.png', full_page=True)
        R = await g.evaluate("S.proj.recs.map(r=>[r.st.op,r.x,r.err])"); check('no step refused', all(x[2] is None for x in R), R); check('used up by it', await g.evaluate("S.proj.end.mu.length") == 0)
        await show(state(['sk30#1'], ['double#1', 'double#2'])); D = await g.evaluate("c=>{const E=S.proj.end;return [chalDo(c,E,chalState(c,E,true)).replace(/<[^>]+>/g,' '),cardsHtml().replace(/<[^>]+>/g,' ')]}", cid)
        check('on: the challenge says 3x', 'make it  3x  here: draw %d, keep 3' % (3 * n) in D[0], D[0][:200]); check('on: the hand says so', '2x Reward, 2 cards' in D[1] and 'ending in O pays 3x' in D[1], D[1][:300])
        await show(state(['sk30#1'], ['triple#1'])); D = await g.evaluate("c=>{const E=S.proj.end;return [chalDo(c,E,chalState(c,E,true)),cardsHtml()].map(x=>x.replace(/<[^>]+>/g,' '))}", cid); check('a 3x Reward on, in Hyogo: nothing extra here, still on', 'make it' not in D[0] and 'ending in E pays 3x' in D[1], D)
        await show(state(['sk30#1', 'lucky#1'], [], 'pick', {'drawn': ['un_a#1', 'sk60#1', 'toxic#1'][:3], 'n': 1, 'why': 'the rest of your 3x reward for "%s"' % (await g.evaluate("c=>CH[c].name", cid)), 'back': {'reason': 'x', 'opts': None}}))
        T = await g.evaluate("$('decide').innerText"); check('the late share', 'The rest of your 3x reward for “' in T and 'Keep one card' in T, T[:300]); await g.screenshot(path=OUT + '/m_late.png')
        # Lucky Charms and Butterfingers (app 1.17)
        def luck(hand, on, curses, stack=True):
            s = state(hand, []); s['pub']['luck_stack'] = stack
            if on: s['V']['mine']['luckies'] = on
            s['V']['effects'] = s['pub']['effects'] = [{'kind': 'butter', 'by': 'claude', 'on': 'jeff', 't': 1}] * curses; return s
        strip = "x=>x.replace(/<[^>]+>/g,'').replace(/\\s+/g,' ')"
        await show(luck(['lucky#1', 'lucky#2'], [], 0)); await g.evaluate("S.plan=[{op:'play',card:'lucky#1'},{op:'play',card:'lucky#2'}];renderPlan()"); T = await g.evaluate("$('planPanel').innerText")
        check('planned: one charm, then two', 'has one and a half times the usual chance' in T and 'has twice the usual chance' in T, T); await g.evaluate("S.selC='%s';S.tool='chal';renderTool()" % cid)
        D = await g.evaluate("c=>[chalDo(c,S.proj.end,null),cardsHtml()].map(%s)" % strip, cid); check('the challenge and the hand say so', all('2 Lucky Charms: each try of your next attempt has twice the usual chance (at most 95%)' in x for x in D), D); await g.screenshot(path=OUT + '/m_luck.png', full_page=True)
        for on, c, want in ((['lucky#1'] * 3, 0, '3 Lucky Charms: each try of your next attempt has two and a half times'), (['lucky#1'], 1, 'Lucky Charm and Curse of Butterfingers: each try of your next attempt has three quarters of'),
                            ([], 2, '2 Curses of Butterfingers: each try of your next attempt has a third of'), (['lucky#1'] * 2, 1, '2 Lucky Charms and Curse of Butterfingers: each try of your next attempt has just')):
            await show(luck(['sk30#1'], on, c)); D = await g.evaluate("(%s)(cardsHtml())" % strip); check('%d on, %d against' % (len(on), c), want in D, D[:300])
        # page and engine make the same of every mix
        P = await g.evaluate("[0,1,2,3].map(n=>[0,1,2,3].map(b=>{S.V.effects=Array(b).fill({kind:'butter',on:'jeff'});return luckX(n)}))")
        check('the same sums as the referee', P == [[round((1 + .5 * n) / (1 + b), 4) for b in range(4)] for n in range(4)], P)
        H = await g.evaluate("(()=>{const h=[...document.querySelectorAll('script')].length;return typeof multStack==='function'&&multStack()})()"); check('rules 27 recognised', H)
        check('no script errors', not L.errs, L.errs[:2]); print('PASS' if ok else 'FAIL')
asyncio.run(main(sys.argv[1]))
