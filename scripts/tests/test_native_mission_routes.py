"""Native map access parity; no game, room, item grant or qualification."""
import importlib,json,sys,types,unittest
from pathlib import Path
from types import SimpleNamespace
P=Path(__file__).resolve().parents[2]
world=P/'vendor/archipelago/overlay/worlds/generalszh'
pkg=types.ModuleType('_level_source');pkg.__path__=[str(world)];sys.modules[pkg.__name__]=pkg
native=importlib.import_module(pkg.__name__+'.native_mission_routes')
source=importlib.import_module(pkg.__name__+'.foundry_source')
review=importlib.import_module(pkg.__name__+'.authoring_playtest')
rewards=importlib.import_module(pkg.__name__+'.permanent_rewards')
AUDIT_PATH=P/'build/archipelago/mission-openings-20261031-a/source-audit-current.json'

class NativeLevelRoutes(unittest.TestCase):
    @unittest.skipUnless(AUDIT_PATH.is_file(), 'Archived 20261031 source-audit-current.json receipt not present')
    def test_all72_match_source_campaign_audit(self):
        audit=json.loads(AUDIT_PATH.read_text())
        allowed=blocked=0
        for mission in audit['maps']:
            for row in mission['routes']:
                actual=native.native_general_can_enter(mission['mapKey'],row['general'])
                self.assertEqual(actual,row['campaignRoutePresent'],(mission['mapKey'],row['general']))
                allowed+=actual;blocked+=not actual
        self.assertEqual((allowed,blocked),(65,7))
    def test_ownership_cannot_open_an_unselectable_mission(self):
        tank=source.Route(*source.GENERAL_ROUTES['tank'])
        policy=rewards.RewardPolicy(initial_cash=3000)
        self.assertFalse(review.mission_access({},policy,'tank','win',tank,lambda *_:True,1))
        bundle={'authoredSource':{'clusterAccessRules':[{'clusterId':'test','authoredWeaknessTagIds':[]}]}}
        camp={'clusterId':'test','mapKey':'tank','requiredMissionGate':'none'}
        self.assertFalse(review.camp_access(bundle,camp,policy,lambda *_:True,1,[tank]))
        air=source.Route(*source.GENERAL_ROUTES['air_force'])
        self.assertTrue(review.camp_access(bundle,camp,policy,lambda *_:True,1,[air]))
    def test_unknown_and_base_routes_are_not_invented(self):
        self.assertFalse(native.native_general_can_enter('unknown','tank'))
        self.assertFalse(native.native_route_can_enter('tank',source.Route('China',None)))
        self.assertTrue(native.native_general_can_enter('boss','tank'))
if __name__=='__main__':unittest.main()
