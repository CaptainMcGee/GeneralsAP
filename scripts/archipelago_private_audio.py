"""Exact audio-only files for the private Tank check. No audio APIs are used."""
import hashlib

MODE = 'disabled-v1'
OVERLAY = 'Game/Data/INI/GameData/zz_TankPrivateAudio.ini'
VOLUMES = ('MusicVolume', 'SFXVolume', 'SFX3DVolume', 'VoiceVolume', 'MoneyTransactionVolume')
SWITCHES = ('AudioOn', 'MusicOn', 'SoundsOn', 'Sounds3DOn', 'SpeechOn')
OPTIONS = ''.join(name + ' = 0\n' for name in VOLUMES).encode('ascii')
MASTER = ('GameData\n' + ''.join('  ' + name + ' = No\n' for name in SWITCHES) + 'End\n').encode('ascii')


def overlay_files():
    return {OVERLAY: hashlib.sha256(MASTER).hexdigest()}


def validate(private, runtime):
    if (private / 'Options.ini').read_bytes() != OPTIONS:
        raise ValueError('Private mute options changed or contain unrelated settings')
    if (runtime / OVERLAY).read_bytes() != MASTER:
        raise ValueError('Private master-audio override changed')


def validate_existing(private, runtime):
    """Check mute state without discarding legitimate native/user preferences."""
    values = {}
    for line in (private / 'Options.ini').read_text(encoding='ascii').splitlines():
        if not line.strip():
            continue
        if '=' not in line:
            raise ValueError('Private options contain an ambiguous preference')
        key, value = (part.strip() for part in line.split('=', 1))
        if key in values:
            raise ValueError('Private options contain duplicate preferences: ' + key)
        values[key] = value
    if any(values.get(name) != '0' for name in VOLUMES):
        raise ValueError('All private audio volumes must remain zero')
    if any(name in values and values[name].lower() != 'no' for name in SWITCHES):
        raise ValueError('Private options cannot re-enable audio')
    if (runtime / OVERLAY).read_bytes() != MASTER:
        raise ValueError('Private master-audio override changed')
