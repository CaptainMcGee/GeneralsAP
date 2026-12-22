"""Coordinator scheduling gate. Not an OS security boundary or a human approval.

No environment fallback, historical approval.json, or project-local grant is read.
Only an explicit current case can use the externally held, single-launch record.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import time

AUTHORITY = Path(r"C:\Users\Matt\Documents\Codex\2026-10-20\task\native-authority")
PROJECT = "GeneralsAP/46e5"
LAUNCHER = "combat-lab-pilot-v1"
UI_LAUNCHER = "ap-synthetic-ui-v1"
UI_PURPOSE = "ap-synthetic-ui-visible-muted-one-shot"
TANK_CALIBRATION_PURPOSE = "tank-calibration-visible-muted-one-shot"
# Fail closed until the new path is tested/reviewed AND the supported inspection
# runtime is available. Preparation never enables this flag automatically.
UI_ADMISSION_QUALIFIED = False
UI_MANIFEST_HASH = "9f3d4e030f955f06f4aa709d8e346f54b5c7d0c094b3950237267c2d8bb6177e"
UI_NATIVE_HASH = "2e3282093cc82dc930d8dcd3940eccc0af7ec40fc4bf234bb1fc056f66569879"
UI_BRIDGE_HASHES = {
    "GeneralsAPBridge.exe": "920f2185d56ad26e4ae72863ca0da6e5eb0cfbdae021bc436dd1da0d71e40562",
    "GeneralsAPBridge.dll": "6e0d2e40e3096ae6f65db445d5b9e4f7f0d8c8151def1051bfc6c4532fab8a45",
    "GeneralsAPBridge.deps.json": "05f96a9e8c5b589ef5d0ef331eacc45002a431efc2f5cd8f9c2b5eaa42940143",
    "GeneralsAPBridge.runtimeconfig.json": "162d81f468bec570ec15e527433f4de5d5729ffe338ab79b22671f38760d34bd",
}


def ui_scope_matches(record, plan, path):
    """One exact reviewed inert UI package, never a generic foreground bypass."""
    try:
        if not isinstance(record, dict) or not isinstance(plan, dict):
            return False
        manifest_path = Path(plan['runtimeManifest']).resolve()
        if digest(manifest_path) != UI_MANIFEST_HASH:
            return False
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        game = manifest_path.parent / 'Game'
        exe = game / 'generalszh.exe'
        private = game / 'UserData'
        repo = manifest_path.parents[4]
        runner = repo / 'scripts/archipelago_ui_once.py'
        worker = Path(__file__).with_name('combat_lab_console_worker.py').resolve()
        helpers = {str(p.resolve()) for p in (Path(__file__), runner, repo / 'scripts/archipelago_tank_once.py', worker)}
        expected_args = ['-win', '-quickstart', '-noaudio', '-xres', '1280', '-yres', '720',
                         '-userDataDir', str(private) + '\\']
        if not (plan.get('kind') == 'generalsap_synthetic_ui_one_shot_plan'
                and plan.get('syntheticOnly') is True and plan.get('missionAllowed') is False
                and plan.get('networkAllowed') is False and plan.get('hiddenLaunchAllowed') is False
                and plan.get('audioMode') == 'disabled-v1' and plan.get('maxLaunches') == 1
                and type(plan.get('maxLaunches')) is int
                and type(plan.get('timeoutSeconds')) is int and plan['timeoutSeconds'] == 300
                and Path(plan['executable']).resolve() == exe.resolve()
                and Path(plan['workingDirectory']).resolve() == game.resolve()
                and plan.get('arguments') == expected_args
                and manifest.get('kind') == 'generalsap_synthetic_input_acceptance_runtime'
                and manifest.get('bridgeEntryPoint') == 'GeneralsAP.Bridge.ReceiptTestEntry'
                and manifest.get('bridgeSessionDelegate') == 'Program.TestPrivateInertSession'
                and manifest.get('bridgeHashes') == UI_BRIDGE_HASHES
                and manifest['native'].get('syntheticConnectionAcceptance') is True
                and digest(exe) == UI_NATIVE_HASH
                and record.get('purpose') == UI_PURPOSE and record.get('launcher') == UI_LAUNCHER
                and record.get('foreground') is True and record.get('muted') is True
                and record.get('state') == 'authorized' and record.get('maxLaunches') == 1
                and record.get('project') == PROJECT and record.get('case') == plan.get('caseId')
                and record.get('authorizationRef', '').startswith('Matthew: ')
                and 0 < record['expiresAt'] - record['notBefore'] <= 600
                and record['notBefore'] <= time.time() < record['expiresAt']
                and Path(record['inputs']).resolve() == path
                and record['inputsSha256'] == digest(path)
                and Path(record['executable']).resolve() == exe.resolve()
                and record['executableSha256'] == UI_NATIVE_HASH):
            return False
        if (Path(plan['runnerPath']).resolve() != runner.resolve()
                or Path(plan['consoleHelperModule']).resolve() != worker
                or set(plan['helperHashes']) != helpers
                or plan['runtimeManifestSha256'] != UI_MANIFEST_HASH
                or digest(manifest_path.parent.parent / 'source-lock.json') != manifest['sourceLockSha256']):
            return False
        if any(digest(p) != expected for p, expected in plan['helperHashes'].items()):
            return False
        for name, expected in UI_BRIDGE_HASHES.items():
            if digest(game / 'Bridge' / name) != expected:
                return False
        for name in ('Game/Window/Menus/MainMenu.wnd', 'Game/Window/Menus/APConnect.wnd',
                     'Game/Data/Generals.str', 'Game/Data/INI/GameData/zz_TankPrivateAudio.ini'):
            if digest(manifest_path.parent / name) != manifest['files'][name]:
                return False
        return True
    except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError):
        return False


def progression_scope_matches(record, plan, path):
    """Exact reviewed real-AP successor path; original admission stays closed."""
    try:
        root = Path(__file__).resolve().parent
        runner = root / 'archipelago_progression_once.py'
        manifest = Path(plan['caseRoot']).resolve() / 'runtime-manifest.json'
        helpers = {str(p.resolve()) for p in (runner, Path(__file__),
            root / 'archipelago_tank_once.py', root / 'archipelago_private_audio.py',
            Path(plan['consoleHelperModule']))}
        return (record.get('purpose') == 'full-world-authored-playtest-visible-muted-one-shot'
            and record.get('foreground') is True and record.get('muted') is True
            and record.get('state') == 'authorized' and record.get('maxLaunches') == 1
            and record.get('project') == PROJECT and record.get('launcher') == LAUNCHER
            and record.get('case') == plan.get('caseId')
            and record.get('authorizationRef', '').startswith('Matthew: ')
            and 0 < record['expiresAt'] - record['notBefore'] <= 600
            and record['notBefore'] <= time.time() < record['expiresAt']
            and Path(record['inputs']).resolve() == path
            and record['inputsSha256'] == digest(path)
            and Path(record['executable']).resolve() == Path(plan['executable']).resolve()
            and record['executableSha256'] == digest(record['executable'])
            and record['executableSha256'] == '1d52bb36ea3e343d0bd4272725b4cf186238cf54ef3f8baaf0e6edd6aa3a0b9c'
            and plan.get('kind') == 'generalsap_real_progression_one_shot_plan'
            and plan.get('purpose') == record['purpose']
            and plan.get('audioMode') == 'disabled-v1'
            and plan.get('hiddenLaunchAllowed') is False
            and plan.get('automaticRetryAllowed') is False
            and plan.get('gameplayQualified') is False and plan.get('playerGeneral') == 0
            and plan.get('maxLaunches') == 1 and plan.get('timeoutSeconds') == 1800
            and Path(plan['runnerPath']).resolve() == runner
            and digest(manifest) == plan['runtimeManifestSha256']
            and set(plan['helperHashes']) == helpers
            and all(digest(p) == h for p,h in plan['helperHashes'].items()))
    except (OSError, ValueError, KeyError, TypeError):
        return False


def tank_calibration_scope_matches(record, plan, path):
    """Authorize the pinned private Toxin opening, without changing legacy launch scopes."""
    try:
        repo = Path(__file__).resolve().parents[1]
        case = Path(plan['caseRoot']).resolve()
        game = case / 'Runtime/Game'
        private = case / 'Profile/UserData'
        reviewed = case / 'runtime-readiness.json'
        exe = game / 'generalszh.exe'
        worker = repo.parent.parent / '46e5/GeneralsAP/scripts/combat_lab_console_worker.py'
        return (case.is_relative_to(repo / 'build/archipelago')
            and path == case / 'launch-easy.json'
            and record.get('purpose') == TANK_CALIBRATION_PURPOSE
            and record.get('foreground') is True and record.get('muted') is True
            and record.get('state') == 'authorized' and record.get('maxLaunches') == 1
            and record.get('project') == PROJECT and record.get('launcher') == LAUNCHER
            and record.get('case') == plan['caseId']
            and record.get('authorizationRef', '').startswith('Matthew: ')
            and 0 < record['expiresAt'] - record['notBefore'] <= 600
            and record['notBefore'] <= time.time() < record['expiresAt']
            and Path(record['inputs']).resolve() == path and record['inputsSha256'] == digest(path)
            and Path(record['executable']).resolve() == exe and Path(plan['executable']).resolve() == exe
            and record['executableSha256'] == digest(exe)
            and record['executableSha256'] == '3c5cb532696a0a6f04914be3f5f4c3fd59a50b3feeda881299c474f2a5c354c5'
            and digest(reviewed) == plan['runtimeReadinessSha256']
            and plan['kind'] == 'generalsap_tank_calibration_easy_one_shot'
            and plan['purpose'] == TANK_CALIBRATION_PURPOSE and plan['playerGeneral'] == 6
            and plan['audioMode'] == 'disabled-v1' and plan['maxLaunches'] == 1
            and plan['hiddenLaunchAllowed'] is False and plan['timeoutSeconds'] == 900
            and Path(plan['workingDirectory']).resolve() == game
            and plan['arguments'] == ['-win', '-userDataDir', str(private) + '\\']
            and Path(plan['consoleHelperModule']).resolve() == worker
            and digest(worker) == 'cf6e627e35621ad1a778d6c46faab4b11b09fd3ef8550388504dbcd72ac5a74d')
    except (OSError, ValueError, KeyError, TypeError):
        return False


def enforce_background_only_policy(foreground_plan=None):
    # Hidden Direct3D windows are not headless and can still capture input/audio.
    # Historical coordinator permits cannot override Matthew's newer restriction.
    # A fresh, exact visible/muted Tank grant is the only foreground exception.
    if foreground_plan is not None:
        try:
            path = Path(foreground_plan).resolve()
            record = json.loads((AUTHORITY / 'current.json').read_text(encoding='utf-8'))
            plan = json.loads(path.read_text(encoding='utf-8'))
            if progression_scope_matches(record, plan, path):
                return
            if tank_calibration_scope_matches(record, plan, path):
                return
            if UI_ADMISSION_QUALIFIED and record.get('purpose') == UI_PURPOSE and ui_scope_matches(record, plan, path):
                return
            if (record.get('purpose') == 'tank-mission-visible-muted-one-shot'
                    and record.get('foreground') is True and record.get('muted') is True
                    and record.get('state') == 'authorized' and record.get('maxLaunches') == 1
                    and record.get('project') == PROJECT and record.get('launcher') == LAUNCHER
                    and record.get('case') == plan.get('caseId')
                    and record.get('authorizationRef', '').startswith('Matthew: ')
                    and 0 < record['expiresAt'] - record['notBefore'] <= 600
                    and record['notBefore'] <= time.time() < record['expiresAt']
                    and Path(record['inputs']).resolve() == path
                    and record['inputsSha256'] == digest(path)
                    and Path(record['executable']).resolve() == Path(plan['executable']).resolve()
                    and record['executableSha256'] == digest(record['executable'])
                    and plan.get('kind') == 'generalsap_tank_one_shot_plan'
                    and plan.get('audioMode') == 'disabled-v1'
                    and plan.get('hiddenLaunchAllowed') is False and plan.get('playerGeneral') == 0
                    and plan.get('maxLaunches') == 1 and plan.get('timeoutSeconds') == 600):
                return
        except (OSError, ValueError, KeyError, TypeError):
            pass
    raise RuntimeError(
        "Background-only policy: Generals is a GUI game, not a qualified headless worker. "
        "No game, startup probe, browser, focus/input automation or audio initialization is allowed. "
        "Foreground work requires Matthew's fresh explicit request and a reviewed launch path. "
        "Use offline inspection or bounded owned console tests instead."
    )


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class NativeCasePermit:
    def __init__(self, case, executable, inputs):
        enforce_background_only_policy(foreground_plan=inputs)
        if not isinstance(case, str) or not case.strip():
            raise RuntimeError("Explicit current native case required")
        self.case = case
        self.executable = Path(executable).resolve()
        self.inputs = Path(inputs).resolve()
        self.snapshot = None
        self.reserved = False
        self.consumed = False
        self.validate()

    def validate(self):
        try:
            raw = (AUTHORITY / "current.json").read_bytes()
            record = json.loads(raw)
            now = time.time()
            valid = (
                record["schemaVersion"] == 1
                and record["project"] == PROJECT
                and record["case"] == self.case
                and record["launcher"] == (UI_LAUNCHER if record.get('purpose') == UI_PURPOSE else LAUNCHER)
                and record["phase"] == "native_launch"
                and record["state"] == "authorized"
                and isinstance(record["authorizationRef"], str) and bool(record["authorizationRef"].strip())
                and isinstance(record["owner"], str) and bool(record["owner"].strip())
                and record["resourceOwner"] == record["owner"]
                and type(record["maxLaunches"]) is int and record["maxLaunches"] == 1
                and isinstance(record["harnessArgs"], list)
                and all(isinstance(arg, str) for arg in record["harnessArgs"])
                and 0 < record["expiresAt"] - record["notBefore"] <= 600
                and record["notBefore"] <= now < record["expiresAt"]
                and Path(record["executable"]).resolve() == self.executable
                and record["executableSha256"] == digest(self.executable)
                and Path(record["inputs"]).resolve() == self.inputs
                and record["inputsSha256"] == digest(self.inputs)
                and isinstance(record["permitId"], str)
                and len(record["permitId"]) == 32
                and all(c in "0123456789abcdef" for c in record["permitId"])
            )
            if not valid or (self.snapshot is not None and raw != self.snapshot):
                raise ValueError("scope, identity, time or owner mismatch")
            self.reservation = AUTHORITY / "exclusive-native-owner.json"
            self.used = AUTHORITY / (record["permitId"] + ".consumed")
            if self.used.exists() and not self.consumed:
                raise ValueError("permit already consumed")
            if self.reservation.exists():
                if not self.reserved or self.reservation.read_bytes() != raw:
                    raise ValueError("native slot already reserved")
            elif self.reserved:
                raise ValueError("native ownership reservation lost")
            self.snapshot = raw
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise RuntimeError("Native case permit refused: " + str(error)) from error

    def require_args(self, args):
        self.validate()
        if list(args) != json.loads(self.snapshot)["harnessArgs"]:
            raise RuntimeError("Native permit harness arguments mismatch")

    def reserve(self):
        """Before any preparation write; an abandoned reservation fails closed."""
        self.validate()
        if self.reserved:
            return
        try:
            with self.reservation.open("xb") as stream:
                stream.write(self.snapshot)
        except FileExistsError as error:
            raise RuntimeError("Native slot already reserved") from error
        self.reserved = True
        self.validate()

    def consume(self):
        self.validate()
        if not self.reserved or self.consumed:
            raise RuntimeError("Native permit unreserved or already consumed")
        try:
            with self.used.open("xb") as stream:
                stream.write(self.snapshot)
        except FileExistsError as error:
            raise RuntimeError("Native permit already consumed") from error
        self.consumed = True
        self.validate()


def require_permit(permit):
    enforce_background_only_policy(foreground_plan=getattr(permit, 'inputs', None))
    if not isinstance(permit, NativeCasePermit):
        raise RuntimeError("Explicit current-case permit required; historical startup disabled")
    permit.validate()
    return permit
