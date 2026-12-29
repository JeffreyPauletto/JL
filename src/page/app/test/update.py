"""An app update in the middle of a race (29 Dec 2026): starts a race in the old build, plays some turns, swaps in the new build,
taps "Update now", plays the race on to its end under its own rules and verifies it; then a new race, offline.
    python3 page/app/test/update.py <old build dir> <new build dir> [turns] [level]"""
import asyncio, os, shutil, subprocess, sys, tempfile, time
from playwright.async_api import async_playwright
OLD, NEW = sys.argv[1:3]; N = int(sys.argv[3]) if len(sys.argv) > 3 else 14; LEVEL = sys.argv[4] if len(sys.argv) > 4 else 'medium'
PORT = 8790


def put(src, site):
    for f in os.listdir(site):
        p = os.path.join(site, f); shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
    for f in os.listdir(src):
        if f in ('photos', 'src', '.git'):
            continue
        s, d = os.path.join(src, f), os.path.join(site, f)
        shutil.copytree(s, d) if os.path.isdir(s) else shutil.copy(s, d)


async def idle(g, t=120):
    t0 = time.time()
    while time.time() - t0 < t:
        try:
            st = await g.evaluate("({busy:APP.busy,ready:APP.ready,err:APP.err})")
            if st['err'] or (st['ready'] and not st['busy']):
                return st
        except Exception:
            pass
        await asyncio.sleep(.1)
    return {'err': 'timeout'}
STEP = "async()=>{const d=await wcall('bot_orders',{race:APP.race,key_b64:S.keyB64});await S.db.doc('race/orders').set(d)}"


async def play(g, n):
    k = 0
    while k < n and await g.evaluate("S.pub.phase") == 'running':
        await g.wait_for_function("S.V&&myTurn()", timeout=60000)
        await g.evaluate("typeof lpStop==='function'&&lpStop()"); await g.evaluate(STEP); await asyncio.sleep(.05); r = await idle(g); k += 1
        if r['err']:
            print('ERR', r); return k
    return k


async def main():
    site = tempfile.mkdtemp(prefix='jnupd'); prof = tempfile.mkdtemp(prefix='jnprof'); put(OLD, site)
    srv = subprocess.Popen([sys.executable, '-m', 'http.server', str(PORT), '-d', site], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    await asyncio.sleep(1)
    try:
        async with async_playwright() as p:
            c = await p.chromium.launch_persistent_context(prof, viewport={'width': 412, 'height': 860}, is_mobile=True, has_touch=True)
            g = await c.new_page(); errs = []; g.on('pageerror', lambda e: errs.append(str(e)))
            url = 'http://localhost:%d/' % PORT
            await g.goto(url); print('old build', await idle(g), await g.evaluate("APP.version")); await g.evaluate("navigator.serviceWorker.ready.then(()=>1)")
            await g.evaluate("newRace()"); await g.wait_for_timeout(400); await idle(g); await g.wait_for_timeout(300); await g.tap('[data-join=%s]' % LEVEL); await g.wait_for_timeout(300); await idle(g)
            print('turns before', await play(g, N), await g.evaluate("[S.pub.rules,fmtT(S.pub.now),ME().unlocked.length]"))
            put(NEW, site); await g.reload(); await idle(g); await g.wait_for_function("!!APP.update", timeout=90000); print('update waits; still', await g.evaluate("APP.version"))
            await g.tap('#appMenuBtn'); await g.wait_for_timeout(300)
            async with g.expect_navigation(timeout=60000):
                await g.tap('#apUpdate')
            await idle(g); t0 = time.time(); await g.wait_for_function("S.pub&&(S.V||S.pub.phase!=='running')", timeout=120000); print('race open after %.1f s' % (time.time() - t0)); await g.wait_for_timeout(300); print('after', await g.evaluate("APP.version"), await g.evaluate("[S.pub.rules,!!S.pub.live,liveOn(),fmtT(S.pub.now),S.pub.phase,S.V&&S.V.need]"))
            print('hidden', await g.evaluate("[hideAtt(),NEWS().filter(e=>e.pl==='claude'&&/chal_(start|fail)/.test(e.kind)).length,(BOT().where||{}).mode,NEWS().slice(-1)[0].text]"))
            await g.screenshot(path='/tmp/ui/upd1.png')
            k = await play(g, 400); await g.wait_for_timeout(1500); await idle(g)
            print('turns after', k, await g.evaluate("[S.pub.phase,S.pub.result]"), str(await g.evaluate("wcall('verify',{race:APP.race})"))[-160:])
            await c.set_offline(True); srv.terminate(); await g.reload(); print('offline', await idle(g), await g.evaluate("[APP.version,PLC.types.shrine.length]"))
            await g.evaluate("newRace()"); await g.wait_for_timeout(400); await idle(g); await g.wait_for_timeout(300); await g.tap('[data-join=%s]' % LEVEL); await g.wait_for_timeout(300); await idle(g)
            k = await play(g, 400); await g.wait_for_timeout(1500); await idle(g)
            print('new race', k, await g.evaluate("[S.pub.rules,!!S.pub.live,S.pub.phase,S.pub.result]"), str(await g.evaluate("wcall('verify',{race:APP.race})"))[-160:])
            await g.evaluate("openSeason()"); await idle(g); await g.wait_for_timeout(2500); await g.screenshot(path='/tmp/ui/upd2.png')
            print('errors', errs[:5], await g.evaluate("APP.err")); await c.close()
    finally:
        if srv.poll() is None:
            srv.terminate()
        shutil.rmtree(site, ignore_errors=True); shutil.rmtree(prof, ignore_errors=True)

asyncio.run(main())
