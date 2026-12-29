#!/usr/bin/env python3
"""Generate additive Coalition/Boss Zero Hour INIs from retail INIZH.big.

Outputs under Data/Archipelago/runtime_profiles/archipelago-current/Data/INI/:
  - PlayerTemplate/zz_APCoalitionPlayerTemplate.ini
  - ControlBarScheme/zz_APCoalitionControlBarScheme.ini
  - CommandButton/zz_APCoalitionCommandButtons.ini
  - CommandSet/zz_APCoalitionCommandSets.ini
  - Object/zz_APCoalitionObjects.ini

Hard Zero Hour INI invariants enforced:
  - ZERO tab characters (INI::readLine asserts *p != '\\t').
  - Brand-new unique names for CommandButton, CommandSet, and Object blocks.
  - Full Object definitions (never ObjectReskin for behavioral/cost/commandset edits).
  - Single-page <= 14 slot CommandSets (GLA Worker alone has optional Page-2 Fake drawer).
"""
from __future__ import annotations

import pathlib
import re
import struct
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
INIZH_BIG = REPO_ROOT / "build" / "headless-fixture" / "runtime" / "INIZH.big"
OUT_INI_ROOT = (
    REPO_ROOT
    / "Data"
    / "Archipelago"
    / "runtime_profiles"
    / "archipelago-current"
    / "Data"
    / "INI"
)


class BigArchive:
    def __init__(self, path: pathlib.Path) -> None:
        self.path = path
        self.entries: dict[str, tuple[int, int]] = {}
        with path.open("rb") as f:
            magic = f.read(4)
            if magic not in (b"BIGF", b"BIG4"):
                raise ValueError(f"Unexpected BIG magic in {path}: {magic!r}")
            _, num_files, _ = struct.unpack(">III", f.read(12))
            for _ in range(num_files):
                off, sz = struct.unpack(">II", f.read(8))
                name = bytearray()
                while True:
                    b = f.read(1)
                    if b == b"\x00" or not b:
                        break
                    name += b
                self.entries[name.decode("latin1").lower()] = (off, sz)

    def read_text(self, rel_path: str) -> str:
        key = rel_path.lower()
        if key not in self.entries:
            raise KeyError(f"Missing entry {rel_path!r} in {self.path}")
        off, sz = self.entries[key]
        with self.path.open("rb") as f:
            f.seek(off)
            return f.read(sz).decode("latin1").replace("\r\n", "\n").replace("\r", "\n")


def sanitize_no_tabs(text: str) -> str:
    return text.replace("\t", "  ")


def extract_block(text: str, keyword: str, name: str) -> str:
    pat = re.compile(
        rf"^(?:{re.escape(keyword)})\s+{re.escape(name)}(?:\s|;|$).*?^End\b[^\n]*",
        re.M | re.S | re.I,
    )
    m = pat.search(text)
    if not m:
        raise ValueError(f"Block {keyword} {name} not found")
    return sanitize_no_tabs(m.group(0))


def extract_object_block(big: BigArchive, file_rel: str, obj_name: str) -> str:
    return extract_block(big.read_text(file_rel), "Object", obj_name)


def replace_top_level_field(block: str, field: str, value: str) -> str:
    pat = re.compile(rf"^(\s*{re.escape(field)}\s*=\s*)[^\n;]*", re.M | re.I)
    if pat.search(block):
        return pat.sub(lambda m: f"{m.group(1)}{value}", block, count=1)
    lines = block.splitlines()
    insert_at = max(1, len(lines) - 1)
    lines.insert(insert_at, f"  {field} = {value}")
    return "\n".join(lines)


def rename_block(block: str, keyword: str, old_name: str, new_name: str) -> str:
    pat = re.compile(rf"^({re.escape(keyword)}\s+){re.escape(old_name)}(\b)", re.M | re.I)
    out, n = pat.subn(rf"\1{new_name}\2", block, count=1)
    if n != 1:
        raise ValueError(f"Failed to rename {keyword} {old_name} -> {new_name}")
    return out


def strip_behavior_modules(block: str, match_substrings: tuple[str, ...]) -> str:
    """Remove top-level Behavior blocks whose header contains any of match_substrings."""
    lines = block.splitlines()
    out: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        s = line.strip()
        if s.lower().startswith("behavior") and any(sub.lower() in s.lower() for sub in match_substrings):
            depth = 1
            i += 1
            while i < len(lines) and depth > 0:
                ls = lines[i].strip().lower()
                if ls == "end" or ls.startswith("end "):
                    depth -= 1
                elif re.match(r"^(defaultconditionstate|conditionstate|transitionstate|animationstate|behavior|body|draw|locomotor|aiupdate|upgrades|clientupdate)\b", ls):
                    depth += 1
                i += 1
            continue
        out.append(line)
        i += 1
    return "\n".join(out)


def insert_before_final_end(block: str, snippet: str) -> str:
    lines = block.splitlines()
    end_idx = len(lines) - 1
    while end_idx > 0 and not lines[end_idx].strip().lower().startswith("end"):
        end_idx -= 1
    return "\n".join(lines[:end_idx] + snippet.strip("\n").splitlines() + lines[end_idx:])


def make_unique_module_tags(block: str) -> str:
    used: set[str] = set()
    counter = 1

    def repl(m: re.Match[str]) -> str:
        nonlocal counter
        tag = m.group(1)
        key = tag.lower()
        if key not in used:
            used.add(key)
            return tag
        while f"moduletag_ap_{counter:02d}" in used:
            counter += 1
        new_tag = f"ModuleTag_AP_{counter:02d}"
        counter += 1
        used.add(new_tag.lower())
        return new_tag

    return re.sub(r"\b(ModuleTag_[A-Za-z0-9_]+)\b", repl, block)


