"""Mission source checks cannot qualify an opening or change authored content."""
import copy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from archipelago_build_foundry import REPO
from archipelago_audit_mission_openings import audit, check_cash, campaign_route, supplies
import archipelago_audit_mission_openings as opening_audit
from archipelago_tank_mission import map_reader
from archipelago_inspect_tank_scripts import sides_and_scripts

DONOR=REPO.parent.parent/'46e5/GeneralsAP'
RETAIL=DONOR/'build/win32-vcpkg-playtest/GeneralsMD/Release'
MAP_READER_SCRIPT=DONOR/'scripts/archipelago_generate_combat_lab_map.py'


class MissionOpeningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if MAP_READER_SCRIPT.is_file():
            cls.reader=map_reader(DONOR)
            _,groups,_=sides_and_scripts(cls.reader,(REPO/'tools/cluster-editor/public/maps/GC_TankGeneral.map').read_bytes())
            cls.scripts=[s for group in groups for s in group]
        else:
            cls.reader=None
            cls.scripts=None

    @unittest.skipUnless(MAP_READER_SCRIPT.is_file(), 'Archived 46e5 map reader script not present')
    def test_real_cash_actions_and_native_difficulty_not_camp_tier(self):
        before=copy.deepcopy(self.scripts)
        rows=check_cash('tank',self.scripts)
        self.assertEqual([r['nativeInitialCash'] for r in rows],[16000,13000,10000])
        self.assertEqual([r['difficulty'] for r in rows],['easy','normal','hard'])
        self.assertEqual(self.scripts,before)

    @unittest.skipUnless(MAP_READER_SCRIPT.is_file(), 'Archived 46e5 map reader script not present')
    def test_cash_unknown_conditions_group_delay_false_branch_and_amount_fail(self):
        for field,value in (('conditionsAny',[]),('delaySeconds',1),('active',False),('groupActive',False),
                ('subroutine',True),('groupSubroutine',True),('oneShot',False),('normal',True)):
            changed=copy.deepcopy(self.scripts)
            next(r for r in changed if r['name']=='Give_Player $_EASY')[field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):check_cash('tank',changed)
        for kind in ('amount','target','duplicate','extra','else'):
            changed=copy.deepcopy(self.scripts)
            row=next(r for r in changed if r['name']=='Give_Player $_EASY')
            a=next(a for a in row['actions'] if a['name']=='PLAYER_SET_MONEY')
            if kind=='amount':a['parameters'][1]['integer']=15999
            elif kind=='target':a['parameters'][0]['text']='AIOpponent'
            elif kind=='duplicate':changed.append(copy.deepcopy(row))
            elif kind=='else':row['elseActions']=[copy.deepcopy(a)]
            else:
                extra=copy.deepcopy(row);extra['name']='Unexpected local reset';changed.append(extra)
            with self.subTest(kind=kind),self.assertRaises(ValueError):check_cash('tank',changed)

    def test_campaign_missing_and_ambiguous_are_not_accepted_routes(self):
        text='Campaign TEST\n IsChallengeCampaign yes\n Mission M1\n  Map Maps/GC_TankGeneral/GC_TankGeneral.map\n END\nEND\n'
        self.assertEqual(campaign_route(text,'TEST','GC_TankGeneral')['mission'],'M1')
        self.assertIsNone(campaign_route(text,'TEST','GC_AirGeneral'))
        with self.assertRaises(ValueError):campaign_route(text,'MISSING','GC_TankGeneral')
        duplicate=text.replace('\nEND\n','\n Mission M2\n  Map Maps/GC_TankGeneral/GC_TankGeneral.map\n END\nEND\n')
        with self.assertRaises(ValueError):campaign_route(duplicate,'TEST','GC_TankGeneral')

    def test_resource_name_is_not_proof_and_disabled_depleted_objects_are_not_used(self):
        source={'template':'SupplyDock','x':200,'y':100,'properties':{'objectEnabled':True,
            'objectInitialHealth':100,'objectName':'dock','uniqueID':'dock-id'}}
        body='KindOf = IMMOBILE SUPPLY_SOURCE\nBehavior = SupplyWarehouseDockUpdate tag\nStartingBoxes = 300\nEnd\n'
        defs={'SupplyDock':body}
        self.assertEqual(len(supplies([source],defs,set(),{'x':100,'y':100},[])),1)
        for value in (body.replace('SUPPLY_SOURCE','FAKE'),body.replace('SupplyWarehouseDockUpdate','Fake')):
            self.assertEqual(supplies([source],{'SupplyDock':value},set(),{'x':100,'y':100},[]),[])
        self.assertEqual(supplies([source],defs,{'SupplyDock'},{'x':100,'y':100},[]),[])
        for key,value in (('objectEnabled',False),('objectInitialHealth',0),('exportWithScript',True)):
            changed=copy.deepcopy(source);changed['properties'][key]=value
            self.assertEqual(supplies([changed],defs,set(),{'x':100,'y':100},[]),[])
        with self.assertRaisesRegex(ValueError,'supply position'):
            supplies([{**source,'x':float('nan')}],defs,set(),{'x':100,'y':100},[])

    @unittest.skipUnless((RETAIL/'INIZH.big').is_file() and (RETAIL/'MapsZH.big').is_file(), 'Archived 46e5 retail archives not present')
    def test_all_retail_maps_routes_and_qualifications(self):
        from archipelago_build_foundry import load_compiler
        load_compiler()
        from _foundry_offline import reward_openings,foundry_missions
        before=(reward_openings.PROVEN_OPENINGS,foundry_missions.PROVEN_MISSION_ALTERNATIVES)
        report=audit(RETAIL,DONOR,REPO/'tools/cluster-editor/public/maps')
        self.assertEqual(report['summary'],{'mapsChecked':8,'cashAssignmentsChecked':24,
            'availableCampaignRoutes':65,'unavailableCampaignRoutes':7,'missionOpeningsQualified':0})
        missing={(m['mapKey'],r['general']) for m in report['maps'] for r in m['routes'] if not r['campaignRoutePresent']}
        self.assertEqual(missing,{(k,k) for k in ('tank','air_force','toxin','laser','nuke','stealth','superweapon')})
        self.assertTrue(all(m['retailEquivalent'] and m['supplies'] for m in report['maps']))
        self.assertFalse(any(m['openingQualified'] for m in report['maps']))
        self.assertEqual((reward_openings.PROVEN_OPENINGS,foundry_missions.PROVEN_MISSION_ALTERNATIVES),before)
        self.assertFalse(report['settingsChanged'] or report['authoredLogicChanged'] or report['launchedGame'])
        boss=next(m for m in report['maps'] if m['mapKey']=='boss')
        self.assertTrue(all(r['campaignRoutePresent'] for r in boss['routes']))
        self.assertTrue(any(s['warehouseValueScripts'] for s in boss['supplies']))
        laser=next(m for m in report['maps'] if m['mapKey']=='laser')
        self.assertEqual(laser['relationshipSetup'],'native_no_placeholder_fallback_neutral_and_PlyrCivilian_exempt')
        self.assertTrue(all(m['relationshipSetup']=='copy_ThePlayer_placeholder' for m in report['maps'] if m['mapKey']!='laser'))

    @unittest.skipUnless((RETAIL/'INIZH.big').is_file() and (RETAIL/'MapsZH.big').is_file(), 'Archived 46e5 retail archives not present')
    def test_changed_map_or_changing_source_stops_the_audit(self):
        original=opening_audit.archive_member
        def changed_map(archive,member):
            return b'different map bytes' if archive.name=='MapsZH.big' else original(archive,member)
        with patch.object(opening_audit,'archive_member',side_effect=changed_map):
            with self.assertRaisesRegex(ValueError,'mission mismatch'):
                audit(RETAIL,DONOR,REPO/'tools/cluster-editor/public/maps')
        original_sha=opening_audit.sha
        seen=set()
        def changing_source(path):
            if path==RETAIL/'MapsZH.big':
                if path in seen:return 'changed while reading'
                seen.add(path)
            return original_sha(path)
        with patch.object(opening_audit,'sha',side_effect=changing_source):
            with self.assertRaisesRegex(ValueError,'input changed'):
                audit(RETAIL,DONOR,REPO/'tools/cluster-editor/public/maps')


if __name__=='__main__':unittest.main()
