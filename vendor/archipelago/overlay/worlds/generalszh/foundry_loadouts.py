"""Explicit lab-supported loadouts. These are not research grants to a player."""
PREFIXES = ('AirF_', 'Lazr_', 'SupW_', 'Tank_', 'Nuke_', 'Infa_', 'Demo_', 'Slth_', 'Chem_', 'Toxin_', 'CombatLab_')
UPGRADES = {
    'Upgrade_AmericaCountermeasures': ('AmericaVehicleComanche',),
    'Upgrade_AmericaBattleDrone': ('AmericaTankCrusader', 'AmericaTankPaladin'),
    'Tank_Upgrade_ChinaTankAutoLoader': ('ChinaTankBattleMaster',),
    'Upgrade_ChinaBlackNapalm': ('ChinaTankDragon', 'ChinaVehicleInfernoCannon'),
    'Upgrade_GLAScorpionRocket': ('GLATankScorpion',),
    'Upgrade_GLAToxinShells': ('GLATankScorpion', 'GLATankMarauder'),
    'Upgrade_GLAAnthraxBeta': ('GLATankScorpion', 'GLATankMarauder'),
    'Upgrade_GLABuggyAmmo': ('GLAVehicleRocketBuggy',),
    'Upgrade_GLAArmTheMob': ('GLAInfantryAngryMobNexus',),
    'Upgrade_ChinaOverlordGattlingCannon': ('ChinaTankOverlord', 'ChinaTankEmperor'),
    'Upgrade_ChinaOverlordPropagandaTower': ('ChinaTankOverlord',),
}


def validate_loadout(template, upgrades, flags):
    if any(not isinstance(values, list) or any(not isinstance(v, str) for v in values)
           or len(values) != len(set(values)) for values in (upgrades, flags)):
        raise ValueError('Loadout arrays must contain unique names')
    core = next((template[len(p):] for p in PREFIXES if template.startswith(p)), template)
    for name in upgrades:
        if core not in UPGRADES.get(name, ()) or (name == 'Tank_Upgrade_ChinaTankAutoLoader' and template != 'Tank_ChinaTankBattleMaster'):
            raise ValueError(f'Unsupported upgrade {name} for {template}')
    if ('Upgrade_GLAToxinShells' in upgrades) != ('Upgrade_GLAAnthraxBeta' in upgrades):
        raise ValueError('Toxin Shells require the approved Anthrax Beta loadout')
    if {'Upgrade_ChinaOverlordGattlingCannon', 'Upgrade_ChinaOverlordPropagandaTower'} <= set(upgrades):
        raise ValueError('Conflicting Overlord attachments')
    if len(flags) > 1 or (flags and core not in {
        'CRATEUPGRADE_ONE': ('GLAVehicleTechnical',),
        'CRATEUPGRADE_TWO': ('GLAVehicleTechnical', 'GLATankMarauder'),
    }.get(flags[0], ())):
        raise ValueError('Unsupported salvage/weapon-set loadout')


def materialize_correction(profile):
    import hashlib
    correction = profile.get('nativeObjectCorrections', {})
    text = correction.get('content', '')
    if correction.get('kind') == 'combat_arena_map_ini' and text:
        # The source JSON stores normalized text, but the donor pin covers CRLF
        # bytes. Restore only line endings and demand the original byte hash.
        for data in (text.encode('utf-8'), text.replace('\r\n', '\n').replace('\n', '\r\n').encode('utf-8')):
            if hashlib.sha256(data).hexdigest() == correction.get('sha256'): return data
    raise ValueError('Missing or changed Marauder correction provenance')
