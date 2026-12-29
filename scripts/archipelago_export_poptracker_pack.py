#!/usr/bin/env python3
"""Export an auto-generated PopTracker pack for GeneralsAP (Zero Hour).

Generates manifest, maps, 512x512 PNG map images (converted from TGA via stdlib
struct+zlib — zero Pillow dependency), exact Victory / Camp / Tech Building
locations, core AP items, layouts, and Archipelago autotracking Lua mappings
directly from map_geometry.json and foundry-content.json.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import struct
import sys
import zipfile
import zlib

REPO_ROOT = Path(__file__).resolve().parents[1]
OVERLAY_ROOT = REPO_ROOT / "vendor" / "archipelago" / "overlay"
DEFAULT_GEOM = REPO_ROOT / "Data" / "Archipelago" / "UI" / "Maps" / "map_geometry.json"
DEFAULT_BUNDLE = OVERLAY_ROOT / "worlds" / "generalszh" / "data" / "foundry-content.json"
DEFAULT_MAPS_DIR = REPO_ROOT / "Data" / "Archipelago" / "UI" / "Maps"
DEFAULT_WORLD_META = OVERLAY_ROOT / "worlds" / "generalszh" / "archipelago.json"

MAP_ORDER = ("air_force", "laser", "superweapon", "tank", "nuke", "stealth", "toxin", "boss")
MAP_SLOTS = {mk: idx for idx, mk in enumerate(MAP_ORDER)}
MAIN_MAPS = tuple(mk for mk in MAP_ORDER if mk != "boss")

MAP_DISPLAY_NAMES = {
    "air_force": "Air Force General",
    "laser": "Laser General",
    "superweapon": "Superweapons General",
    "tank": "Tank General",
    "nuke": "Nuke General",
    "stealth": "Stealth General",
    "toxin": "Toxin General",
    "boss": "Boss General",
}

GENERAL_KEYS = (
    "air_force", "laser", "superweapon",
    "tank", "infantry", "nuke",
    "toxin", "demolition", "stealth",
)

CORE_GROUPS = [
    ("Shared_Barracks", "Shared Barracks", 270101002),
    ("Shared_WarFactoriesArmsDealers", "Shared War Factories and Arms Dealers", 270101014),
    ("Shared_AirFields", "Shared Airfields", 270101000),
    ("Shared_SupplyCenters", "Shared Supply Centers", 270101012),
    ("Shared_BaseDefenses", "Shared Base Defenses", 270101016),
    ("Shared_StrategyBuildings", "Shared Strategy Buildings", 270101017),
    ("Shared_AltMoneyBuildings", "Income Buildings", 270101019),
    ("Shared_Superweapons", "Superweapon Buildings", 270101020),
    ("Shared_Tanks", "Shared Tanks", 270101013),
    ("Shared_RocketInfantry", "Shared Rocket Infantry", 270101011),
    ("Shared_MachineGunVehicles", "Shared Machine Gun Vehicles", 270101006),
    ("Shared_InfantryVehicles", "Shared Infantry Vehicles", 270101005),
    ("Shared_Artillery", "Shared Artillery", 270101001),
    ("Shared_ComanchesHelixes", "Shared Helicopters", 270101003),
    ("Shared_PlaneTypeAircraft", "Shared Planes", 270101009),
    ("Shared_MiscInfantry", "Shared Miscellaneous Infantry", 270101007),
    ("Shared_MiscVehicles", "Shared Miscellaneous Vehicles", 270101008),
    ("Upgrade_Radar", "Upgrade Radar", 270101015),
    ("Upgrade_Vehicles", "Upgrade Vehicles", 270101018),
]


def _load_item_ids_from_overlay() -> dict[str, int]:
    """Load exact AP item IDs from overlay item_groups/constants when importable."""
    items: dict[str, int] = {}
    if str(OVERLAY_ROOT) not in sys.path:
        sys.path.insert(0, str(OVERLAY_ROOT))
    try:
        import types
        if "worlds" not in sys.modules:
            w = types.ModuleType("worlds")
            w.__path__ = [str(OVERLAY_ROOT / "worlds")]
            sys.modules["worlds"] = w
        if "worlds.generalszh" not in sys.modules:
            g = types.ModuleType("worlds.generalszh")
            g.__path__ = [str(OVERLAY_ROOT / "worlds" / "generalszh")]
            sys.modules["worlds.generalszh"] = g
        from worlds.generalszh.constants import (
            ITEM_NAMESPACE_BASE,
            VICTORY_MEDAL_ITEM_NAMES,
            MAIN_MAP_KEYS,
        )
        from worlds.generalszh.item_groups import ITEM_BINDINGS
        from worlds.generalszh.permanent_rewards import REWARD_ITEMS
        from worlds.generalszh.expanded_rewards import EXPANDED_REWARD_ITEMS

        # Also read exact IDs from items.py if BaseClasses is importable
        try:
            from worlds.generalszh.items import ITEM_NAME_TO_ID
            for name, ap_id in ITEM_NAME_TO_ID.items():
                items[str(name)] = int(ap_id)
        except Exception:
            pass
        for grp_key, binding in ITEM_BINDINGS.items():
            if isinstance(binding, (tuple, list)) and len(binding) >= 2:
                name, ap_id = binding[0], binding[1]
                items[str(name)] = int(ap_id)
        for idx, mk in enumerate(MAIN_MAP_KEYS):
            items[VICTORY_MEDAL_ITEM_NAMES[mk]] = ITEM_NAMESPACE_BASE + 100 + idx
        for name, ap_id in REWARD_ITEMS.values():
            items[str(name)] = int(ap_id)
        for name, ap_id in EXPANDED_REWARD_ITEMS.values():
            items[str(name)] = int(ap_id)
        # Also pull exact IDs for non-ITEM_BINDINGS items (Barracks, WarFactory, Airfield, Supply, etc.)
        try:
            from worlds.generalszh.production import FACILITY_ITEMS
            for idx, name in enumerate(FACILITY_ITEMS):
                items.setdefault(str(name), ITEM_NAMESPACE_BASE + 200 + idx)
        except Exception:
            pass
    except Exception:
        pass
    return items


def read_tga_rgb(path: Path) -> tuple[int, int, bytes]:
    """Decode uncompressed or RLE 24/32-bit TGA into top-left origin RGB bytes."""
    data = path.read_bytes()
    if len(data) < 18:
        raise ValueError(f"TGA too short: {path}")
    id_len, cmap_type, img_type = data[0], data[1], data[2]
    if cmap_type != 0 or img_type not in (2, 10):
        raise ValueError(f"Unsupported TGA format (cmap={cmap_type}, type={img_type}): {path}")
    width, height, bpp, desc = struct.unpack("<HHBB", data[12:18])
    if bpp not in (24, 32) or width <= 0 or height <= 0:
        raise ValueError(f"Unsupported TGA dimensions/bpp ({width}x{height} {bpp}bpp): {path}")
    bytes_per_px = bpp // 8
    pos = 18 + id_len
    total_px = width * height
    rgb = bytearray(total_px * 3)

    if img_type == 2:
        needed = total_px * bytes_per_px
        if pos + needed > len(data):
            raise ValueError(f"Truncated uncompressed TGA: {path}")
        raw = data[pos:pos + needed]
        for i in range(total_px):
            s = i * bytes_per_px
            d = i * 3
            rgb[d] = raw[s + 2]
            rgb[d + 1] = raw[s + 1]
            rgb[d + 2] = raw[s]
    else:
        px = 0
        while px < total_px:
            if pos >= len(data):
                raise ValueError(f"Truncated RLE TGA: {path}")
            header = data[pos]
            pos += 1
            count = (header & 0x7F) + 1
            if header & 0x80:
                if pos + bytes_per_px > len(data):
                    raise ValueError(f"Truncated RLE packet in TGA: {path}")
                b, g, r = data[pos], data[pos + 1], data[pos + 2]
                pos += bytes_per_px
                for _ in range(count):
                    if px >= total_px:
                        break
                    d = px * 3
                    rgb[d], rgb[d + 1], rgb[d + 2] = r, g, b
                    px += 1
            else:
                for _ in range(count):
                    if px >= total_px:
                        break
                    if pos + bytes_per_px > len(data):
                        raise ValueError(f"Truncated raw packet in TGA: {path}")
                    d = px * 3
                    rgb[d] = data[pos + 2]
                    rgb[d + 1] = data[pos + 1]
                    rgb[d + 2] = data[pos]
                    pos += bytes_per_px
                    px += 1

    top_origin = bool(desc & 0x20)
    if not top_origin:
        stride = width * 3
        flipped = bytearray(total_px * 3)
        for y in range(height):
            src_off = y * stride
            dst_off = (height - 1 - y) * stride
            flipped[dst_off:dst_off + stride] = rgb[src_off:src_off + stride]
        rgb = flipped
    return width, height, bytes(rgb)


def encode_png_rgb(width: int, height: int, rgb: bytes) -> bytes:
    """Encode top-left origin RGB bytes into a valid deterministic PNG."""
    if len(rgb) != width * height * 3:
        raise ValueError("RGB buffer length mismatch")
    stride = width * 3
    raw = bytearray()
    for y in range(height):
        raw.append(0)  # filter type 0 (None)
        off = y * stride
        raw.extend(rgb[off:off + stride])

    def chunk(tag: bytes, payload: bytes) -> bytes:
        crc = zlib.crc32(tag + payload) & 0xFFFFFFFF
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    idat = zlib.compress(bytes(raw), level=6)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def world_to_pixel(wx: float, wy: float, world_w: float, world_h: float, tex_size: int = 512) -> tuple[int, int]:
    """Convert SAGE world coordinates to PopTracker top-left pixel coords matching APLogicMapView.cpp."""
    nx = wx / world_w if world_w > 0 else 0.5
    ny = 1.0 - (wy / world_h) if world_h > 0 else 0.5
    px = max(0, min(tex_size, int(round(nx * tex_size))))
    py = max(0, min(tex_size, int(round(ny * tex_size))))
    return px, py


def _safe_code(text: str) -> str:
    return "".join(ch.lower() if ch.isalnum() else "_" for ch in text).strip("_")


def build_pack_files(
    geometry_path: Path = DEFAULT_GEOM,
    bundle_path: Path = DEFAULT_BUNDLE,
    maps_dir: Path = DEFAULT_MAPS_DIR,
    world_meta_path: Path = DEFAULT_WORLD_META,
) -> dict[str, bytes]:
    geom = json.loads(geometry_path.read_text(encoding="utf-8"))
    bundle = json.loads(bundle_path.read_text(encoding="utf-8"))
    world_meta = json.loads(world_meta_path.read_text(encoding="utf-8")) if world_meta_path.exists() else {}
    version = str(world_meta.get("world_version", "0.1.0-alpha"))
    tex_size = int(geom.get("textureSize", 512))
    maps_geom = geom["maps"]
    overlay_item_ids = _load_item_ids_from_overlay()

    files: dict[str, bytes] = {}

    # 1. manifest.json
    manifest = {
        "name": "GeneralsAP - Zero Hour",
        "game_name": "Command & Conquer Generals: Zero Hour",
        "package_version": version,
        "package_uid": "generalsap_zh",
        "author": "GeneralsAP (Auto-Generated)",
        "platform": "PC",
        "versions_url": "",
        "variants": {
            "standard": {
                "display_name": "Map Tracker",
                "flags": ["ap"],
            }
        },
        "source_bundle_hash": bundle.get("bundleHash", ""),
    }
    files["manifest.json"] = (json.dumps(manifest, indent=2) + "\n").encode("utf-8")

    # 2. maps/maps.json + images/maps/*.png
    maps_list = []
    for mk in MAP_ORDER:
        md = maps_geom[mk]
        tga_name = md["textureFile"]
        png_name = Path(tga_name).with_suffix(".png").name
        tga_path = maps_dir / tga_name
        w, h, rgb = read_tga_rgb(tga_path)
        files[f"images/maps/{png_name}"] = encode_png_rgb(w, h, rgb)
        maps_list.append({
            "name": f"map_{mk}",
            "location_size": 14,
            "location_border_thickness": 2,
            "img": f"images/maps/{png_name}",
        })
    files["maps/maps.json"] = (json.dumps(maps_list, indent=2) + "\n").encode("utf-8")

    # 3. items/items.json + item_mapping.lua
    items_list = []
    item_mapping_lines = ["ITEM_MAPPING = {"]
    for mk in MAIN_MAPS:
        code = f"medal_{mk}"
        medal_name = f"{MAP_DISPLAY_NAMES[mk]} Medal"
        items_list.append({
            "name": medal_name,
            "type": "toggle",
            "codes": code,
        })
        ap_id = overlay_item_ids.get(medal_name, 270100100 + MAP_SLOTS[mk])
        item_mapping_lines.append(f'    [{ap_id}] = {{"{code}", "toggle"}},')

    for grp_key, grp_name, fallback_id in CORE_GROUPS:
        code = _safe_code(grp_key)
        items_list.append({
            "name": grp_name,
            "type": "toggle",
            "codes": code,
        })
        ap_id = overlay_item_ids.get(grp_name, fallback_id)
        item_mapping_lines.append(f'    [{ap_id}] = {{"{code}", "toggle"}},')

    items_list.append({
        "name": "Progressive Starting Money",
        "type": "consumable",
        "max_quantity": 20,
        "increment": 1,
        "codes": "progressive_starting_money",
    })
    sm_id = overlay_item_ids.get("Progressive Starting Money", 270100300)
    item_mapping_lines.append(f'    [{sm_id}] = {{"progressive_starting_money", "consumable"}},')
    item_mapping_lines.append("}")
    files["items/items.json"] = (json.dumps(items_list, indent=2) + "\n").encode("utf-8")

    # 4. locations/locations.json + location_mapping.lua
    camps_by_map: dict[str, list[dict]] = {mk: [] for mk in MAP_ORDER}
    for camp in bundle.get("camps", []):
        mk = camp["mapKey"]
        if mk in camps_by_map:
            camps_by_map[mk].append(camp)

    techs_by_map: dict[str, list[dict]] = {mk: [] for mk in MAP_ORDER}
    for tb in bundle.get("techBuildings", []):
        mk = tb["mapKey"]
        if mk == "boss":
            continue
        if mk in techs_by_map:
            techs_by_map[mk].append(tb)

    root_locations = []
    loc_mapping_lines = ["LOCATION_MAPPING = {"]
    seen_ids: set[int] = set()

    def register_loc(loc_id: int, pop_path: str) -> None:
        if loc_id in seen_ids:
            raise ValueError(f"Duplicate AP location ID detected: {loc_id} ({pop_path})")
        seen_ids.add(loc_id)
        escaped = pop_path.replace("\\", "\\\\").replace('"', '\\"')
        loc_mapping_lines.append(f'    [{loc_id}] = {{"@{escaped}"}},')

    for mk in MAP_ORDER:
        md = maps_geom[mk]
        ww = float(md["worldWidth"])
        wh = float(md["worldHeight"])
        m_label = MAP_DISPLAY_NAMES[mk]
        children = []

        # Mission Victory pin at enemy base
        ex, ey = md["enemyBase"]
        epx, epy = world_to_pixel(float(ex), float(ey), ww, wh, tex_size)
        vic_id = 270000000 + MAP_SLOTS[mk]
        vic_name = f"Mission Victory - {m_label}"
        children.append({
            "name": vic_name,
            "sections": [{"name": "Victory", "item_count": 1}],
            "map_locations": [{"map": f"map_{mk}", "x": epx, "y": epy}],
        })
        register_loc(vic_id, f"{m_label}/{vic_name}/Victory")

        # Candidate camps (82 total across 7 main maps, 0 on Boss)
        for camp in sorted(camps_by_map[mk], key=lambda c: c.get("clusterKey", c["clusterId"])):
            cx = float(camp["center"]["x"])
            cy = float(camp["center"]["y"])
            cpx, cpy = world_to_pixel(cx, cy, ww, wh, tex_size)
            c_name = f"[{camp['tier'].upper()}] {camp['label']} ({camp['clusterId']})"
            units = sorted(camp.get("units", []), key=lambda u: int(u["apLocationId"]))
            sections = []
            for u in units:
                sec_name = f"{u['unitKey']}: {u['defenderTemplate']}"
                sections.append({"name": sec_name, "item_count": 1})
                register_loc(int(u["apLocationId"]), f"{m_label}/{c_name}/{sec_name}")
            if not sections:
                sections.append({"name": "Clear Camp", "item_count": 1})
            children.append({
                "name": c_name,
                "sections": sections,
                "map_locations": [{"map": f"map_{mk}", "x": cpx, "y": cpy}],
            })

        # Neutral Tech Buildings (37 total across 7 main maps; Boss is Pure Finale Mode)
        for tb in sorted(techs_by_map[mk], key=lambda t: int(t["apLocationId"])):
            tx, ty = float(tb["x"]), float(tb["y"])
            tpx, tpy = world_to_pixel(tx, ty, ww, wh, tex_size)
            t_name = f"[TECH] {tb['label']} ({tb['buildingKey']})"
            children.append({
                "name": t_name,
                "sections": [{"name": "Capture", "item_count": 1}],
                "map_locations": [{"map": f"map_{mk}", "x": tpx, "y": tpy}],
            })
            register_loc(int(tb["apLocationId"]), f"{m_label}/{t_name}/Capture")

        root_locations.append({
            "name": m_label,
            "children": children,
        })

    loc_mapping_lines.append("}")
    files["locations/locations.json"] = (json.dumps(root_locations, indent=2) + "\n").encode("utf-8")

    # 5. layouts/
    tracker_layout = {
        "tracker_default": {
            "type": "container",
            "background": "#0E141B",
            "content": {
                "type": "dock",
                "dropshadow": True,
                "content": [
                    {
                        "type": "dock",
                        "dock": "left",
                        "content": [
                            {"type": "layout", "key": "shared_item_grid"},
                        ],
                    },
                    {
                        "type": "tabbed",
                        "tabs": [
                            {
                                "title": MAP_DISPLAY_NAMES[mk],
                                "content": {"type": "map", "maps": [f"map_{mk}"]},
                            }
                            for mk in MAP_ORDER
                        ],
                    },
                ],
            },
        }
    }
    medal_row = [f"medal_{mk}" for mk in MAIN_MAPS]
    group_codes = [_safe_code(k) for k, _, _ in CORE_GROUPS]
    item_grid_rows = [medal_row]
    for i in range(0, len(group_codes), 4):
        item_grid_rows.append(group_codes[i:i + 4])
    item_grid_rows.append(["progressive_starting_money"])
    items_layout = {
        "shared_item_grid": {
            "type": "array",
            "orientation": "vertical",
            "margin": "4,4",
            "content": [
                {
                    "type": "itemgrid",
                    "item_margin": "4,4",
                    "h_alignment": "left",
                    "rows": item_grid_rows,
                }
            ],
        }
    }
    files["layouts/tracker.json"] = (json.dumps(tracker_layout, indent=2) + "\n").encode("utf-8")
    files["layouts/items.json"] = (json.dumps(items_layout, indent=2) + "\n").encode("utf-8")

    # 6. scripts/ Lua autotracking stubs
    files["scripts/init.lua"] = (
        'Tracker:AddItems("items/items.json")\n'
        'Tracker:AddMaps("maps/maps.json")\n'
        'Tracker:AddLocations("locations/locations.json")\n'
        'Tracker:AddLayouts("layouts/items.json")\n'
        'Tracker:AddLayouts("layouts/tracker.json")\n'
        'ScriptHost:LoadScript("scripts/autotracking/item_mapping.lua")\n'
        'ScriptHost:LoadScript("scripts/autotracking/location_mapping.lua")\n'
        'ScriptHost:LoadScript("scripts/autotracking/archipelago.lua")\n'
    ).encode("utf-8")
    files["scripts/autotracking/item_mapping.lua"] = ("\n".join(item_mapping_lines) + "\n").encode("utf-8")
    files["scripts/autotracking/location_mapping.lua"] = ("\n".join(loc_mapping_lines) + "\n").encode("utf-8")
    files["scripts/autotracking/archipelago.lua"] = (
        "local function onClear(slot_data)\n"
        "    for _, v in pairs(LOCATION_MAPPING) do\n"
        "        local obj = Tracker:FindObjectForCode(v[1])\n"
        "        if obj then obj.AvailableChestCount = obj.ChestCount end\n"
        "    end\n"
        "    for _, v in pairs(ITEM_MAPPING) do\n"
        "        local obj = Tracker:FindObjectForCode(v[1])\n"
        "        if obj then\n"
        '            if v[2] == "toggle" then obj.Active = false\n'
        '            elseif v[2] == "consumable" then obj.AcquiredCount = 0 end\n'
        "        end\n"
        "    end\n"
        "end\n\n"
        "local function onItem(index, item_id, item_name, player_number)\n"
        "    local v = ITEM_MAPPING[item_id]\n"
        "    if not v then return end\n"
        "    local obj = Tracker:FindObjectForCode(v[1])\n"
        "    if not obj then return end\n"
        '    if v[2] == "toggle" then obj.Active = true\n'
        '    elseif v[2] == "consumable" then obj.AcquiredCount = obj.AcquiredCount + obj.Increment end\n'
        "end\n\n"
        "local function onLocation(location_id, location_name)\n"
        "    local v = LOCATION_MAPPING[location_id]\n"
        "    if not v then return end\n"
        "    local obj = Tracker:FindObjectForCode(v[1])\n"
        "    if obj then obj.AvailableChestCount = math.max(0, obj.AvailableChestCount - 1) end\n"
        "end\n\n"
        'Archipelago:AddClearHandler("clear handler", onClear)\n'
        'Archipelago:AddItemHandler("item handler", onItem)\n'
        'Archipelago:AddLocationHandler("location handler", onLocation)\n'
    ).encode("utf-8")

    return files


def export_pack(
    out_dir: Path | None,
    zip_path: Path | None,
    *,
    geometry_path: Path = DEFAULT_GEOM,
    bundle_path: Path = DEFAULT_BUNDLE,
    maps_dir: Path = DEFAULT_MAPS_DIR,
    world_meta_path: Path = DEFAULT_WORLD_META,
) -> dict[str, int]:
    files = build_pack_files(geometry_path, bundle_path, maps_dir, world_meta_path)
    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
        for rel, content in sorted(files.items()):
            dest = out_dir / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(content)
    if zip_path is not None:
        zip_path.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for rel, content in sorted(files.items()):
                info = zipfile.ZipInfo(rel, date_time=(2026, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                zf.writestr(info, content)
    return {
        "fileCount": len(files),
        "totalBytes": sum(len(v) for v in files.values()),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Export GeneralsAP PopTracker pack from map_geometry.json + foundry-content.json.")
    parser.add_argument("--geometry", type=Path, default=DEFAULT_GEOM)
    parser.add_argument("--bundle", type=Path, default=DEFAULT_BUNDLE)
    parser.add_argument("--maps-dir", type=Path, default=DEFAULT_MAPS_DIR)
    parser.add_argument("--world-meta", type=Path, default=DEFAULT_WORLD_META)
    parser.add_argument("--out-dir", type=Path, default=None, help="Directory to write extracted PopTracker pack")
    parser.add_argument("--zip", type=Path, default=None, help="Path to write PopTracker pack .zip")
    args = parser.parse_args(argv)
    if args.out_dir is None and args.zip is None:
        args.out_dir = REPO_ROOT / "build" / "poptracker" / "generalsap_zh"
    stats = export_pack(
        args.out_dir,
        args.zip,
        geometry_path=args.geometry,
        bundle_path=args.bundle,
        maps_dir=args.maps_dir,
        world_meta_path=args.world_meta,
    )
    print(f"POPTRACKER_EXPORT_OK files={stats['fileCount']} bytes={stats['totalBytes']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
