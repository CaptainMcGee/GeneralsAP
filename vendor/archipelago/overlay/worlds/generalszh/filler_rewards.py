"""Additive persistent repeatable filler policy (zero claim UI, restart-safe)."""
from __future__ import annotations

MODEL = "generalszh-foundry-filler-v1"
LOGIC_MODEL = "persistent_repeatable_filler"
SCHEMA_VERSION = 1

CASH_CRATE_AMOUNT = 125
XP_CRATE_AMOUNT = 200

FILLER_ITEMS: dict[str, tuple[str, int]] = {
    "cash_crate": ("Supply Drop Cash Crate", 270100412),
    "xp_crate": ("General Experience Crate", 270100413),
}


def policy(cash_amount: int = CASH_CRATE_AMOUNT, xp_amount: int = XP_CRATE_AMOUNT) -> dict[str, object]:
    if type(cash_amount) is not int or not 1 <= cash_amount <= 10000:
        raise ValueError(f"cash_amount must be 1..10000, got {cash_amount!r}")
    if type(xp_amount) is not int or not 1 <= xp_amount <= 10000:
        raise ValueError(f"xp_amount must be 1..10000, got {xp_amount!r}")
    cash_name, cash_id = FILLER_ITEMS["cash_crate"]
    xp_name, xp_id = FILLER_ITEMS["xp_crate"]
    return {
        "schemaVersion": SCHEMA_VERSION,
        "id": f"filler-policy-v1:cash:{cash_amount}:xp:{xp_amount}",
        "logicModel": LOGIC_MODEL,
        "cashCrate": {"apItemId": cash_id, "itemName": cash_name, "amount": cash_amount},
        "xpCrate": {"apItemId": xp_id, "itemName": xp_name, "amount": xp_amount},
        "cashCrateAmount": cash_amount,
        "xpCrateAmount": xp_amount,
    }


def validate_policy(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        raise ValueError("fillerPolicy must be an object")
    expected_keys = {
        "schemaVersion",
        "id",
        "logicModel",
        "cashCrate",
        "xpCrate",
        "cashCrateAmount",
        "xpCrateAmount",
    }
    if set(value) != expected_keys:
        raise ValueError("fillerPolicy has missing or unknown fields")
    if type(value.get("schemaVersion")) is not int or value["schemaVersion"] != SCHEMA_VERSION:
        raise ValueError("Unsupported fillerPolicy schemaVersion")
    if value.get("logicModel") != LOGIC_MODEL:
        raise ValueError("Unsupported fillerPolicy logicModel")
    cash_amt = value.get("cashCrateAmount")
    xp_amt = value.get("xpCrateAmount")
    if type(cash_amt) is not int or cash_amt <= 0 or type(xp_amt) is not int or xp_amt <= 0:
        raise ValueError("fillerPolicy amounts must be positive integers")
    rebuilt = policy(cash_amt, xp_amt)
    if value.get("cashCrate") != rebuilt["cashCrate"] or value.get("xpCrate") != rebuilt["xpCrate"]:
        raise ValueError("fillerPolicy crate definitions mismatch")
    if value.get("id") != rebuilt["id"]:
        raise ValueError("fillerPolicy id mismatch")
    return value
