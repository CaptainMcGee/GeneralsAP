"""Additive expanded permanent useful RTS rewards (strictly useful, never Hold/Win required)."""
from __future__ import annotations

from dataclasses import dataclass

MODEL = "generalszh-foundry-expanded-rewards-v1"
LOGIC_MODEL = "useful_only_non_required"
SCHEMA_VERSION = 1

EXPANDED_REWARD_ITEMS: dict[str, tuple[str, int]] = {
    "extra_starting_builder": ("Extra Starting Dozer / Worker", 270100409),
    "secondary_income_boost": ("Secondary Income Boost", 270100410),
    "cooldown_reduction": ("Superweapon & General Power Cooldown Reduction", 270100411),
}

EXPANDED_STEPS: dict[str, int] = {
    "extra_starting_builder": 1,
    "secondary_income_boost": 10,
    "cooldown_reduction": 5,
}

EXPANDED_MAX_CAPS: dict[str, int] = {
    "extra_starting_builder": 2,
    "secondary_income_boost": 30,
    "cooldown_reduction": 20,
}


def _int_range(value: object, name: str, low: int, high: int) -> int:
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{name} must be an integer in {low}..{high}, got {value!r}")
    return value


@dataclass(frozen=True)
class ExpandedRewardPolicy:
    schema_version: int = SCHEMA_VERSION
    extra_starting_builder_cap: int = 2
    secondary_income_boost_cap: int = 30
    cooldown_reduction_cap: int = 20

    def __post_init__(self) -> None:
        _int_range(self.schema_version, "schema_version", 1, 1)
        _int_range(self.extra_starting_builder_cap, "extra_starting_builder_cap", 0, 2)
        _int_range(self.secondary_income_boost_cap, "secondary_income_boost_cap", 0, 30)
        if self.secondary_income_boost_cap % 10 != 0:
            raise ValueError("secondary_income_boost_cap must be a multiple of 10")
        _int_range(self.cooldown_reduction_cap, "cooldown_reduction_cap", 0, 20)
        if self.cooldown_reduction_cap % 5 != 0:
            raise ValueError("cooldown_reduction_cap must be a multiple of 5")

    def family(self, key: str) -> tuple[bool, int, int]:
        if key not in EXPANDED_REWARD_ITEMS:
            raise ValueError(f"Unknown expanded reward family: {key!r}")
        cap = int(getattr(self, f"{key}_cap"))
        step = EXPANDED_STEPS[key]
        return (cap > 0, step, cap)

    def copy_count(self, key: str) -> int:
        enabled, step, cap = self.family(key)
        return (cap + step - 1) // step if enabled else 0

    def benefit(self, key: str, copies: int) -> int:
        _int_range(copies, "copies", 0, 1000000)
        enabled, step, cap = self.family(key)
        return min(copies * step, cap) if enabled else 0


def expanded_policy_from_options(options) -> ExpandedRewardPolicy:
    defaults = ExpandedRewardPolicy()
    builder_cap = getattr(getattr(options, "extra_starting_builder_cap", None), "value", defaults.extra_starting_builder_cap)
    income_cap = getattr(getattr(options, "secondary_income_boost_cap", None), "value", defaults.secondary_income_boost_cap)
    cooldown_cap = getattr(getattr(options, "cooldown_reduction_cap", None), "value", defaults.cooldown_reduction_cap)
    return ExpandedRewardPolicy(
        extra_starting_builder_cap=int(builder_cap),
        secondary_income_boost_cap=int(income_cap),
        cooldown_reduction_cap=int(cooldown_cap),
    )


def policy(rewards: ExpandedRewardPolicy | None = None) -> dict[str, object]:
    rewards = rewards or ExpandedRewardPolicy()
    if not isinstance(rewards, ExpandedRewardPolicy):
        raise ValueError("A validated ExpandedRewardPolicy is required")
    result: dict[str, object] = {
        "schemaVersion": SCHEMA_VERSION,
        "logicModel": LOGIC_MODEL,
    }
    parts: list[str] = []
    for key in ("extra_starting_builder", "secondary_income_boost", "cooldown_reduction"):
        enabled, step, cap = rewards.family(key)
        _, ap_id = EXPANDED_REWARD_ITEMS[key]
        result[key] = {
            "apItemId": ap_id,
            "enabled": enabled,
            "step": step,
            "cap": cap,
        }
        parts.append(f"{key}:{int(enabled)}:{step}:{cap}")
    result["id"] = "expanded-rewards-v1:" + ":".join(parts)
    return result


def validate_policy(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        raise ValueError("expandedRewardsPolicy must be an object")
    expected_keys = {
        "schemaVersion",
        "id",
        "logicModel",
        "extra_starting_builder",
        "secondary_income_boost",
        "cooldown_reduction",
    }
    if set(value) != expected_keys:
        raise ValueError("expandedRewardsPolicy has missing or unknown fields")
    if type(value.get("schemaVersion")) is not int or value["schemaVersion"] != SCHEMA_VERSION:
        raise ValueError("Unsupported expandedRewardsPolicy schemaVersion")
    if value.get("logicModel") != LOGIC_MODEL:
        raise ValueError("Unsupported expandedRewardsPolicy logicModel")
    caps: dict[str, int] = {}
    for key in ("extra_starting_builder", "secondary_income_boost", "cooldown_reduction"):
        entry = value.get(key)
        if not isinstance(entry, dict) or set(entry) != {"apItemId", "enabled", "step", "cap"}:
            raise ValueError(f"Invalid expandedRewardsPolicy entry: {key}")
        _, expected_id = EXPANDED_REWARD_ITEMS[key]
        if type(entry["apItemId"]) is not int or entry["apItemId"] != expected_id:
            raise ValueError(f"expandedRewardsPolicy {key} apItemId mismatch")
        if type(entry["enabled"]) is not bool:
            raise ValueError(f"expandedRewardsPolicy {key} enabled must be bool")
        if type(entry["step"]) is not int or entry["step"] != EXPANDED_STEPS[key]:
            raise ValueError(f"expandedRewardsPolicy {key} step mismatch")
        if type(entry["cap"]) is not int or not 0 <= entry["cap"] <= EXPANDED_MAX_CAPS[key]:
            raise ValueError(f"expandedRewardsPolicy {key} cap out of range")
        if entry["enabled"] != (entry["cap"] > 0):
            raise ValueError(f"expandedRewardsPolicy {key} enabled/cap mismatch")
        caps[f"{key}_cap"] = entry["cap"]
    rebuilt = policy(ExpandedRewardPolicy(**caps))
    if value.get("id") != rebuilt["id"]:
        raise ValueError("expandedRewardsPolicy id mismatch")
    return value
