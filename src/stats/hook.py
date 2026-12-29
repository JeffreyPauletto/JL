import sys, json, os
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import game, verify
REC = {}
orig = game.Game.sim_chal
def sim(self, pl, cid, o, t, until, st):
    res = orig(self, pl, cid, o, t, until, st)
    c = self.D.chals[cid]
    REC[(pl, cid, t)] = {'pl': pl, 'cid': cid, 'name': c['name'], 't': t, 'until': until, 'at': self.P(pl)['at'],
        'station': self.D.sname(self.P(pl)['at']), 'pref': self.D.pname(self.D.pref(self.P(pl)['at'])),
        'site': o[0], 'access': o[1], 'att': o[2], 'p': o[3], 'label': o[4], 'retry': c['retry'], 'reward': c.get('reward'),
        'res': None if res is None else {'ok': res[0], 'end': res[1], 'n': res[2]}}
    return res
game.Game.sim_chal = sim
if hasattr(game.Game, 'lv_done'):                   # rules 25: attempts that unfold are recorded when they end
    odone = game.Game.lv_done
    def done(self, pl, t, a):
        if a.get('live'):
            REC[(pl, a['c'], a['start'])] = self.lv_record(pl, t, a)
        return odone(self, pl, t, a)
    game.Game.lv_done = done
try:
    verify.main()
except SystemExit:
    pass
json.dump(list(REC.values()), open(sys.argv[1], 'w'))
print('records', len(REC), file=sys.stderr)
