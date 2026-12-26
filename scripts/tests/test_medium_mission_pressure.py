"""Source-matched economic and map-script checks for the Normal Medium review."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import unittest

from archipelago_build_foundry import REPO, read
from archipelago_audit_opening_money import field
from archipelago_generate_shared_units import inspect
from archipelago_inspect_tank_scripts import DONOR, map_reader
from archipelago_tank_mission import side_metadata
from archipelago_prepare_world_missions import MAPS, prepare
from archipelago_review_medium_pressure import review
from test_world_mission_readiness import INPUTS

BASE = REPO / 'build/archipelago'
GAME = BASE / 'medium-placement-tank-check-20261108-a/Runtime/Game'
CASES = BASE / 'roster-economics-20261123-cases-f.json'
RECORDER = BASE / 'tank-recorder-package-20261101-b/live-20261101-b/user-confirmed-results/TankOpeningObservation.ndjson'


def scripts(decoded, name):
    return [script for script in decoded[MAPS[name]]['scripts'] if script['normal']]


def named(rows, name):
    row, = [s for s in rows if s['name'] == name]
    return row


def timer(script, name):
    action, = [a for a in script['actions'] if a['name'] == 'SET_MILLISECOND_TIMER'
               and a['parameters'][0]['text'] == name]
    return action['parameters'][1]


def earliest(row):
    return min(v['withSortie']['stage']['frame'] for v in [row, *row['alternatives']]) // 30


@unittest.skipUnless(CASES.exists() and (GAME/'INIZH.big').exists() and all(p.exists() for p in INPUTS),
                     'Requires matched mission, retail and roster fixtures')
class MediumMissionPressureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        inputs = [read(p) for p in INPUTS]
        cls.decoded = inputs[3]
        cls.content, cls.missions = prepare(*inputs)
        cls.cases = read(CASES)
        result = review(cls.content, cls.cases, GAME, tank_recorder=RECORDER if RECORDER.is_file() else None)
        cls.rows = result['rows']
        cls.trip_sensitivity = result.get('tankAirForceTripSensitivity')

    def test_all_native_matchups_and_actual_camp_context(self):
        self.assertEqual(len(self.rows), 65)
        self.assertEqual({r['opponent'] for r in self.rows}, set(MAPS))
        self.assertEqual({r['opponent'] for r in self.rows if r['hasAuthoredMedium']}, {'tank'})
        for key, map_name in MAPS.items():
            source = self.decoded[map_name]
            binding = self.content['missionRules']['sourceBindings']['maps'][key]
            self.assertEqual(sha256(Path(source['mapPath']).read_bytes()).hexdigest(), binding['mapHash'])
            self.assertEqual(source['scriptSha256'], binding['scriptHash'])

    def test_challenge_encounter_sources_keep_scripted_teams_and_special_targets(self):
        from archipelago_challenge_encounters import build_context, encounter_orders
        context = build_context(INPUTS[3], GAME, DONOR)
        maps = context['maps']
        self.assertEqual(set(maps), set(MAPS))
        for key, data in maps.items():
            native = self.decoded[MAPS[key]]
            self.assertEqual(data['mapHash'], native['mapSha256'])
            self.assertEqual(len(data['scripts']), sum(s['normal'] for s in native['scripts']))
            names = [row['template'] for row in data['templates']]
            self.assertEqual(len(names), len(set(names)))
            self.assertNotIn('<none>', names)
        for key, template in [('air_force','AirfieldHanger01'), ('toxin','WaterPlant'), ('boss','Boss_Bunker')]:
            self.assertIn(template, maps[key]['mapIni']['overrides']['Object'])
            self.assertIn(template, {row['template'] for row in maps[key]['templates']})
        orders = encounter_orders(context)['maps']['boss']['orders']
        buggy, = [o for o in orders if o['script']=='T 12 + war fact - buggies' and o['operation']=='TEAM_ATTACK_AREA']
        self.assertEqual(buggy['templateCandidates'], ['Boss_VehicleRocketBuggy'])
        mob = [o for o in orders if o['script']=='SUB SEQ - Mob vs. player' and 'conditional-team-caller' in o['issues']]
        self.assertTrue(any('GLAInfantryAngryMobNexus' in o['templateCandidates'] for o in mob))

    def test_home_force_and_replacement_remain_paid_after_departure(self):
        for row in self.rows:
            for route in [row, *row['alternatives']]:
                with self.subTest(opponent=row['opponent'], general=row['general'], away=route['away']):
                    self.assertEqual(sum(route['home'].values()), 4)
                    self.assertEqual(sum(route['away'].values()), 4)
                    home, away = route['homeOnly'], route['withSortie']
                    self.assertEqual(away['status'], 'resource-tested')
                    self.assertGreater(away['stage']['frame'], home['stage']['frame'])
                    larger = route['withEightAway']
                    self.assertEqual(larger['status'], 'resource-tested')
                    self.assertGreater(larger['stage']['frame'], away['stage']['frame'])
                    self.assertEqual(larger['items'], away['items'])
                    self.assertEqual(set(away['missingOne']), set(away['items']))
                    self.assertIn('Shared War Factories and Arms Dealers', away['missingOne'])
                    self.assertEqual(route['homeBorrowControl']['action'], 'still-holding')
                    self.assertEqual(route['localCounterWithUnitOmitted'], {label:False for label in route['away']})
                    self.assertNotIn('Shared Superweapon Buildings', away['items'])
                    self.assertFalse(any('General Power' in item for item in away['items']))

    def test_time_left_for_travel_sensitive_to_build_and_mission_window(self):
        for opponent, fastest in [('laser', 425), ('superweapon', 385)]:
            rows = [r for r in self.rows if r['opponent'] == opponent]
            self.assertEqual(len(rows), 8)
            self.assertEqual((min(map(earliest, rows)), max(map(earliest, rows))), (fastest, 616))
            nuke = next(r for r in rows if r['general'] == 'nuke')
            second_truck = next(a for a in nuke['alternatives'] if a['secondTruck']
                                and not a['usesTankHuntersInPlaceOfBattlemasters'])
            self.assertEqual(nuke['withSortie']['stage']['frame']//30, 1235)
            self.assertEqual(second_truck['withSortie']['items'], nuke['withSortie']['items'])
            self.assertEqual(second_truck['withSortie']['stage']['frame']//30, 706)
            for minutes, still_building in [(10, 1), (12, 0), (14, 0)]:
                self.assertEqual(sum(earliest(r) > 60*minutes for r in rows), still_building)
            self.assertEqual(min(14*60-earliest(r) for r in rows), 224)
            full_squads = [min(a['withEightAway']['stage']['frame']//30 for a in [r, *r['alternatives']])
                           for r in rows]
            self.assertEqual(max(full_squads), 785)
            self.assertEqual(14*60 - max(full_squads), 55)

    def test_laser_normal_projection_changes_only_the_three_arming_timers(self):
        original = scripts(self.decoded, 'laser')
        trial = deepcopy(original)
        setup = named(trial, 'Start_Cannons_Timer')
        self.assertTrue(setup['oneShot'] and setup['active'] and setup['groupActive'])

        def dispatch_times(rows):
            times = []
            for i in range(1, 4):
                arm = timer(named(rows, 'Start_Cannons_Timer'), f'PC_Cannon{i}')['real']
                fire = timer(named(rows, f'Set Cannon Fire {i}'), f'Particle Cannon {i}')['real']
                guards, = named(rows, f'When Ready To Fire {i}')['conditionsAny']
                self.assertIn(('NAMED_NOT_DESTROYED', f'PCannon_{i}'),
                              [(g['name'], g['parameters'][0]['text']) for g in guards])
                times.append(arm + fire)
            return times

        self.assertEqual(dispatch_times(original), [300, 350, 390])
        for i, seconds in enumerate([585, 910, 1245], 1):
            timer(setup, f'PC_Cannon{i}')['real'] = seconds
        self.assertEqual(dispatch_times(trial), [840, 1170, 1500])
        for i, seconds in enumerate([45, 90, 135], 1):
            timer(setup, f'PC_Cannon{i}')['real'] = seconds
        self.assertEqual(trial, original)

    def test_one_collector_loss_at_departure_and_funded_recovery(self):
        failures = 0
        for row in self.rows:
            for route in [row, *row['alternatives']]:
                loss = route['collectorLoss']
                simple = loss['trials']['asFunded']
                guarded = loss['trials']['cashReserve']
                self.assertEqual(simple['departure'], route['withSortie']['stage'])
                rebuilt = guarded['eightAway']
                normal = route['withEightAway']
                self.assertEqual(rebuilt['items'], normal['items'])
                self.assertEqual(rebuilt['stage']['spent'] - normal['stage']['spent'], loss['cost'])
                self.assertGreaterEqual(guarded['departure']['bank'], loss['cost'])
                self.assertGreaterEqual(guarded['departure']['frame'], simple['departure']['frame'])
                if simple['eightAway']['status'] == 'unfunded-or-unavailable':
                    failures += 1
                    self.assertEqual(loss['activeStreams'], 1)
                    self.assertLess(simple['departure']['bank'], loss['cost'])
                    self.assertEqual(simple['eightAway']['action'], simple['replacementAction'])
                    self.assertIn('Cash shortfall', simple['eightAway']['reason'])
        self.assertEqual(failures, 29)
        for map_key in ['laser','superweapon']:
            best = [min(a['collectorLoss']['trials']['cashReserve']['eightAway']['stage']['frame']
                        for a in [r, *r['alternatives']]) for r in self.rows if r['opponent']==map_key]
            self.assertEqual(max(best)//30, 14*60+35)

    def test_tank_expedition_can_load_two_paid_infantry_in_each_humvee(self):
        row, = [r for r in self.rows if (r['general'],r['opponent'])==('air_force','tank')]
        case, = [c for c in self.cases['cases'] if (c['general'],c['mapKey'])==('air_force','tank')]
        objects, *_ = inspect(GAME)
        md = 'AirF_AmericaInfantryMissileDefender'
        humvee = objects['AirF_AmericaVehicleHumvee']
        self.assertIn('INFANTRY', field(objects[md], 'KindOf').split())
        self.assertIn('INFANTRY', field(humvee, 'AllowInsideKindOf').split())
        self.assertGreaterEqual(int(field(humvee, 'Slots')), 2*int(field(objects[md], 'TransportSlotCount')))
        self.assertEqual(field(humvee, 'PassengersAllowedToFire'), 'Yes')
        six = row['twoHumveesFourMissileDefenders']
        four = row['withSortie']
        self.assertEqual(six['items'], four['items'])
        self.assertEqual(six['stage']['spent'] - four['stage']['spent'], 2*case['mechanics']['templates'][md]['cost'])
        self.assertLess(four['stage']['frame'], six['stage']['frame'])
        self.assertLess(six['stage']['frame'], row['withEightAway']['stage']['frame'])

    @unittest.skipUnless(RECORDER.is_file(), 'Matched historical Tank recorder required')
    def test_recorded_tank_cadence_changes_time_but_not_bank_shortfall(self):
        sample = self.trip_sensitivity
        self.assertEqual(sample['observedInitialCash'], 3000)
        self.assertEqual(sample['observedTripFrames'], [652,667,636,668,636,661,649])
        estimates = sample['estimates']
        self.assertEqual({r['firstDelayFrames'] for r in estimates.values()}, {2700})
        for name, period in [('fastestRecorded',636),('slowestRecorded',668),('published',1350)]:
            row = estimates[name]
            self.assertEqual(row['periodFrames'], period)
            loss = row['collectorLoss']
            self.assertEqual(loss['cost'], 950)
            self.assertEqual(loss['trials']['asFunded']['departure']['bank'], 850)
            self.assertEqual(loss['trials']['cashReserve']['eightAway']['status'], 'resource-tested')
            self.assertEqual(row['six']['frame'], loss['trials']['cashReserve']['departure']['frame'])
            self.assertEqual(row['sixWithReserve']['bank'] - row['six']['bank'], 600)
            self.assertEqual(row['sixWithReserve']['spent'], row['six']['spent'])
        self.assertLess(estimates['fastestRecorded']['eight']['frame'], estimates['slowestRecorded']['eight']['frame'])
        self.assertLess(estimates['slowestRecorded']['eight']['frame'], estimates['published']['eight']['frame'])

    def test_nuke_first_two_silos_and_toxin_planned_scud_have_different_starts(self):
        nuke = scripts(self.decoded, 'nuke')
        self.assertEqual(timer(named(nuke,'Nukes!_Set Delay Timer'),'Delay_Nuke Firing Sequence')['real'], 120)
        first = named(nuke,'Nukes!_Startup_Nuke 1')
        self.assertEqual(timer(first,'Delay_Nuke Firing Sequence')['real'], 183)
        self.assertIn('Nukes!_Startup_Nuke 2', [a['parameters'][0]['text'] for a in first['actions'] if a['name']=='ENABLE_SCRIPT'])
        for i, target in [(1,"WP_Nukes!_Player's Base North"),(2,'WP_Nukes!_Choke West')]:
            fired = named(nuke, f'Nukes!_Fire_Nuke {i}')
            aimed, = [a for a in fired['actions'] if a['name']=='NAMED_FIRE_SPECIAL_POWER_AT_WAYPOINT']
            self.assertEqual(aimed['parameters'][2]['text'], target)
            self.assertIn('SKIRMISH_FIRE_SPECIAL_POWER_AT_MOST_COST', [a['name'] for a in fired['actions']])

        toxin = scripts(self.decoded, 'toxin')
        raw = Path(self.decoded[MAPS['toxin']]['mapPath']).read_bytes()
        metadata = side_metadata(map_reader(DONOR), raw)
        scud, = [b for b in metadata['buildings'] if b['name']=='Toxin Scud Storm']
        self.assertEqual(scud['template'], 'Chem_GLAScudStorm')
        self.assertFalse(scud['initiallyBuilt'])
        self.assertEqual(metadata['sides'][scud['ownerIndex']]['properties']['playerName'], 'SkirmishGLA')
        setup = named(toxin, 'Turn Building On (NH)')
        self.assertEqual(timer(setup,'Skirmish_GLA Build Structs')['real'], 360)
        self.assertIn('PLAYER_DISABLE_BASE_CONSTRUCTION', [a['name'] for a in setup['actions']])
        self.assertIn('PLAYER_ENABLE_BASE_CONSTRUCTION', [a['name'] for a in named(toxin,'Turn Structure Building On')['actions']])

    def test_superweapon_independent_grace_keeps_first_encounter_and_native_guards(self):
        original = scripts(self.decoded, 'superweapon')
        trial = deepcopy(original)
        init = named(trial, 'First Encounter - Timer Set')
        self.assertTrue(init['active'] and init['oneShot'] and init['groupActive'])
        self.assertEqual(timer(init, 'First Encounter')['real'], 55)
        template, = init['actions']
        expiry, = named(trial, 'ParticleCannon_Startup_Particle 1')['conditionsAny'][0]
        self.assertEqual(expiry['name'], 'TIMER_EXPIRED')
        changed = []
        for i, seconds in enumerate([840, 1170, 1500], 1):
            clock = f'AP_Normal_Particle_{i}_Release'
            start = deepcopy(template)
            start['parameters'][0]['text'] = clock
            start['parameters'][1]['real'] = seconds
            init['actions'].append(start)
            names = [f'ParticleCannon_Fire_Particle {i}']
            if i in (2, 3):
                names.append(names[0] + ' (Particle 1 Capture)')
            for name in names:
                fire = named(trial, name)
                self.assertFalse(fire['elseActions'])
                prerequisite = deepcopy(expiry)
                prerequisite['parameters'][0]['text'] = clock
                for branch in fire['conditionsAny']:
                    original_guards = [c['name'] for c in branch]
                    self.assertIn('SKIRMISH_SPECIAL_POWER_READY', original_guards)
                    branch.append(prerequisite)
                    self.assertEqual(branch[-1]['parameters'][0]['text'], start['parameters'][0]['text'])
                # Truth table of the added timer with a satisfied native branch
                # and with the native power unavailable, across the release.
                def permits(at, ready):
                    def satisfied(guard):
                        if guard == prerequisite:
                            return at >= timer(init, clock)['real']
                        if guard['name'] == 'SKIRMISH_SPECIAL_POWER_READY':
                            return ready
                        return True
                    return any(all(satisfied(guard) for guard in branch) for branch in fire['conditionsAny'])
                self.assertFalse(permits(seconds - 1, True))
                self.assertTrue(permits(seconds, True))
                self.assertFalse(permits(seconds + 1, False))
                changed.append(name)
        powers = named(trial, 'General_Powers_Timers - NORM')
        first_fire = timer(init, 'AP_Normal_Particle_1_Release')['real']
        first_repeat = first_fire + timer(named(trial, 'ParticleCannon_Fire_Particle 1'),
                                         'Delay_Reset_Particle1 Firing Sequence')['real']
        second_fire = timer(init, 'AP_Normal_Particle_2_Release')['real']
        # The original trial armed the MOAB at 18:00, exactly when cannon
        # one could fire again. Use the midpoint before cannon two can fire.
        self.assertEqual(first_repeat, 1080)
        moab = (first_repeat + second_fire) / 2
        self.assertEqual(moab, 1125)
        for key, old, new in [('Specter',600,960), ('MOAB',900,moab)]:
            value = timer(powers, key+'_Fire_Timer_Delay')
            self.assertEqual(value['real'], old)
            value['real'] = new
        # Inspect the diff of the whole Normal projection, including all shared
        # clock consumers, target lists, opening teams, capture and reset scripts.
        self.assertEqual({a['name'] for a,b in zip(original,trial) if a != b},
                         {init['name'], powers['name'], *changed})
        self.assertEqual(timer(init, 'First Encounter')['real'], 55)
        for name in changed:
            fire = named(trial, name)
            for branch in fire['conditionsAny']:
                branch.pop()
            self.assertEqual(fire, named(original, name))

    def test_hold_and_win_have_separate_admission_reasons(self):
        entries = {r['stage']: r['reason'] for r in self.missions['unresolvedReadiness']
                   if r['mapKey'] == 'superweapon'}
        self.assertIn('Collection', entries['hold'])
        self.assertIn('disabling strike', entries['win'])
        self.assertNotIn('disabling strike', entries['hold'])

    def test_stale_script_evidence_refused(self):
        case = deepcopy(self.cases['cases'][0])
        case['plan']['objectiveBinding']['scriptHash'] = 'different'
        with self.assertRaisesRegex(ValueError, 'Unmatched mission'):
            review(self.content, dict(self.cases, cases=[case]), GAME)

