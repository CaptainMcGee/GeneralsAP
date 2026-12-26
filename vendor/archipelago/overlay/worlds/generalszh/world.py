from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from worlds.AutoWorld import World

from . import items, locations, options, regions, rules
from .constants import GAME_NAME
from .slot_data import build_testing_slot_data
from .production import validate_starter_generals
from .foundry_package import PACKAGED_CONTENT, require_content, progression_gaps
from .foundry_content import build_seed_data
from .promotions import promotion_mode
from collections import Counter


class GeneralsZHWorld(World):
    """Foundry candidate world with a separately selected legacy development fixture."""

    game = GAME_NAME
    options_dataclass = options.GeneralsZHOptions
    options: options.GeneralsZHOptions
    item_name_to_id = items.ITEM_NAME_TO_ID
    location_name_to_id = locations.LOCATION_NAME_TO_ID
    origin_region_name = regions.MENU_REGION
    # Unconfigured production must fail closed. Legacy payload fixtures use
    # build_testing_slot_data directly, never the registered world's hooks.
    _starter_generals: tuple[int, ...] | None = None
    _rules_configured = False
    _starter_selection_locked = False
    _reward_configuration_locked = False
    _locked_reward_policy = None
    _reward_pool_snapshot = None
    _planned_pool_report = None
    _validated_packaged_bundle = None
    _validated_packaged_key = None
    _v2_scoped_content = None
    _v2_scoped_key = None
    _v2_resolved_camps_per_mission = None

    @property
    def pair_specific_camps_enabled(self) -> bool:
        return bool(getattr(getattr(self.options, 'pair_specific_camps', None), 'value', 0))

    @property
    def medals_required_for_boss(self) -> int:
        val = getattr(getattr(self.options, 'medals_required_for_boss', None), 'value', 7)
        if type(val) is not int or not 4 <= val <= 7:
            raise ValueError(f'medals_required_for_boss must be 4..7, got {val!r}')
        return val

    @property
    def camp_check_granularity(self) -> str:
        return locations.resolved_camp_check_granularity(self)

    @property
    def tech_building_checks_enabled(self) -> bool:
        return locations.tech_building_checks_enabled(self)

    @property
    def per_general_victories_enabled(self) -> bool:
        return locations.per_general_victories_enabled(self)

    def expanded_reward_policy(self):
        from .expanded_rewards import expanded_policy_from_options
        return expanded_policy_from_options(self.options)

    def filler_policy(self):
        from .filler_rewards import policy as build_filler_policy
        return build_filler_policy()

    def _placeholder_entry_policy(self):
        entry_mode = getattr(self, '_locked_entry_mode', getattr(getattr(self.options, 'mission_entry_mode', None), 'value', 0))
        if not entry_mode:
            return None
        from .mission_entries import validate as validate_entry_policy
        from .native_mission_routes import native_general_can_enter
        from .production import GENERAL_KEYS
        from .constants import MAIN_MAP_KEYS
        starters = validate_starter_generals(self.starter_generals)
        mode_name = ('legacy', 'shared', 'pair_specific')[entry_mode]
        if not self.pair_specific_camps_enabled:
            g0 = starters[0]
            opp0 = next(m for m in MAIN_MAP_KEYS if native_general_can_enter(m, GENERAL_KEYS[g0]))
            return validate_entry_policy(dict(
                schemaVersion=1, mode=mode_name, startingGeneral=g0,
                startingOpponent=opp0, enabledGenerals=list(starters),
            ), starters)
        pairs = []
        used_opps = set()
        by_faction = {}
        for g in starters:
            by_faction.setdefault(g // 3, []).append(g)
        for faction_idx in sorted(by_faction):
            g = by_faction[faction_idx][0]
            legal_opps = [m for m in MAIN_MAP_KEYS if native_general_can_enter(m, GENERAL_KEYS[g])]
            opp = next((m for m in legal_opps if m not in used_opps), legal_opps[0])
            used_opps.add(opp)
            pairs.append({'general': g, 'opponent': opp})
        return validate_entry_policy(dict(
            schemaVersion=2,
            mode=mode_name,
            startingGeneral=pairs[0]['general'],
            startingOpponent=pairs[0]['opponent'],
            startingGenerals=sorted({p['general'] for p in pairs}),
            startingPairs=pairs,
            enabledGenerals=list(starters),
        ), starters)

    def _compute_reward_pool(self, precollected, entry_policy_override=None):
        from .reward_pool import selected_policy, plan_pool
        policy = selected_policy(self)
        if policy is None:
            raise ValueError('Permanent reward pool requested for an existing-mode seed')
        if getattr(getattr(self.options, 'start_inventory_from_pool', None), 'value', {}):
            raise ValueError('start_inventory_from_pool needs filler replacements, unsupported by capped permanent rewards')
        ep = entry_policy_override if entry_policy_override is not None else getattr(self, '_mission_entry_policy', None)
        if self.uses_ap_logic_v2:
            from .ap_logic_v2 import comfort_mode, plan_pool_v2
            return plan_pool_v2(
                self.require_foundry_content(), policy, self.require_supported_starters(), promotion_mode(self), precollected,
                scope_policy=self.scope_policy(), reinforcement_policy=self.reinforcement_policy(),
                entry_policy=ep, comfort=comfort_mode(self),
                expanded_policy=self.expanded_reward_policy(),
                camp_check_granularity=self.camp_check_granularity,
                pair_specific_camps=self.pair_specific_camps_enabled,
                tech_building_checks_enabled=self.tech_building_checks_enabled,
                per_general_victories_enabled=self.per_general_victories_enabled,
                rng=getattr(self, 'random', None),
            )
        return plan_pool(self.require_foundry_content(), policy, self.require_supported_starters(), promotion_mode(self), precollected, authoring_playtest=self.uses_authoring_playtest, scope_policy=self.scope_policy(), reinforcement_policy=self.reinforcement_policy(), entry_policy=ep)

    def planned_reward_pool_report(self):
        if self._reward_pool_snapshot is not None:
            return self._reward_pool_snapshot[1]
        if self._planned_pool_report is not None:
            return self._planned_pool_report
        actual = Counter(item.name for item in self.multiworld.precollected_items[self.player])
        planned = getattr(getattr(self.options, 'start_inventory', None), 'value', {})
        merged = Counter(actual)
        for name, count in planned.items():
            if count > merged[name]:
                merged[name] = count
        ep = getattr(self, '_mission_entry_policy', None) or self._placeholder_entry_policy()
        if ep is not None:
            from .mission_entries import starting_items
            for name in starting_items(ep):
                if merged[name] < 1:
                    merged[name] = 1
        _, report = self._compute_reward_pool(merged, entry_policy_override=ep)
        if getattr(self, '_mission_entry_policy', None) is not None or not getattr(self, '_locked_entry_mode', 0):
            self._planned_pool_report = report
        return report

    def require_reward_pool(self):
        actual = Counter(item.name for item in self.multiworld.precollected_items[self.player])
        planned = getattr(getattr(self.options, 'start_inventory', None), 'value', {})
        if any(actual[name] < count for name,count in planned.items()):
            raise ValueError('AP must apply configured starting inventory before creating the permanent pool')
        if self._reward_pool_snapshot is not None:
            # Verify neither precollected items nor options drifted after locking the snapshot
            if Counter(self._reward_pool_snapshot[1].get('precollected', {})) == actual:
                return self._reward_pool_snapshot
        result = self._compute_reward_pool(actual)
        if self._reward_pool_snapshot is not None and self._reward_pool_snapshot != result:
            raise ValueError('Permanent pool configuration changed after item creation')
        self._reward_pool_snapshot = result
        self._planned_pool_report = result[1]
        return result

    @property
    def uses_foundry(self) -> bool:
        # Missing configuration must not silently select the development catalog.
        mode = getattr(getattr(self.options, 'content_mode', None), 'value', 0)
        if type(mode) is not int or mode not in (0, 1, 2, 3, 4):
            raise ValueError('Unknown content source')
        return mode in (0, 2, 3, 4)

    @property
    def uses_ap_logic_v2(self) -> bool:
        return getattr(getattr(self.options, 'content_mode', None), 'value', 0) == 4

    @property
    def uses_entry_estimates(self):
        return getattr(getattr(self.options, 'content_mode', None), 'value', 0) == 3

    @property
    def uses_authoring_playtest(self):
        from .authoring_playtest import selected
        return selected(self)

    def _validated_raw_foundry_content(self):
        key = (id(PACKAGED_CONTENT), PACKAGED_CONTENT.get('bundleHash') if isinstance(PACKAGED_CONTENT, dict) else None)
        if self._validated_packaged_bundle is not None and self._validated_packaged_key == key:
            return self._validated_packaged_bundle
        content = require_content(PACKAGED_CONTENT)
        self._validated_packaged_bundle = content
        self._validated_packaged_key = key
        return content

    def require_foundry_content(self):
        if getattr(self, '_v2_scaled_content', None) is not None:
            return self._v2_scaled_content
        content = self._validated_raw_foundry_content()
        scope = self.scope_policy()
        if self.uses_ap_logic_v2 and scope:
            skey = (content['bundleHash'], scope['campsPerMission'])
            if self._v2_scoped_content is not None and self._v2_scoped_key == skey:
                return self._v2_scoped_content
            from copy import deepcopy
            from .foundry_content import digest, validate_bundle
            from .roster_scope import camps_for_count
            selected = camps_for_count(content, scope['campsPerMission'])
            res = deepcopy(content); res['camps'] = deepcopy(selected)
            res['validation'].update(campCount=len(selected), rootCount=sum(len(r['units']) for r in selected))
            res['bundleHash'] = digest({k: v for k, v in res.items() if k != 'bundleHash'})
            validate_bundle(res)
            self._v2_scoped_content = res
            self._v2_scoped_key = skey
            return res
        if scope:
            from .roster_scope import select_camps
            return select_camps(content,scope)
        return content

    def _v2_scope_from_options(self, *, camps_override=None):
        from .roster_scope import CATALOG, UNIT_MODES, validate
        get=lambda key,default:getattr(getattr(self.options,key,None),'value',default)
        roster=get('general_roster',0);upgrades=get('upgrade_unlock_mode',0);camps=get('camps_per_mission',0)
        mode=get('unit_unlock_mode',0)
        if any(type(v) is not int for v in (roster, upgrades, camps, mode)) or roster not in (0, 1) or upgrades not in (0, 1) or not (0 <= mode < len(UNIT_MODES)):
            raise ValueError('Unsupported roster/unit/research option value')
        if not (roster or upgrades or camps or mode==3):
            return None
        if camps == 0:
            if camps_override is not None:
                camps = camps_override
            elif getattr(self, '_v2_resolved_camps_per_mission', None) is not None:
                camps = self._v2_resolved_camps_per_mission
            else:
                from .constants import MAIN_MAP_KEYS
                content=self._validated_raw_foundry_content()
                min_c=min(sum(1 for c in content['camps'] if c['mapKey']==mk) for mk in MAIN_MAP_KEYS)
                camps = 7 if min_c >= 7 else min_c
        return validate(dict(schemaVersion=1, roster=('one_per_faction','all_nine')[roster],
            units=UNIT_MODES[mode], upgrades=('shared','per_general')[upgrades],
            campsPerMission=camps, catalogHash=CATALOG['catalogHash']))

    def scope_policy(self):
        if getattr(self, '_scope_locked', False):
            # Fast-path while still rejecting post-lock option mutation
            opts = getattr(self, 'options', None)
            sig = tuple(getattr(getattr(opts, k, None), 'value', 0) for k in ('general_roster', 'upgrade_unlock_mode', 'camps_per_mission', 'unit_unlock_mode'))
            if getattr(self, '_locked_scope_sig', None) == sig:
                return getattr(self, '_locked_scope', None)
        from .roster_scope import from_options
        value=from_options(self.options) if not self.uses_ap_logic_v2 else self._v2_scope_from_options()
        if getattr(self,'_scope_locked',False) and getattr(self,'_locked_scope',None)!=value:
            raise ValueError('Roster/item scopes changed after generation started')
        return value

    def reinforcement_policy(self):
        from .reinforcements import selected
        value=selected(self.options,self.require_supported_starters())
        if getattr(self,'_reinforcements_locked',False) and self._locked_reinforcements!=value:
            raise ValueError('Starting reinforcement policy changed during generation')
        return value

    @property
    def starter_generals(self) -> tuple[int, ...] | None:
        return self._starter_generals

    def configure_starter_generals(self, generals) -> None:
        if self._rules_configured or self._starter_selection_locked:
            raise ValueError("Starter selection cannot change after generation starts or access rules are installed")
        self._starter_generals = validate_starter_generals(generals)

    def require_supported_starters(self) -> tuple[int, ...]:
        if self.starter_generals is None:
            raise ValueError(
                "GeneralsZH production generation/export requires an explicitly supported starter set; "
                "generate_early must resolve the starting_generals_usa/china/gla options first. "
                "Aggregate faction fixtures and "
                "the runtime fallback do not establish a playable starter route."
            )
        selected = validate_starter_generals(self.starter_generals)
        if not self.uses_foundry and promotion_mode(self) != 'earned':
            raise ValueError('Shuffled promotions require Foundry content, not the development fixture')
        if self.uses_foundry:
            scope=self.scope_policy()
            if scope:
                from .roster_scope import validate
                validate(scope,selected)
            elif len(selected) != 3 or len({index // 3 for index in selected}) != 3:
                raise ValueError('Foundry requires one resolved starting general per faction')
            self.require_foundry_content()
        else:
            rules.validate_selected_clusters(options.unlock_preset_name(self.options.unlock_preset), selected)
        return selected

    def generate_early(self) -> None:
        from .reward_pool import selected_policy, plan_pool
        policy = selected_policy(self)
        unit_mode_val = getattr(getattr(self.options, 'unit_unlock_mode', None), 'value', 0)
        upgrade_mode_val = getattr(getattr(self.options, 'upgrade_unlock_mode', None), 'value', 0)
        entry_mode = getattr(getattr(self.options, 'mission_entry_mode', None), 'value', 0)
        if type(entry_mode) is not int or entry_mode not in (0, 1, 2):
            raise ValueError('Unknown mission entry mode')
        if self.uses_ap_logic_v2:
            if (unit_mode_val in (2, 3) or upgrade_mode_val == 1 or entry_mode == 2) and not self.pair_specific_camps_enabled:
                raise ValueError(
                    "unit_unlock_mode ('grouped_per_general'/'individual_general'), upgrade_unlock_mode ('per_general'), "
                    "and mission_entry_mode ('pair_specific') require pair_specific_camps: true"
                )
        elif self.pair_specific_camps_enabled:
            raise ValueError('pair_specific_camps requires content_mode: combat_lab_v2')
        _ = self.medals_required_for_boss
        _ = self.camp_check_granularity

        if self.uses_ap_logic_v2 and policy is None:
            raise ValueError('content_mode: combat_lab_v2 requires reward_mode: permanent (Supply Cache filler is retired)')
        prelim_scope = self._v2_scope_from_options() if self.uses_ap_logic_v2 else self.scope_policy()
        if prelim_scope and (policy is None or self.uses_authoring_playtest):
            raise ValueError('New roster/scopes require permanent rewards and a full-world content package')
        self._locked_reward_policy = policy
        self._reward_configuration_locked = True
        if policy is None:
            from .permanent_rewards import REWARD_ITEMS, TRAP_ITEMS
            from .individual_unit_catalog import UNITS
            from .shared_unit_catalog import UNITS as SHARED_UNITS
            from .mission_entries import ITEM_IDS as ENTRY_ITEM_IDS
            from .roster_catalog import CATALOG as ROSTER_CATALOG
            from .optional_promotions import PROMOTIONS as ALL_OPTIONAL_PROMOTIONS
            unsupported = {name for key,(name,_) in REWARD_ITEMS.items() if key not in ('starting_money','production')}
            from .reinforcements import BY_NAME
            unsupported.update(BY_NAME)
            unsupported.update(name for name,_ in TRAP_ITEMS.values())
            unsupported.update(row[4] for row in UNITS)
            unsupported.update(row[2] for row in SHARED_UNITS)
            unsupported.update(ENTRY_ITEM_IDS)
            unsupported.update(r['name'] for r in ROSTER_CATALOG['categories'])
            unsupported.update(r['name'] for r in ROSTER_CATALOG['upgrades'] if r['scope'] != 'shared')
            pmode_existing = promotion_mode(self)
            if pmode_existing != 'shuffled_optional':
                unsupported.update(r.item_name for r in ALL_OPTIONAL_PROMOTIONS if not r.legacy)
            if pmode_existing == 'earned':
                unsupported.update(r.item_name for r in ALL_OPTIONAL_PROMOTIONS)
            for field in ('start_inventory','start_inventory_from_pool'):
                if any(name in unsupported and count for name,count in getattr(getattr(self.options,field,None),'value',{}).items()):
                    raise ValueError('Starting inventory contains a permanent-mode item in an existing-mode seed')
        if self.starter_generals is None:
            self._starter_generals = tuple(range(9)) if (self.uses_ap_logic_v2 and prelim_scope and prelim_scope['roster'] == 'all_nine') else options.select_starter_generals(self.options, self.random, scope=prelim_scope)
        # Lock even a rejected random result: retrying cannot silently reroll it.
        self._starter_selection_locked = True
        if hasattr(self, '_locked_entry_mode') and self._locked_entry_mode != entry_mode:
            raise ValueError('Mission entry mode changed after generation started')
        self._locked_entry_mode = entry_mode
        if self.uses_ap_logic_v2 and policy is not None and self.uses_foundry:
            from .ap_logic_v2 import comfort_mode, scale_bundle_to_pool_v2
            from .constants import MAIN_MAP_KEYS
            from .mission_entries import starting_items as entry_starting_items
            if getattr(getattr(self.options, 'start_inventory_from_pool', None), 'value', {}):
                raise ValueError('start_inventory_from_pool requires unsupported filler replacements')
            raw_inv = Counter(getattr(getattr(self.options, 'start_inventory', None), 'value', {}))
            if entry_mode and any(name.startswith(('Playable General:', 'Mission Entry:')) and count for name, count in raw_inv.items()):
                raise ValueError('Entry-aware worlds start with exactly one general and opponent; extra starting entry grants are unsupported')
            # Select 6-9 non-conflicting camps per map BEFORE make_policy()/start_predicate() and locking scope_policy!
            scale_entry_policy = self._placeholder_entry_policy() if entry_mode else None
            scale_inv = Counter(raw_inv)
            if scale_entry_policy is not None:
                scale_inv.update(entry_starting_items(scale_entry_policy))
            cm = comfort_mode(self)
            raw_content = self._validated_raw_foundry_content()
            camps_opt = getattr(getattr(self.options, 'camps_per_mission', None), 'value', 0)
            from .reinforcements import selected as selected_reinforcements
            reinf_pol = selected_reinforcements(self.options, validate_starter_generals(self.starter_generals))
            scaled = scale_bundle_to_pool_v2(
                raw_content, policy, self.starter_generals, promotion_mode(self), scale_inv,
                scope_policy=prelim_scope, reinforcement_policy=reinf_pol,
                entry_policy=scale_entry_policy, comfort=cm,
                expanded_policy=self.expanded_reward_policy(),
                camps_per_mission=camps_opt,
                camp_check_granularity=self.camp_check_granularity,
                pair_specific_camps=self.pair_specific_camps_enabled,
                tech_building_checks_enabled=self.tech_building_checks_enabled,
                per_general_victories_enabled=self.per_general_victories_enabled,
                rng=self.random,
            )
            self._v2_scaled_content = scaled
            if set(MAIN_MAP_KEYS).issubset({c['mapKey'] for c in scaled['camps']}):
                self._v2_resolved_camps_per_mission = sum(1 for c in scaled['camps'] if c['mapKey'] == 'tank')
            if not entry_mode and self.multiworld.players == 1 and 0 <= policy.initial_cash:
                sm_copies = raw_inv.get('Progressive Starting Money', 0)
                eff_open_cash = policy.initial_cash + policy.benefit('starting_money', sm_copies)
                if eff_open_cash < 3500:
                    raise ValueError(f'Singleplayer combat_lab_v2 starting cash ({eff_open_cash}) is below minimum opening floor (3500)')

        self._locked_scope=self.scope_policy()
        self._locked_scope_sig=tuple(getattr(getattr(self.options, k, None), 'value', 0) for k in ('general_roster', 'upgrade_unlock_mode', 'camps_per_mission', 'unit_unlock_mode'))
        self._scope_locked=True
        self.require_supported_starters()
        self._locked_reinforcements=self.reinforcement_policy();self._reinforcements_locked=True
        if self._locked_reinforcements and (policy is None or not self.uses_foundry):
            raise ValueError('Starting reinforcements require permanent Foundry rewards')
        if entry_mode and policy is not None and self.uses_foundry and not self.uses_authoring_playtest:
            from .mission_entries import make_policy, start_predicate
            if getattr(self, '_mission_entry_policy', None) is None:
                self._mission_entry_policy = make_policy(
                    ('legacy', 'shared', 'pair_specific')[entry_mode],
                    self.starter_generals,
                    self.random,
                    reachable=start_predicate(self, ('legacy', 'shared', 'pair_specific')[entry_mode]),
                    allow_external_start=self.multiworld.players > 1,
                    pair_specific_camps=self.pair_specific_camps_enabled,
                )
        if self.uses_foundry:
            if self.uses_entry_estimates:
                from .mission_entries import validate_estimate_content
                validate_estimate_content(self)
            if policy is not None:
                if getattr(getattr(self.options, 'start_inventory_from_pool', None), 'value', {}):
                    raise ValueError('start_inventory_from_pool requires unsupported filler replacements')
                inventory = getattr(getattr(self.options, 'start_inventory', None), 'value', {})
                inventory = Counter(inventory)
                from .mission_entries import selected as entry_policy, starting_items
                if entry_policy(self):
                    starts = starting_items(entry_policy(self))
                    if any(name.startswith(('Playable General:', 'Mission Entry:')) and count
                           for name, count in inventory.items()):
                        raise ValueError('Entry-aware worlds start with exactly one general and opponent; extra starting entry grants are unsupported')
                    inventory.update(starts)
                if self.uses_ap_logic_v2:
                    from .ap_logic_v2 import comfort_mode, plan_pool_v2
                    cm = comfort_mode(self)
                    _, rep = plan_pool_v2(
                        self.require_foundry_content(), policy, self.starter_generals, promotion_mode(self), inventory,
                        scope_policy=self.scope_policy(), reinforcement_policy=self.reinforcement_policy(),
                        entry_policy=entry_policy(self), comfort=cm,
                        expanded_policy=self.expanded_reward_policy(),
                        camp_check_granularity=self.camp_check_granularity,
                        pair_specific_camps=self.pair_specific_camps_enabled,
                        tech_building_checks_enabled=self.tech_building_checks_enabled,
                        per_general_victories_enabled=self.per_general_victories_enabled,
                        rng=getattr(self, 'random', None),
                    )
                    self._planned_pool_report = rep
                else:
                    plan_pool(self.require_foundry_content(), policy, self.starter_generals, promotion_mode(self), inventory, authoring_playtest=self.uses_authoring_playtest,scope_policy=self.scope_policy(),reinforcement_policy=self.reinforcement_policy(),entry_policy=entry_policy(self))
            if self.uses_authoring_playtest:
                from .authoring_playtest import validate
                validate(self, policy)
                return
            if not self.uses_entry_estimates and not self.uses_ap_logic_v2:
                gaps = progression_gaps(self.require_foundry_content(), self.starter_generals, promotion_mode(self), reward_policy=policy,scope_policy=self.scope_policy())
                if gaps:
                    raise ValueError('Foundry progression is incomplete: ' + '; '.join(gaps))
            if getattr(self, '_mission_entry_policy', None):
                from .mission_entries import starting_items
                for name in starting_items(self._mission_entry_policy):
                    if not any(item.name == name for item in self.multiworld.precollected_items[self.player]):
                        self.multiworld.push_precollected(self.create_item(name))

    def create_regions(self) -> None:
        regions.create_regions(self)
        locations.create_mission_locations(self)
        locations.create_cluster_locations(self)
        locations.create_mission_events(self)

    def create_items(self) -> None:
        items.create_all_items(self)

    def create_item(self, name: str) -> items.GeneralsZHItem:
        return items.create_item(self, name)

    def set_rules(self) -> None:
        rules.set_rules(self)
        self._rules_configured = True
        if getattr(self, '_mission_entry_policy', None):
            from .mission_entries import validate_start_opportunity
            validate_start_opportunity(self)

    def get_filler_item_name(self) -> str:
        return items.get_filler_item_name(self)

    def fill_slot_data(self) -> Mapping[str, Any]:
        from .free_upgrades import POLICY
        from .roster_scope import upgrade_policy as scoped_upgrades
        selected = self.require_supported_starters()
        seed_name = getattr(self.multiworld, "seed_name", "unknown-seed")
        slot_name = self.multiworld.get_player_name(self.player)
        if self.uses_foundry:
            from .reward_pool import selected_policy
            policy = selected_policy(self)
            pool_report = None
            if policy is not None:
                _, pool_report = self.require_reward_pool() # Refuse unsupported item counts before any payload is returned.
            extra_seed_kwargs = {}
            if self.uses_ap_logic_v2:
                from .expanded_rewards import policy as build_expanded_policy
                extra_seed_kwargs = dict(
                    expanded_rewards_policy=build_expanded_policy(self.expanded_reward_policy()),
                    filler_policy=self.filler_policy(),
                    medals_required_for_boss=self.medals_required_for_boss,
                    camp_check_granularity=self.camp_check_granularity,
                    pair_specific_camps=self.pair_specific_camps_enabled,
                    tech_building_checks_enabled=self.tech_building_checks_enabled,
                    per_general_victories_enabled=self.per_general_victories_enabled,
                    warnings=(pool_report or {}).get('warnings') or None,
                )
            payload = build_seed_data(self.require_foundry_content(), str(seed_name), slot_name,
                                   f'{seed_name}:{self.player}', starter_generals=selected,
                                   promotion_policy={'schemaVersion': 2 if promotion_mode(self) == 'shuffled_optional' else 1,
                                                     'mode': promotion_mode(self)},
                                   upgrade_policy=POLICY if not self.scope_policy() else scoped_upgrades(self.scope_policy()),
                                   scope_policy=self.scope_policy(),
                                   reinforcement_policy=self.reinforcement_policy(),
                                   entry_policy=getattr(self, '_mission_entry_policy', None),
                                   reward_policy=policy.to_dict() if policy is not None else None,
                                   skip_camp_context_review=self.uses_ap_logic_v2,
                                   **extra_seed_kwargs)
            if self.uses_authoring_playtest:
                from .authoring_playtest import declaration
                payload['authoringPlaytest'] = declaration(self.require_reward_pool()[1])
            if self.uses_entry_estimates:
                payload['authoringEstimate'] = {'schemaVersion': 1, 'qualification': 'unqualified_until_played'}
            return payload
        preset = options.unlock_preset_name(self.options.unlock_preset)
        return build_testing_slot_data(
            seed_id=str(seed_name),
            slot_name=slot_name,
            session_nonce=f"{seed_name}:{self.player}",
            unlock_preset=preset,
            starter_generals=selected,
        )