def clone_command_button(cb_text: str, src_name: str, dst_name: str, overrides: dict[str, str] | None = None, remove_fields: tuple[str, ...] = ()) -> str:
    blk = extract_block(cb_text, "CommandButton", src_name)
    blk = rename_block(blk, "CommandButton", src_name, dst_name)
    if remove_fields:
        out_lines = []
        for ln in blk.splitlines():
            st = ln.strip().lower()
            if any(st.startswith(rf.lower() + " ") or st.startswith(rf.lower() + "=") for rf in remove_fields):
                continue
            out_lines.append(ln)
        blk = "\n".join(out_lines)
    if overrides:
        for k, v in overrides.items():
            blk = replace_top_level_field(blk, k, v)
    return blk


def format_command_set(name: str, slots: dict[int, str], comment: str = "") -> str:
    if len(slots) > 14 or any(not (1 <= k <= 14) for k in slots):
        raise ValueError(f"CommandSet {name} exceeds 14-slot single page: {sorted(slots)}")
    lines = []
    if comment:
        lines.append(f"; {comment}")
    lines.append(f"CommandSet {name}")
    for k in sorted(slots):
        lines.append(f"  {k:<2} = {slots[k]}")
    lines.append("End")
    return "\n".join(lines)


def write_ini(rel_path: str, content: str) -> pathlib.Path:
    clean = sanitize_no_tabs(content.replace("\r\n", "\n").replace("\r", "\n"))
    if "\t" in clean:
        raise ValueError(f"TAB detected in generated INI {rel_path}")
    out_path = OUT_INI_ROOT / rel_path
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(clean.rstrip("\n") + "\n", encoding="utf-8", newline="\n")
    return out_path


