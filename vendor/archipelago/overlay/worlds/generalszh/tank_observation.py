"""Strict shared reader for the existing exploratory native Tank recorder."""
import json
import re

FIELDS = {'schemaVersion', 'kind', 'caseId', 'runId', 'sequence', 'frame', 'event',
          'playerIndex', 'rank', 'xp', 'points', 'money', 'pathfinderCost',
          'pathfinderOwned', 'pathfinderPurchasable', 'unitUnlocked', 'unitBuildable',
          'purchaseResult', 'purchasedScience', 'unlockedGroups'}
KILL_FIELDS = {'killerId', 'victimId', 'victimOwner', 'victimUnderConstruction',
               'registeredSpawn', 'victimCheckId', 'killerTemplate', 'victimTemplate'}
BOOLS = ('pathfinderOwned', 'pathfinderPurchasable', 'unitUnlocked', 'unitBuildable')
NUMBERS = ('sequence', 'frame', 'playerIndex', 'rank', 'xp', 'points', 'money', 'pathfinderCost')
REQUIRED_GROUPS = frozenset(('Shared_RocketInfantry', 'Shared_InfantryVehicles',
    'Shared_WarFactoriesArmsDealers', 'Shared_Artillery', 'Shared_StrategyBuildings', 'Shared_MiscInfantry'))
PREREQUISITES = {'pathfinderPrerequisitesMet', 'pathfinderHidden', 'pathfinderDisabled'}
CONTEXT_FIELDS = {'seedId', 'slotName', 'sessionNonce', 'sourceHash', 'combatProfileHash',
                  'mapPath', 'campaign', 'mission', 'saveMapPath', 'playerTemplate', 'saveReloadVerified'}
LIFECYCLE_FIELDS = {'schemaVersion', 'kind', 'caseId', 'runId', 'sequence', 'event'}


