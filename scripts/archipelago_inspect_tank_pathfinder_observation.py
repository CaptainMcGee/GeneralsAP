"""Inspect the existing Tank recorder with the packaged shared reader; never qualify a route."""
import argparse
import importlib.util
import json
from pathlib import Path

_READER = Path(__file__).resolve().parents[1] / "vendor/archipelago/overlay/worlds/generalszh/tank_observation.py"
_spec = importlib.util.spec_from_file_location("_generalsap_tank_observation", _READER)
_reader = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_reader)
inspect = _reader.inspect
REQUIRED_GROUPS = _reader.REQUIRED_GROUPS


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args()
    with args.path.open("rb") as stream:
        data = stream.read(512 * 2048 + 1)
    print(json.dumps(inspect(data, args.run_id), sort_keys=True))


if __name__ == "__main__":
    main()