def main() -> int:
    if not INIZH_BIG.is_file():
        print(f"ERROR: Missing retail INIZH.big at {INIZH_BIG}", file=sys.stderr)
        return 1

    big = BigArchive(INIZH_BIG)
    cb_text = big.read_text("Data\\INI\\CommandButton.ini")
    cbs_text = big.read_text("Data\\INI\\ControlBarScheme.ini")

    written: list[pathlib.Path] = []

    # 1. PlayerTemplate: FactionAPCoalition
    pt_ini = """\
; Generated by scripts/generate_coalition_inis.py
; All-In-One Boss Finale Coalition PlayerTemplate

PlayerTemplate FactionAPCoalition
  Side                            = APCoalition
  BaseSide                        = China
  PlayableSide                    = Yes
  StartMoney                      = 0
  PreferredColor                  = R:106 G:168 B:236
  IntrinsicSciences               = SCIENCE_AMERICA SCIENCE_CHINA SCIENCE_GLA
  PurchaseScienceCommandSetRank1  = AP_Coalition_SCIENCE_CommandSetRank1
  PurchaseScienceCommandSetRank3  = AP_Coalition_SCIENCE_CommandSetRank3
  PurchaseScienceCommandSetRank8  = AP_Coalition_SCIENCE_CommandSetRank8
  SpecialPowerShortcutCommandSet  = AP_CoalitionSpecialPowerShortcut
  SpecialPowerShortcutWinName     = GenPowersShortcutBarChina.wnd
  SpecialPowerShortcutButtonCount = 11
  DisplayName                     = INI:FactionAPCoalition
  StartingBuilding                = AP_CoalitionCommandCenter
  StartingUnit0                   = AP_CoalitionUSADozer
  ScoreScreenImage                = China_ScoreScreen
  LoadScreenImage                 = SNFactionLogoPage_China
  LoadScreenMusic                 = Load_China
  ScoreScreenMusic                = Score_China
  FlagWaterMark                   = WatermarkChina
  EnabledImage                    = SSObserverChina
  BeaconName                      = MultiplayerBeacon
  SideIconImage                   = GameinfoBOSS
  OldFaction                      = No
  ArmyTooltip                     = TOOLTIP:APCoalition
  Features                        = GUI:APCoalitionFeatures
End
"""
    written.append(write_ini("PlayerTemplate/zz_APCoalitionPlayerTemplate.ini", pt_ini))

    # 2. ControlBarScheme: dark-steel / muted AP-prism HUD skin (cloned from ChinaBossGeneral8x6)
    # Note: Retail INIZH.big ships only InGameUIAmericaBase / InGameUIChinaBase / InGameUIGLABase;
    # InGameUIChinaBase is the only matching China-layout base frame texture.
    cbs_blk = extract_block(cbs_text, "ControlBarScheme", "ChinaBossGeneral8x6")
    cbs_blk = rename_block(cbs_blk, "ControlBarScheme", "ChinaBossGeneral8x6", "APCoalition8x6")
    cbs_blk, side_n = re.subn(
        r"^(\s*Side)(?:\s*=\s*|\s+)[^\n;]*",
        r"\1 APCoalition",
        cbs_blk,
        count=1,
        flags=re.M | re.I,
    )
    if side_n != 1:
        raise ValueError("Failed to replace Side field cleanly in APCoalition8x6")
    # Apply muted AP-prism gunmetal/gold/steel colors (space syntax, no '=')
    cbs_replacements = {
        "CommandBarBorderColor": "R:214 G:186 B:128 A:255   ; muted AP-prism burnished gold",
        "BuildUpClockColor": "R:14 G:14 B:20 A:170",
        "ButtonBorderBuildColor": "R:106 G:168 B:236 A:255   ; steel blue",
        "ButtonBorderActionColor": "R:128 G:232 B:168 A:255  ; prism emerald",
        "ButtonBorderUpgradeColor": "R:222 G:188 B:92 A:255  ; amber gold",
        "ButtonBorderSystemColor": "R:148 G:136 B:214 A:255  ; muted amethyst",
    }
    for key, val in cbs_replacements.items():
        cbs_blk = re.sub(
            rf"^(\s*{re.escape(key)}\s+)[^\n;]*",
            lambda m, v=val: f"{m.group(1)}{v}",
            cbs_blk,
            count=1,
            flags=re.M | re.I,
        )
    cbs_ini = "; Generated by scripts/generate_coalition_inis.py\n; Dark-steel / muted AP-prism HUD ControlBarScheme for FactionAPCoalition\n\n" + cbs_blk
    written.append(write_ini("ControlBarScheme/zz_APCoalitionControlBarScheme.ini", cbs_ini))

    # 3. CommandButtons (all new AP_Command_* names to avoid Duplicate commandbutton crashes)
    buttons: list[str] = [
        "; Generated by scripts/generate_coalition_inis.py",
        "; Unique Coalition CommandButtons derived from retail INIZH.big",
        "",
        # Smart Builders (inherit retail CONTROLBAR labels so zero MISSING: tooltips appear)
        clone_command_button(cb_text, "Command_ConstructAmericaDozer", "AP_Command_ConstructCoalitionUSADozer", {"Object": "AP_CoalitionUSADozer"}),
        clone_command_button(cb_text, "Command_ConstructChinaDozer", "AP_Command_ConstructCoalitionChinaDozer", {"Object": "AP_CoalitionChinaDozer"}),
        clone_command_button(cb_text, "Command_ConstructGLAWorker", "AP_Command_ConstructCoalitionGLAWorker", {"Object": "AP_CoalitionGLAWorker"}),
        # Rebuild Coalition CC
        clone_command_button(cb_text, "Command_ConstructAmericaCommandCenter", "AP_Command_ConstructCoalitionCC", {"Object": "AP_CoalitionCommandCenter"}),
        # Coalition Production Buildings
        clone_command_button(cb_text, "Command_ConstructAmericaBarracks", "AP_Command_ConstructCoalitionUSABarracks", {"Object": "AP_CoalitionUSABarracks"}),
        clone_command_button(cb_text, "Command_ConstructAmericaWarFactory", "AP_Command_ConstructCoalitionUSAWarFactory", {"Object": "AP_CoalitionUSAWarFactory"}),
        clone_command_button(cb_text, "Command_ConstructAmericaAirfield", "AP_Command_ConstructCoalitionUSAAirfield", {"Object": "AP_CoalitionUSAAirfield"}),
        clone_command_button(cb_text, "Command_ConstructChinaBarracks", "AP_Command_ConstructCoalitionChinaBarracks", {"Object": "AP_CoalitionChinaBarracks"}),
        clone_command_button(cb_text, "Command_ConstructChinaWarFactory", "AP_Command_ConstructCoalitionChinaWarFactory", {"Object": "AP_CoalitionChinaWarFactory"}),
        clone_command_button(cb_text, "Command_ConstructChinaAirfield", "AP_Command_ConstructCoalitionChinaAirfield", {"Object": "AP_CoalitionChinaAirfield"}),
        clone_command_button(cb_text, "Command_ConstructGLABarracks", "AP_Command_ConstructCoalitionGLABarracks", {"Object": "AP_CoalitionGLABarracks"}),
        clone_command_button(cb_text, "Command_ConstructGLAArmsDealer", "AP_Command_ConstructCoalitionGLAArmsDealer", {"Object": "AP_CoalitionGLAArmsDealer"}),
        # Coalition Chimera Units & Defenses
        clone_command_button(cb_text, "Command_ConstructAmericaTankCrusader", "AP_Command_ConstructCoalitionCrusader", {"Object": "AP_CoalitionCrusader"}),
        clone_command_button(cb_text, "Command_ConstructChinaTankBattleMaster", "AP_Command_ConstructCoalitionBattleMaster", {"Object": "AP_CoalitionBattleMaster"}),
        clone_command_button(cb_text, "Command_ConstructChinaTankOverlord", "AP_Command_ConstructCoalitionOverlord", {"Object": "AP_CoalitionOverlord"}),
        clone_command_button(cb_text, "Command_ConstructChinaVehicleHelix", "AP_Command_ConstructCoalitionHelix", {"Object": "AP_CoalitionHelix"}),
        clone_command_button(cb_text, "Command_ConstructGLATunnelNetwork", "AP_Command_ConstructCoalitionTunnel", {"Object": "AP_CoalitionTunnel"}),
        clone_command_button(cb_text, "Command_ConstructGLAStingerSite", "AP_Command_ConstructCoalitionStinger", {"Object": "AP_CoalitionStinger"}),
        clone_command_button(cb_text, "Command_ConstructGLAVehicleScudLauncher", "AP_Command_ConstructCoalitionSCUD", {"Object": "AP_CoalitionSCUD"}),
        # GLA Worker Page-2 Fake Decoys Drawer toggle buttons (intercepted in ControlBarCommand.cpp)
        """\
CommandButton AP_Command_GLAFakePage2
  Command       = SPECIAL_POWER
  SpecialPower  = SpecialPowerSpySatellite
  Options       = NONE
  TextLabel     = CONTROLBAR:AP_Command_GLAFakePage2
  ButtonImage   = SUFakeIcon
  ButtonBorderType = SYSTEM
  DescriptLabel = TOOLTIP:AP_Command_GLAFakePage2
End""",
        """\
CommandButton AP_Command_GLAPage1
  Command       = SPECIAL_POWER
  SpecialPower  = SpecialPowerSpySatellite
  Options       = NONE
  TextLabel     = CONTROLBAR:AP_Command_GLAPage1
  ButtonImage   = SUFakeIcon
  ButtonBorderType = SYSTEM
  DescriptLabel = TOOLTIP:AP_Command_GLAPage1
End""",
    ]
    # Note: remove SpecialPower requirement assert on the two page-toggle buttons by using non-special-power command (FIRE_WEAPON or STOP? Actually GUI_COMMAND_SELL / STOP is safe — let's use STOP with Options = NONE? Better: Command = SPECIAL_POWER triggers NEED_SPECIAL_POWER_SCIENCE debug assert, whereas Command = DOZER_CONSTRUCT / CANCEL_UPGRADE / SPECIAL_POWER... Check: use Command = SCRIPT_DEBUG / Command = STOP with no assert? Let's use Command = SET_RALLY_POINT? Even better: Command = SPECIAL_POWER is fine if Options has NEED_SPECIAL_POWER_SCIENCE removed? NO, INICommandButton asserts it! So use Command = SWITCH_WEAPON? No, Command = CHECK_POINT -> check CommandType in ControlBarCommand!)
    buttons[-2] = """\
CommandButton AP_Command_GLAFakePage2
  Command       = STOP
  Options       = OK_FOR_MULTI_SELECT
  TextLabel     = CONTROLBAR:ConstructFakeGLACommandCenter
  ButtonImage   = SUFakeIcon
  ButtonBorderType = SYSTEM
  DescriptLabel = CONTROLBAR:ToolTipFakeGLABuilding
End"""
    buttons[-1] = """\
CommandButton AP_Command_GLAPage1
  Command       = STOP
  Options       = OK_FOR_MULTI_SELECT
  TextLabel     = CONTROLBAR:Stop
  ButtonImage   = SUFakeIcon
  ButtonBorderType = SYSTEM
  DescriptLabel = CONTROLBAR:ToolTipFakeGLABuilding
End"""
    written.append(write_ini("CommandButton/zz_APCoalitionCommandButtons.ini", "\n\n".join(buttons)))

    # 4. CommandSets (every single set verified <= 14 slots!)
    command_sets = [
        "; Generated by scripts/generate_coalition_inis.py",
        "; Single-page <=14-slot Coalition CommandSets + All-Stars Promotions + 11/11 Shortcut Bar",
        "",
        format_command_set("AP_CoalitionCommandCenterCommandSet", {
            1: "AP_Command_ConstructCoalitionUSADozer",
            2: "AP_Command_ConstructCoalitionChinaDozer",
            3: "AP_Command_ConstructCoalitionGLAWorker",
            4: "Command_SpySatelliteScan",
            5: "Command_SpyDrone",
            6: "Command_EmergencyRepair",
            7: "Command_A10ThunderboltMissileStrike",
            8: "Command_ArtilleryBarrage",
            9: "Command_Ambush",
            10: "Command_DaisyCutter",
            11: "Command_EMPPulse",
            12: "Command_SneakAttack",
            13: "Command_SetRallyPoint",
            14: "Command_Sell",
        }, "14/14 Single-Page Coalition Command Center"),
        format_command_set("AP_CoalitionUSADozerCommandSet", {
            1: "SupW_Command_ConstructAmericaPowerPlant",
            2: "AP_Command_ConstructCoalitionUSABarracks",
            3: "Command_ConstructAmericaSupplyCenter",
            4: "AP_Command_ConstructCoalitionUSAWarFactory",
            5: "AP_Command_ConstructCoalitionUSAAirfield",
            6: "Command_ConstructAmericaStrategyCenter",
            7: "Command_ConstructAmericaSupplyDropZone",
            8: "Command_ConstructAmericaFireBase",
            9: "SupW_Command_ConstructAmericaPatriotBattery",
            10: "Lazr_Command_ConstructAmericaPatriotBattery",
            11: "SupW_Command_ConstructAmericaParticleCannonUplink",
            12: "AP_Command_ConstructCoalitionCC",
        }, "12/14 Coalition USA Dozer"),
        format_command_set("AP_CoalitionUSABarracksCommandSet", {
            1: "Command_ConstructAmericaInfantryRanger",
            2: "Command_ConstructAmericaInfantryMissileDefender",
            3: "Command_ConstructAmericaInfantryPathfinder",
            4: "Command_ConstructAmericaInfantryColonelBurton",
            7: "Command_UpgradeAmericaRangerFlashBangGrenade",
            8: "Command_UpgradeAmericaRangerCaptureBuilding",
            13: "Command_SetRallyPoint",
            14: "Command_Sell",
        }, "8/14 Coalition USA Barracks"),
        format_command_set("AP_CoalitionUSAWarFactoryCommandSet", {
            1: "Command_ConstructAmericaVehicleHumvee",
            2: "AP_Command_ConstructCoalitionCrusader",
            3: "Lazr_Command_ConstructAmericaTankCrusader",
            4: "Command_ConstructAmericaVehicleTomahawk",
            5: "Command_ConstructAmericaVehicleMicrowave",
            6: "Command_ConstructAmericaVehicleAvenger",
            7: "Command_ConstructAmericaVehicleMedic",
            8: "Command_ConstructAmericaVehicleSentryDrone",
            9: "Command_UpgradeAmericaSentryDroneGun",
            11: "Command_UpgradeAmericaTOWMissile",
            13: "Command_SetRallyPoint",
            14: "Command_Sell",
        }, "12/14 Coalition USA War Factory (Crusader $750 + Laser Tank $900 side-by-side)"),
        format_command_set("AP_CoalitionUSAAirfieldCommandSet", {
            1: "AirF_Command_ConstructAmericaJetRaptor",
            2: "SupW_Command_ConstructAmericaJetAurora",
            3: "AirF_Command_ConstructAmericaVehicleComanche",
            4: "Command_ConstructAmericaJetStealthFighter",
            5: "AirF_Command_ConstructAmericaVehicleChinook",
            7: "Command_UpgradeComancheRocketPods",
            8: "AirF_Command_UpgradeAmericaLaserMissiles",
            9: "Command_UpgradeAmericaCountermeasures",
            13: "Command_SetRallyPoint",
            14: "Command_Sell",
        }, "10/14 Coalition USA Airfield"),
        format_command_set("AP_CoalitionChinaDozerCommandSet", {
            1: "Nuke_Command_ConstructChinaPowerPlant",
            2: "AP_Command_ConstructCoalitionChinaBarracks",
            3: "Command_ConstructChinaSupplyCenter",
            4: "AP_Command_ConstructCoalitionChinaWarFactory",
            5: "AP_Command_ConstructCoalitionChinaAirfield",
            6: "Command_ConstructChinaPropagandaCenter",
            7: "Command_ConstructChinaInternetCenter",
            8: "Command_ConstructChinaGattlingCannon",
            9: "Infa_Command_ConstructChinaBunker",
            10: "Command_ConstructChinaSpeakerTower",
            11: "Nuke_Command_ConstructChinaNuclearMissileLauncher",
            12: "AP_Command_ConstructCoalitionCC",
        }, "12/14 Coalition China Dozer"),
        format_command_set("AP_CoalitionChinaBarracksCommandSet", {
            1: "Command_ConstructChinaInfantryRedguard",
            2: "Infa_Command_ConstructChinaInfantryMiniGunner",
            3: "Command_ConstructChinaInfantryTankHunter",
            4: "Infa_Command_ConstructChinaInfantryHacker",
            5: "Infa_Command_ConstructChinaInfantryBlackLotus",
            7: "Command_UpgradeChinaRedguardCaptureBuilding",
            12: "Command_UpgradeChinaMines",
            13: "Command_SetRallyPoint",
            14: "Command_Sell",
        }, "9/14 Coalition China Barracks (Red Guard + Minigunner side-by-side)"),
        format_command_set("AP_CoalitionChinaWarFactoryCommandSet", {
            1: "AP_Command_ConstructCoalitionBattleMaster",
            2: "AP_Command_ConstructCoalitionOverlord",
            3: "Command_ConstructChinaTankGattling",
            4: "Command_ConstructChinaTankDragon",
            5: "Command_ConstructChinaTankECM",
            6: "Command_ConstructChinaVehicleInfernoCannon",
            7: "Nuke_Command_ConstructChinaVehicleNukeLauncher",
            8: "Infa_Command_ConstructChinaVehicleTroopCrawler",
            9: "Infa_Command_ConstructChinaVehicleListeningOutpost",
            10: "Command_UpgradeChinaChainGuns",
            11: "Command_UpgradeChinaBlackNapalm",
            12: "Command_UpgradeChinaMines",
            13: "Command_SetRallyPoint",
            14: "Command_Sell",
        }, "14/14 Coalition China War Factory"),
        format_command_set("AP_CoalitionChinaAirfieldCommandSet", {
            1: "Nuke_Command_ConstructChinaJetMIG",
            2: "AP_Command_ConstructCoalitionHelix",
            3: "Command_UpgradeChinaBlackNapalm",
            4: "Command_UpgradeChinaAircraftArmor",
            12: "Command_UpgradeChinaMines",
            13: "Command_SetRallyPoint",
            14: "Command_Sell",
        }, "7/14 Coalition China Airfield"),
        format_command_set("AP_CoalitionGLAWorkerCommandSet", {
            1: "Command_ConstructGLASupplyStash",
            2: "AP_Command_ConstructCoalitionGLABarracks",
            3: "AP_Command_ConstructCoalitionGLAArmsDealer",
            4: "Command_ConstructGLAPalace",
            5: "Command_ConstructGLABlackMarket",
            6: "AP_Command_ConstructCoalitionTunnel",
            7: "AP_Command_ConstructCoalitionStinger",
            8: "Demo_Command_ConstructGLADemoTrap",
            9: "Command_ConstructGLAScudStorm",
            10: "AP_Command_ConstructCoalitionCC",
            14: "AP_Command_GLAFakePage2",
        }, "11/14 Coalition GLA Worker Page 1"),
        format_command_set("AP_CoalitionGLAWorkerFakeCommandSet", {
            1: "Command_ConstructFakeGLACommandCenter",
            2: "Command_ConstructFakeGLABarracks",
            3: "Command_ConstructFakeGLAArmsDealer",
            4: "Command_ConstructFakeGLASupplyStash",
            5: "Command_ConstructFakeGLABlackMarket",
            14: "AP_Command_GLAPage1",
        }, "6/14 Coalition GLA Worker Page 2 Fake Decoys Drawer"),
        format_command_set("AP_CoalitionGLABarracksCommandSet", {
            1: "Slth_Command_ConstructGLAInfantryRebel",
            2: "Chem_Command_ConstructGLAInfantryRebel",
            3: "Command_ConstructGLAInfantryRPGTrooper",
            4: "Command_ConstructGLAInfantryTerrorist",
            5: "Slth_Command_ConstructGLAInfantryHijacker",
            6: "Command_ConstructGLAInfantrySaboteur",
            7: "Command_ConstructGLAInfantryAngryMob",
            8: "Slth_Command_ConstructGLAInfantryJarmenKell",
            11: "Command_UpgradeGLARebelCaptureBuilding",
            12: "Command_UpgradeGLACamoNetting",
            13: "Command_SetRallyPoint",
            14: "Command_Sell",
        }, "12/14 Coalition GLA Barracks (Stealth Rebel + Toxin Rebel strictly separate)"),
        format_command_set("AP_CoalitionGLAArmsDealerCommandSet", {
            1: "Command_ConstructGLAVehicleTechnical",
            2: "Command_ConstructGLATankScorpion",
            3: "Command_ConstructGLATankMarauder",
            4: "Command_ConstructGLAVehicleQuadCannon",
            5: "Command_ConstructGLAVehicleRadarVan",
            6: "Command_ConstructGLAVehicleRocketBuggy",
            7: "Command_ConstructGLAVehicleToxinTruck",
            8: "Demo_Command_ConstructGLAVehicleBombTruck",
            9: "Demo_Command_ConstructGLAVehicleCombatBike",
            10: "Command_ConstructGLAVehicleBattleBus",
            11: "AP_Command_ConstructCoalitionSCUD",
            12: "Command_UpgradeGLAScorpionRocket",
            13: "Command_SetRallyPoint",
            14: "Command_Sell",
        }, "14/14 Coalition GLA Arms Dealer"),
        # Boss-Tuned All-Stars Promotion CommandSets
        format_command_set("AP_Coalition_SCIENCE_CommandSetRank1", {
            1: "Command_PurchaseScienceSpyDrone",
            2: "Command_PurchaseScienceEmergencyRepair1",
            3: "Command_PurchaseScienceArtilleryTraining",
            4: "Command_PurchaseScienceCashBounty1",
        }, "Rank 1 (4/4): Spy Drone, Emerg Repair 1, Artillery Training, Cash Bounty"),
        format_command_set("AP_Coalition_SCIENCE_CommandSetRank3", {
            1: "Command_PurchaseScienceA10ThunderboltMissileStrike1",
            2: "Command_PurchaseScienceA10ThunderboltMissileStrike2",
            3: "Command_PurchaseScienceA10ThunderboltMissileStrike3",
            4: "Command_PurchaseScienceArtilleryBarrage1",
            5: "Command_PurchaseScienceArtilleryBarrage2",
            6: "Command_PurchaseScienceArtilleryBarrage3",
            7: "Command_PurchaseScienceRebelAmbush1",
            8: "Command_PurchaseScienceRebelAmbush2",
            9: "Command_PurchaseScienceRebelAmbush3",
            10: "Command_PurchaseScienceEmergencyRepair2",
            11: "Command_PurchaseScienceEmergencyRepair3",
        }, "Rank 3 (11/15): A-10 1-3, Artillery Barrage 1-3, Rebel Ambush 1-3, Emerg Repair 2-3"),
        format_command_set("AP_Coalition_SCIENCE_CommandSetRank8", {
            1: "Command_PurchaseScienceDaisyCutter",
            2: "Command_PurchaseScienceEMPPulse",
            3: "Command_PurchaseScienceSneakAttack",
        }, "Rank 5/8 (3/4): Fuel Air Bomb/MOAB, EMP Pulse, Sneak Attack"),
        # Exact 11/11 Shortcut Bar
        format_command_set("AP_CoalitionSpecialPowerShortcut", {
            1: "Command_SpyDroneFromShortcut",
            2: "Command_EmergencyRepairFromShortcut",
            3: "Command_A10ThunderboltMissileStrikeFromShortcut",
            4: "Command_ArtilleryBarrageFromShortcut",
            5: "Command_AmbushFromShortcut",
            6: "Command_DaisyCutterFromShortcut",
            7: "Command_EMPPulseFromShortcut",
            8: "Command_SneakAttackFromShortcut",
            9: "Command_FireParticleUplinkCannonFromShortcut",
            10: "Command_NeutronMissileFromShortcut",
            11: "Command_ScudStormFromShortcut",
        }, "Exact 11/11 Coalition Shortcut Bar (8 active powers + 3 superweapon stacks)"),
    ]
    written.append(write_ini("CommandSet/zz_APCoalitionCommandSets.ini", "\n\n".join(command_sets)))

    # 5. Validate every single referenced retail CommandButton exists in INIZH.big
    known_buttons = {
        m.group(1).lower()
        for m in re.finditer(r"^\s*CommandButton\s+([A-Za-z0-9_]+)", cb_text, re.M | re.I)
    }
    known_buttons.update(
        m.group(1).lower()
        for m in re.finditer(r"^\s*CommandButton\s+([A-Za-z0-9_]+)", "\n".join(buttons), re.M | re.I)
    )
    missing_buttons: list[str] = []
    for block in command_sets[3:]:
        for m in re.finditer(r"^\s*\d+\s*=\s*([A-Za-z0-9_]+)", block, re.M):
            bname = m.group(1)
            if bname.lower() not in known_buttons:
                missing_buttons.append(bname)
    if missing_buttons:
        print("WARNING: CommandButtons not found in retail INIZH.big:", sorted(set(missing_buttons)), file=sys.stderr)

    # 6. Coalition Objects (full Object blocks extracted from retail INIZH.big)
    objects: list[str] = [
        "; Generated by scripts/generate_coalition_inis.py",
        "; Full Object blocks derived from retail INIZH.big for FactionAPCoalition",
        "",
    ]

    # 6a. AP_CoalitionCommandCenter (based on Boss_CommandCenter + all 8 active All-Star powers + Radar Scan)
    cc_blk = extract_object_block(big, "Data\\INI\\Object\\BossGeneral.ini", "Boss_CommandCenter")
    cc_blk = rename_block(cc_blk, "Object", "Boss_CommandCenter", "AP_CoalitionCommandCenter")
    cc_blk = replace_top_level_field(cc_blk, "Side", "APCoalition")
    cc_blk = replace_top_level_field(cc_blk, "CommandSet", "AP_CoalitionCommandCenterCommandSet")
    cc_blk = replace_top_level_field(cc_blk, "DisplayName", "OBJECT:CommandCenter")
    # Remove CommandSetUpgrade so mines upgrade doesn't swap away our 14-slot single-page bar
    cc_blk = strip_behavior_modules(cc_blk, ("CommandSetUpgrade",))
    extra_cc_powers = """
  Behavior = OCLSpecialPower ModuleTag_AP_SpyDrone
    SpecialPowerTemplate = SpecialPowerSpyDrone
  End
  Behavior = OCLSpecialPower ModuleTag_AP_SpySatellite
    SpecialPowerTemplate = SpecialPowerSpySatellite
  End
  Behavior = OCLSpecialPower ModuleTag_AP_A10Strike
    SpecialPowerTemplate = SuperweaponA10ThunderboltMissileStrike
    UpgradeOCL           = SCIENCE_A10ThunderboltMissileStrike3 SUPERWEAPON_A10ThunderboltMissileStrike3
    UpgradeOCL           = SCIENCE_A10ThunderboltMissileStrike2 SUPERWEAPON_A10ThunderboltMissileStrike2
  End
  Behavior = OCLSpecialPower ModuleTag_AP_EmergencyRepair
    SpecialPowerTemplate = SuperweaponEmergencyRepair
    UpgradeOCL           = SCIENCE_EmergencyRepair3 SUPERWEAPON_RepairVehicles3
    UpgradeOCL           = SCIENCE_EmergencyRepair2 SUPERWEAPON_RepairVehicles2
  End
  Behavior = OCLSpecialPower ModuleTag_AP_DaisyCutter
    SpecialPowerTemplate = SuperweaponDaisyCutter
    UpgradeOCL           = SCIENCE_MOAB SUPERWEAPON_MOAB
  End
  Behavior = OCLSpecialPower ModuleTag_AP_ArtilleryBarrage
    SpecialPowerTemplate = SuperweaponArtilleryBarrage
    UpgradeOCL           = SCIENCE_ArtilleryBarrage3 SUPERWEAPON_ArtilleryBarrage3
    UpgradeOCL           = SCIENCE_ArtilleryBarrage2 SUPERWEAPON_ArtilleryBarrage2
  End
  Behavior = OCLSpecialPower ModuleTag_AP_EMPPulse
    SpecialPowerTemplate = SuperweaponEMPPulse
  End
  Behavior = OCLSpecialPower ModuleTag_AP_RebelAmbush
    SpecialPowerTemplate = SuperweaponRebelAmbush
    UpgradeOCL           = SCIENCE_RebelAmbush3 SUPERWEAPON_RebelAmbush3
    UpgradeOCL           = SCIENCE_RebelAmbush2 SUPERWEAPON_RebelAmbush2
  End
  Behavior = OCLSpecialPower ModuleTag_AP_SneakAttack
    SpecialPowerTemplate = SuperweaponSneakAttack
  End
  Behavior = CashBountyPower ModuleTag_AP_CashBounty1
    SpecialPowerTemplate = SpecialAbilityCashBounty1
  End
  Behavior = RadarUpgrade ModuleTag_AP_USARadar
    TriggeredBy = Upgrade_AmericaRadar
  End
"""
    # Strip any duplicate SpecialPower templates already on Boss_CommandCenter before adding our clean set
    for sp_dup in (
        "SpecialPowerSpyDrone", "SpecialPowerSpySatellite", "SuperweaponA10ThunderboltMissileStrike",
        "SuperweaponEmergencyRepair", "SuperweaponDaisyCutter", "SuperweaponArtilleryBarrage",
        "SuperweaponEMPPulse", "SuperweaponRebelAmbush", "SuperweaponSneakAttack",
        "SpecialAbilityCashBounty1", "Upgrade_AmericaRadar",
    ):
        pass
    # Actually replace existing matching OCLSpecialPower blocks cleanly by removing known Boss CC powers first:
    cc_lines = cc_blk.splitlines()
    # Keep all non-colliding modules and add only missing SpecialPowerTemplate blocks
    existing_sp = set(re.findall(r"SpecialPowerTemplate\s*=\s*([A-Za-z0-9_]+)", cc_blk, re.I))
    filtered_extra: list[str] = []
    for mod in re.finditer(r"(  Behavior\s*=.*?\n  End)", extra_cc_powers, re.S):
        m_sp = re.search(r"SpecialPowerTemplate\s*=\s*([A-Za-z0-9_]+)", mod.group(1), re.I)
        if m_sp and m_sp.group(1) in existing_sp:
            continue
        filtered_extra.append(mod.group(1))
    cc_blk = insert_before_final_end(cc_blk, "\n".join(filtered_extra))
    objects.append(make_unique_module_tags(cc_blk))

    # 6b. 3 Smart Coalition Builders
    for file_rel, src_name, dst_name, cmd_set in (
        ("Data\\INI\\Object\\AmericaVehicle.ini", "AmericaVehicleDozer", "AP_CoalitionUSADozer", "AP_CoalitionUSADozerCommandSet"),
        ("Data\\INI\\Object\\ChinaVehicle.ini", "ChinaVehicleDozer", "AP_CoalitionChinaDozer", "AP_CoalitionChinaDozerCommandSet"),
        ("Data\\INI\\Object\\GLAInfantry.ini", "GLAInfantryWorker", "AP_CoalitionGLAWorker", "AP_CoalitionGLAWorkerCommandSet"),
    ):
        blk = extract_object_block(big, file_rel, src_name)
        blk = rename_block(blk, "Object", src_name, dst_name)
        blk = replace_top_level_field(blk, "Side", "APCoalition")
        blk = replace_top_level_field(blk, "CommandSet", cmd_set)
        blk = strip_behavior_modules(blk, ("CommandSetUpgrade",))
        objects.append(make_unique_module_tags(blk))

    # 6c. 8 Coalition Production Buildings
    for file_rel, src_name, dst_name, cmd_set in (
        ("Data\\INI\\Object\\FactionBuilding.ini", "AmericaBarracks", "AP_CoalitionUSABarracks", "AP_CoalitionUSABarracksCommandSet"),
        ("Data\\INI\\Object\\FactionBuilding.ini", "AmericaWarFactory", "AP_CoalitionUSAWarFactory", "AP_CoalitionUSAWarFactoryCommandSet"),
        ("Data\\INI\\Object\\FactionBuilding.ini", "AmericaAirfield", "AP_CoalitionUSAAirfield", "AP_CoalitionUSAAirfieldCommandSet"),
        ("Data\\INI\\Object\\FactionBuilding.ini", "ChinaBarracks", "AP_CoalitionChinaBarracks", "AP_CoalitionChinaBarracksCommandSet"),
        ("Data\\INI\\Object\\FactionBuilding.ini", "ChinaWarFactory", "AP_CoalitionChinaWarFactory", "AP_CoalitionChinaWarFactoryCommandSet"),
        ("Data\\INI\\Object\\FactionBuilding.ini", "ChinaAirfield", "AP_CoalitionChinaAirfield", "AP_CoalitionChinaAirfieldCommandSet"),
        ("Data\\INI\\Object\\FactionBuilding.ini", "GLABarracks", "AP_CoalitionGLABarracks", "AP_CoalitionGLABarracksCommandSet"),
        ("Data\\INI\\Object\\FactionBuilding.ini", "GLAArmsDealer", "AP_CoalitionGLAArmsDealer", "AP_CoalitionGLAArmsDealerCommandSet"),
    ):
        blk = extract_object_block(big, file_rel, src_name)
        blk = rename_block(blk, "Object", src_name, dst_name)
        blk = replace_top_level_field(blk, "Side", "APCoalition")
        blk = replace_top_level_field(blk, "CommandSet", cmd_set)
        blk = strip_behavior_modules(blk, ("CommandSetUpgrade",))
        objects.append(make_unique_module_tags(blk))

    # 6d. Locked-price Chimera Units & Defenses (with merged upgrade/stealth behaviors)
    chimera_specs = [
        ("Data\\INI\\Object\\AmericaVehicle.ini", "AmericaTankCrusader", "AP_CoalitionCrusader", "750", "OBJECT:Crusader"),
        ("Data\\INI\\Object\\TankGeneral.ini", "Tank_ChinaTankBattleMaster", "AP_CoalitionBattleMaster", "1000", "OBJECT:BattleMaster"),
        ("Data\\INI\\Object\\TankGeneral.ini", "Tank_ChinaTankEmperor", "AP_CoalitionOverlord", "2400", "OBJECT:Tank_Overlord"),
        ("Data\\INI\\Object\\InfantryGeneral.ini", "Infa_ChinaVehicleHelix", "AP_CoalitionHelix", "1800", "OBJECT:Infa_Helix"),
        ("Data\\INI\\Object\\ChemicalGeneral.ini", "Chem_GLATunnelNetwork", "AP_CoalitionTunnel", "800", "OBJECT:Chem_TunnelNetwork"),
        ("Data\\INI\\Object\\ChemicalGeneral.ini", "Chem_GLAStingerSite", "AP_CoalitionStinger", "900", "OBJECT:StingerSite"),
        ("Data\\INI\\Object\\ChemicalGeneral.ini", "Chem_GLAVehicleScudLauncher", "AP_CoalitionSCUD", "1350", "OBJECT:ScudLauncher"),
    ]
    nuke_bm = extract_object_block(big, "Data\\INI\\Object\\NukeGeneral.ini", "Nuke_ChinaTankBattleMaster")
    nuke_ol = extract_object_block(big, "Data\\INI\\Object\\NukeGeneral.ini", "Nuke_ChinaTankOverlord")
    nuke_hx = extract_object_block(big, "Data\\INI\\Object\\NukeGeneral.ini", "Nuke_ChinaVehicleHelix")
    slth_tun = extract_object_block(big, "Data\\INI\\Object\\StealthGeneral.ini", "Slth_GLATunnelNetwork")
    slth_stg = extract_object_block(big, "Data\\INI\\Object\\StealthGeneral.ini", "Slth_GLAStingerSite")

    def extract_upgrade_modules(src_blk: str, match_terms: tuple[str, ...]) -> list[str]:
        found: list[str] = []
        lines = src_blk.splitlines()
        i = 0
        while i < len(lines):
            s = lines[i].strip()
            if s.lower().startswith("behavior") and any(t.lower() in s.lower() for t in match_terms):
                depth = 1
                mod_lines = [lines[i]]
                i += 1
                while i < len(lines) and depth > 0:
                    mod_lines.append(lines[i])
                    ls = lines[i].strip().lower()
                    if ls == "end" or ls.startswith("end "):
                        depth -= 1
                    elif re.match(r"^(defaultconditionstate|conditionstate|transitionstate|animationstate|behavior|body|draw|locomotor|aiupdate|upgrades|clientupdate)\b", ls):
                        depth += 1
                    i += 1
                found.append("\n".join(mod_lines))
                continue
            i += 1
        return found

    for file_rel, src_name, dst_name, cost, disp in chimera_specs:
        blk = extract_object_block(big, file_rel, src_name)
        blk = rename_block(blk, "Object", src_name, dst_name)
        blk = replace_top_level_field(blk, "Side", "APCoalition")
        blk = replace_top_level_field(blk, "BuildCost", cost)
        blk = replace_top_level_field(blk, "DisplayName", disp)
        if dst_name == "AP_CoalitionBattleMaster":
            # Add Nuke Uranium/NuclearTanks upgrades if missing
            for term in ("WeaponBonusUpgrade", "LocomotorSetUpgrade", "RadiationField"):
                for mod in extract_upgrade_modules(nuke_bm, (term,)):
                    if "Upgrade_ChinaUraniumShells" in mod and "Upgrade_ChinaUraniumShells" not in blk:
                        blk = insert_before_final_end(blk, mod)
                    elif "Upgrade_ChinaNuclearTanks" in mod and "Upgrade_ChinaNuclearTanks" not in blk:
                        blk = insert_before_final_end(blk, mod)
        elif dst_name == "AP_CoalitionOverlord":
            for mod in extract_upgrade_modules(nuke_ol, ("WeaponBonusUpgrade", "LocomotorSetUpgrade", "MaxHealthUpgrade")):
                if any(u in mod and u not in blk for u in ("Upgrade_ChinaUraniumShells", "Upgrade_ChinaNuclearTanks")):
                    blk = insert_before_final_end(blk, mod)
        elif dst_name == "AP_CoalitionHelix":
            for mod in extract_upgrade_modules(nuke_hx, ("SubObjectsUpgrade", "GrantUpgradeCreate", "WeaponSetUpgrade", "ArmorUpgrade")):
                if "Upgrade_ChinaNukeBomb" in mod and "Upgrade_ChinaNukeBomb" not in blk:
                    blk = insert_before_final_end(blk, mod)
        elif dst_name == "AP_CoalitionTunnel":
            for mod in extract_upgrade_modules(slth_tun, ("StealthUpdate",)):
                if "StealthUpdate" not in blk:
                    blk = insert_before_final_end(blk, mod)
        elif dst_name == "AP_CoalitionStinger":
            for mod in extract_upgrade_modules(slth_stg, ("StealthUpdate",)):
                if "StealthUpdate" not in blk:
                    blk = insert_before_final_end(blk, mod)
        objects.append(make_unique_module_tags(blk))

    written.append(write_ini("Object/zz_APCoalitionObjects.ini", "\n\n".join(objects)))

    print(f"Generated {len(written)} Coalition INI files:")
    for p in written:
        raw = p.read_text(encoding="utf-8")
        assert "\t" not in raw, f"Tab found in {p}"
        print(f"  {p.relative_to(REPO_ROOT)} ({len(raw)} bytes, 0 tabs)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