def inspect(data, run_id):
    if not re.fullmatch('[0-9a-f]{32}', run_id):
        raise ValueError('Invalid expected run ID')
    if len(data) > 512 * 2048:
        raise ValueError('Observation exceeds recording limit')
    lines = data.splitlines(keepends=True)
    if len(lines) > 512:
        raise ValueError('Too many records')
    pending = None
    pending_kill = None
    previous_frame = -1
    player = None
    pathfinder_purchases = 0
    scored_kills = 0
    script_actions = []
    lifecycle = []
    context = None
    observation_version = None
    changed_events = 0
    uncorrelated_xp = 0
    sealed = False
    engine_returned = False
    for sequence, line in enumerate(lines):
        if len(line) > 2048 or not line.endswith(b'\n'):
            raise ValueError('Truncated or oversized record')
        def pairs(items):
            result = {}
            for key, value in items:
                if key in result:
                    raise ValueError('Duplicate field')
                result[key] = value
            return result
        row = json.loads(line, object_pairs_hook=pairs)
        if engine_returned:
            raise ValueError('Record follows engine return')
        if (not isinstance(row, dict) or type(row.get('schemaVersion')) is not int
                or row.get('caseId') != 'tank-pathfinder-evidence-v1' or row.get('runId') != run_id
                or type(row.get('sequence')) is not int or row['sequence'] != sequence):
            raise ValueError('Invalid record identity')
        if row.get('kind') == 'tank_pathfinder_lifecycle':
            if set(row) != LIFECYCLE_FIELDS or row['schemaVersion'] != 1 or player is None:
                raise ValueError('Invalid lifecycle record')
            event = row['event']
            if event == 'game_data_clear_begin':
                if sealed or pending is not None or pending_kill is not None:
                    raise ValueError('Invalid clear boundary')
                sealed = True
            elif event == 'ap_reset_after_clear':
                if not sealed:
                    raise ValueError('Reset was not preceded by clear')
            elif event == 'engine_execute_returned':
                engine_returned = True
            elif event not in ('application_quit_requested', 'mission_quit_requested', 'ap_reset_without_clear'):
                raise ValueError('Unknown lifecycle event')
            lifecycle.append(event)
            continue
        if sealed:
            raise ValueError('Player state sampled after game data clear')
        if row.get('schemaVersion') not in (1, 2, 3):
            raise ValueError('Unsupported observation schema')
        expected = FIELDS | ({'kill'} if row['schemaVersion'] >= 2 else set())
        if row['schemaVersion'] == 3:
            expected |= PREREQUISITES | {'change', 'context'}
        if set(row) != expected:
            raise ValueError('Unexpected record fields')
        if (type(row['schemaVersion']) is not int
                or row['kind'] != 'tank_pathfinder_observation'
                or row['caseId'] != 'tank-pathfinder-evidence-v1' or row['runId'] != run_id
                or row['sequence'] != sequence or any(type(row[k]) is not int or row[k] < 0 for k in NUMBERS)
                or any(type(row[k]) is not bool for k in BOOLS)):
            raise ValueError('Invalid record identity or state')
        if observation_version is not None and observation_version != row['schemaVersion']:
            raise ValueError('Mixed player observation versions')
        observation_version = row['schemaVersion']
        if row['schemaVersion'] == 3:
            current = row['context']
            if (any(type(row[k]) is not bool for k in PREREQUISITES)
                    or not isinstance(current, dict) or set(current) != CONTEXT_FIELDS
                    or current['seedId'] != 'OFFLINE-TANK-PATHFINDER-20261026'
                    or current['slotName'] != 'TankPathfinderReview'
                    or current['sessionNonce'] != 'tank-pathfinder-prepared-not-live'
                    or current['playerTemplate'] != 'FactionAmericaAirForceGeneral'
                    or current['campaign'] != 'CHALLENGE_0' or current['mission'] != 'Mission04'
                    or not isinstance(current['saveMapPath'], str)
                    or current['saveReloadVerified'] is not False
                    or any(not isinstance(current[k], str) or not re.fullmatch('[0-9a-f]{64}', current[k])
                           for k in ('sourceHash', 'combatProfileHash'))
                    or not isinstance(current['mapPath'], str)
                    or re.split(r'[/\\]', current['mapPath'])[-1].lower() not in ('gc_tankgeneral', 'gc_tankgeneral.map')
                    or (context is not None and context != current)):
                raise ValueError('Mismatched or unverified native context')
            context = current
        if row['frame'] < previous_frame or (player is not None and player != row['playerIndex']):
            raise ValueError('Frame or player identity changed')
        if (not isinstance(row['unlockedGroups'], list)
                or any(not isinstance(g, str) or not g for g in row['unlockedGroups'])
                or len(set(row['unlockedGroups'])) != len(row['unlockedGroups'])
                or not REQUIRED_GROUPS.issubset(row['unlockedGroups'])):
            raise ValueError('Invalid unlocked group snapshot')
        previous_frame, player = row['frame'], row['playerIndex']
        event, science, result = row['event'], row['purchasedScience'], row['purchaseResult']
        kill = row.get('kill')
        if not isinstance(science, str) or type(result) is not int:
            raise ValueError('Invalid purchase record')
        if event not in ('kill_before', 'kill_after') and kill is not None:
            raise ValueError('Unexpected kill details')
        change = row.get('change')
        if event not in ('xp_changed', 'rank_reset', 'rank_changed', 'points_changed') and change is not None:
            raise ValueError('Unexpected change details')
        if event in ('state', 'pre_clear_state'):
            if event == 'pre_clear_state' and row['schemaVersion'] != 3:
                raise ValueError('Unsupported pre-clear state')
            if science or result != -1 or pending is not None or pending_kill is not None:
                raise ValueError('Invalid state record')
        elif event == 'purchase_before':
            if not science or result != -1 or pending is not None or pending_kill is not None:
                raise ValueError('Invalid purchase start')
            pending = science
        elif event == 'purchase_after':
            if not science or pending != science or result not in (0, 1):
                raise ValueError('Unpaired purchase')
            if science == 'SCIENCE_Pathfinder':
                pathfinder_purchases += 1
            pending = None
        elif event in ('kill_before', 'kill_after'):
            if (row['schemaVersion'] < 2 or science or result != -1 or pending is not None
                    or not isinstance(kill, dict) or set(kill) != KILL_FIELDS
                    or any(type(kill[k]) is not int or kill[k] < 0 for k in ('killerId', 'victimId'))
                    or type(kill['victimOwner']) is not int or kill['victimOwner'] < -1
                    or any(type(kill[k]) is not bool for k in ('victimUnderConstruction', 'registeredSpawn'))
                    or any(not isinstance(kill[k], str) for k in ('victimCheckId', 'killerTemplate', 'victimTemplate'))):
                raise ValueError('Invalid scored-kill observation')
            if event == 'kill_before':
                if pending_kill is not None:
                    raise ValueError('Overlapping scored kills')
                pending_kill = kill
            else:
                if pending_kill != kill:
                    raise ValueError('Unpaired scored kill')
                scored_kills += 1
                pending_kill = None
        elif event in ('script_victory_action', 'script_defeat_action', 'script_quick_victory_action'):
            if row['schemaVersion'] < 2 or science or result != -1 or pending is not None or pending_kill is not None:
                raise ValueError('Invalid mission action observation')
            script_actions.append(event)
        elif event in ('xp_changed', 'rank_reset', 'rank_changed', 'points_changed'):
            if (row['schemaVersion'] != 3 or science or result != -1
                    or not isinstance(change, dict) or set(change) != {'requested', 'before', 'after'}
                    or any(type(value) is not int for value in change.values())
                    or change['after'] != row['xp' if event == 'xp_changed' else 'points' if event == 'points_changed' else 'rank']):
                raise ValueError('Invalid native change record')
            changed_events += 1
            if event == 'xp_changed' and pending_kill is None:
                uncorrelated_xp += 1
        elif event in ('science_added', 'sciences_reset'):
            if row['schemaVersion'] != 3 or result != -1 or (bool(science) != (event == 'science_added')):
                raise ValueError('Invalid native science change')
        else:
            raise ValueError('Unknown observation event')
    return {'schemaVersion': 1, 'records': len(lines), 'observationVersion': observation_version,
            'nativeContext': context, 'pathfinderPurchaseAttempts': pathfinder_purchases,
            'pendingPurchase': pending is not None, 'scoredKillPairs': scored_kills,
            'pendingKill': pending_kill is not None, 'missionActions': script_actions, 'evidenceQualified': False,
            'lifecycleEvents': lifecycle, 'engineReturnObserved': engine_returned, 'gameDataClearObserved': sealed,
            'nativeChangeEvents': changed_events, 'xpChangesWithoutScoredKillContext': uncorrelated_xp,
            'completeRunVerified': False, 'killAttributionVerified': False,
            'note': 'Actual callback observations only; normal process exit, complete XP attribution and mission qualification remain unverified.'}


