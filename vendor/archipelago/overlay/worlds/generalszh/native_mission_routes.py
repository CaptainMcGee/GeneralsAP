"""Source-backed Challenge campaign availability, separate from combat power.

The eight-map native campaign review has65available and7unavailable routes:
each main general cannot select its own mission; all9generals can select Boss.
This is native map access, not a medal, difficulty rank or combat requirement.
"""
from .constants import MAP_SLOTS
from .production import GENERAL_KEYS
from .foundry_source import GENERAL_ROUTES,general_key

def native_general_can_enter(map_key,general):
    return map_key in MAP_SLOTS and general in GENERAL_KEYS and (map_key=='boss' or map_key!=general)

def native_route_can_enter(map_key,route):
    matches=[key for key in GENERAL_KEYS if GENERAL_ROUTES[key][0]==route.faction
             and general_key(GENERAL_ROUTES[key][1])==general_key(route.general)]
    return len(matches)==1 and native_general_can_enter(map_key,matches[0])
