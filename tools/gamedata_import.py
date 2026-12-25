"""Build the blueprint data from an unpacked-game-files dump.

    python -m tools.gamedata_import path/to/sc-unpacked-data

An alternative to ``tools/scmdb_import.py`` for when SCMDB cannot be reached.
It reads the "scunpacked" JSON layout published on GitHub, for example
https://github.com/Azharran/sc-unpacked-data (early patches) or
https://github.com/StarCitizenWiki/scunpacked-data, and writes
the files the app reads:

* ``blueprint_sets.json``      mission -> blueprints, rank, reputation, places
* ``blueprint_crafting.json``  blueprint -> tiers, materials, quality curves
* ``nyx_contracts.json``       Nyx I cargo runs for the CONTRACTS tab

Contracts flagged "not for release" or "work in progress" are skipped: they are
in the files but cannot be accepted in game.
"""
from __future__ import annotations

import argparse
import json
import lzma
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

PLACEHOLDER = "<="
SYSTEMS = ("Stanton", "Pyro", "Nyx")

# Internal area names that mean nothing to a player.
INTERNAL_PLACE = re.compile(r"^(Region[A-Z]|(Stanton|Pyro|Nyx)\d+[a-z]?)$")

# Bounty contracts carry no title in the dump; the game shows the risk instead.
BOUNTY_RISK = {
    "Rehire": "Very Low-Risk", "VeryEasy": "Very Low-Risk", "Easy": "Low-Risk",
    "Medium": "Moderate-Risk", "Hard": "High-Risk",
    "VeryHard": "Very High-Risk", "Super": "Extreme-Risk",
}


def load_contracts(root: Path) -> list[dict]:
    """Every contract, from the single packed file or the folder of files."""
    packed = root / "contracts.jsonl.xz"
    if packed.is_file():
        with lzma.open(packed, "rt", encoding="utf-8") as handle:
            return [json.loads(line)["data"] for line in handle if line.strip()]
    rows = []
    for path in sorted((root / "contracts").rglob("*.json")):
        with open(path, "r", encoding="utf-8") as handle:
            rows.append(json.load(handle))
    return rows


def dump_version(root: Path) -> str:
    try:
        with open(root / "_version.json", "r", encoding="utf-8") as handle:
            game = json.load(handle).get("jeu") or {}
        return f"{game.get('patch', '?')} (build {game.get('changelist', '?')})"
    except (OSError, ValueError):
        return "unknown build"


def _clean(value: object) -> str:
    text = str(value or "").strip()
    return "" if text.startswith((PLACEHOLDER, "@")) else text


def released(contract: dict) -> bool:
    return not (contract.get("NotForRelease") or contract.get("WorkInProgress"))


# Tokens whose value differs per run of the mission: always shown as a slot.
VARIABLE = {
    "location": "LOCATION", "targetname": "TARGET", "target": "TARGET",
    "nearbylocation": "LOCATION", "destination": "DESTINATION",
    "defendlocationwrapperlocation": "LOCATION", "ship": "SHIP",
}


def title_of(contract: dict, raw: str | None = None) -> str:
    """Display title; parts the game fills in per run become ``[LOCATION]``."""
    tokens = contract.get("MissionTokens") or {}

    def label(token: str) -> str:
        head = token.split("|")[0]
        return f"[{VARIABLE.get(head.casefold(), head.upper())}]"

    def substitute(match: re.Match) -> str:
        token = match.group(1)
        if token.split("|")[0].casefold() in VARIABLE:
            return label(token)
        # "Contractor|SomethingTitle" holds the real title variants.
        for value in tokens.get(token) or []:
            if _clean(value) and "~mission" not in str(value):
                return str(value)
        return label(token)

    text = re.sub(r"~mission\(([^)]*)\)", substitute,
                  str(contract.get("Title") or "") if raw is None else raw)
    text = re.sub(r"\[([A-Za-z]+)(?:\|[^\]]*)?\]",
                  lambda m: label(m.group(1)), text)
    text = " ".join(re.sub(r"</?EM\d>", "", text).split())
    if text:
        return text
    debug = str(contract.get("DebugName") or "")
    bounty = re.search(r"BountyHuntersGuild_Bounty_(?:Stanton_|Pyro_|Nyx_)?"
                       r"([A-Za-z]+)", debug)
    if bounty and bounty.group(1) in BOUNTY_RISK:
        return (f"Verified Bounty: [TARGET] | "
                f"{BOUNTY_RISK[bounty.group(1)]} Target")
    # Anything else without a title: make the internal name readable.
    debug = re.sub(r"^CB_[A-Z]+_[A-Z]_", "", debug).replace("_", " ")
    return debug.strip() or "Contract"


def contractor_of(contract: dict) -> str:
    giver = _clean(contract.get("MissionGiver"))
    if not giver or "~mission" in giver:
        giver = _clean((contract.get("Faction") or {}).get("Name"))
    return giver


def places_of(contract: dict) -> tuple[list[str], list[str]]:
    """(places, systems) where the contract is offered."""
    places: list[str] = []
    systems: list[str] = []
    for area in contract.get("AvailabilityLocations") or []:
        names = [area.get("Name")] + [entry.get("Name") for entry
                                      in area.get("ResolvedLocations") or []]
        for name in map(_clean, names):
            if name and name not in places \
                    and not INTERNAL_PLACE.match(name):
                places.append(name)
            for system in SYSTEMS:
                if name and re.search(rf"\b{system}\b", name) \
                        and system not in systems:
                    systems.append(system)
    if not systems:
        debug = f"{contract.get('DebugName')}_{contract.get('GeneratorClass')}"
        systems = [name for name in SYSTEMS if name.lower() in debug.lower()]
    return places, systems


def on_board(contract: dict) -> bool:
    """Contracts only listed on the physical 5.0 boards, not in the mobiGlas."""
    return bool(contract.get("HiddenInMobiglas")
                and "CareerBoard" in str(contract.get("GeneratorClass")))


def _standing(entry: dict | None) -> tuple[str, float]:
    entry = entry or {}
    try:
        value = float(entry.get("MinReputation") or 0)
    except (TypeError, ValueError):
        value = 0.0
    return _clean(entry.get("Name")), value


def load_variants(path: Path | None) -> dict[str, list[tuple[str, str]]]:
    """contract id -> [(internal name, title)] for its alternative titles.

    One contract can appear under several titles ("Come to Aid of Convoy",
    "Convoy Under Attack"). The scunpacked layout only keeps the first; the
    ``game-contracts.json`` file of https://github.com/voidput/sc-gamedata-dumps
    lists the rest as sub-contracts.
    """
    if path is None:
        return {}
    with open(path, "r", encoding="utf-8") as handle:
        rows = json.load(handle).get("contracts") or []
    return {row["id"]: [(str(sub.get("debugName") or row.get("debugName")),
                         str(sub["title"]))
                        for sub in row.get("subContracts") or []
                        if sub.get("title")]
            for row in rows if row.get("subContracts")}


def build_sets(contracts: list[dict],
               variants: dict[str, list[tuple[str, str]]] | None = None,
               ) -> dict[str, dict]:
    sets: dict[str, dict] = {}
    for contract in contracts:
        names: list[str] = []
        for pool in contract.get("Blueprints") or []:
            for item in pool.get("PoolContents") or []:
                name = _clean(item.get("ItemName"))
                if name and name not in names:
                    names.append(name)
        if not names or not released(contract):
            continue

        contractor = contractor_of(contract)
        faction = _clean((contract.get("Faction") or {}).get("Name")) or contractor
        rank, reputation = _standing(contract.get("MinStanding"))
        requires = f"{faction} {rank}".strip() if rank else faction
        if rank and reputation:
            requires = f"{requires} ({int(reputation)} rep)"

        # 5.0 guild halls gate on the guild as well as on the employer.
        gate = contract.get("ReputationPrerequisite") or {}
        guild_rank, guild_rep = _standing(gate.get("MinStanding"))
        guild = ""
        if gate.get("Scope") == "Guild" and guild_rank and guild_rep:
            guild = (f"{_clean(gate.get('Faction'))} {guild_rank} "
                     f"({int(guild_rep)} rep)")
            requires = f"{requires} + {guild}" if requires else guild

        places, systems = places_of(contract)
        if on_board(contract):
            places = ["Guild Hall boards (Nyx I)"]
            systems = ["Nyx"]
        mission_type = _clean((contract.get("MissionType") or {}).get("Name"))
        hint = requires.replace(f"{faction} ", "", 1) if faction else requires

        debug = str(contract.get("DebugName") or "")
        titles = {title_of(contract): debug}
        for name, raw in (variants or {}).get(contract.get("UUID"), []):
            titles.setdefault(title_of(contract, raw), name)

        for title, internal in titles.items():
            key = f"{contractor}: {title}" if contractor else title
            if hint:
                key = f"{key} · {hint}"
            source = "  ·  ".join(
                bit for bit in (mission_type, contractor, internal) if bit)
            entry = sets.setdefault(key, {"blueprints": []})
            for field, value in (("source", source), ("requires", requires),
                                 ("faction", faction), ("rank", rank),
                                 ("reputation", reputation),
                                 ("guild", guild),
                                 ("guildReputation", guild_rep if guild else 0),
                                 ("system", ", ".join(systems)),
                                 ("places", places[:6]), ("title", title),
                                 ("missionType", mission_type)):
                if value and not entry.get(field):
                    entry[field] = value
            entry["blueprints"].extend(
                name for name in names if name not in entry["blueprints"])
    return sets


def _number(value: object, digits: int = 4) -> float:
    try:
        return round(float(value), digits)
    except (TypeError, ValueError):
        return 0.0


def _option(child: dict) -> dict | None:
    name = _clean(child.get("Name"))
    if not name:
        return None
    resource = child.get("Kind") == "resource"
    return {
        "type": "resource" if resource else "item",
        "name": name,
        "quantity": _number(child.get("QuantityScu") if resource
                            else child.get("Quantity")),
        "minQuality": _number(child.get("MinQuality")),
    }


def _modifiers(group: dict) -> list[dict]:
    """One entry per curve segment; properties without any curve are dropped."""
    out = []
    for modifier in group.get("Modifiers") or []:
        key = str(modifier.get("Key") or "").strip()
        if not key:
            continue
        additive = "additive" in str(modifier.get("ValueRangeType") or "")
        segments = modifier.get("ValueSegments")
        if not segments:
            quality = modifier.get("QualityRange") or {}
            span = modifier.get("ModifierRange") or {}
            if not quality or not span:
                continue
            segments = [{"QualityMin": quality.get("Min"),
                         "QualityMax": quality.get("Max"),
                         "ModifierAtStart": span.get("AtMinQuality"),
                         "ModifierAtEnd": span.get("AtMaxQuality")}]
        kind = "Additive" if additive else "Modifier"
        for segment in segments:
            out.append({
                "property": key,
                "name": str(modifier.get("Name") or key).strip(),
                "start": _number(segment.get("QualityMin")),
                "end": _number(segment.get("QualityMax")),
                "atStart": _number(segment.get(f"{kind}AtStart")),
                "atEnd": _number(segment.get(f"{kind}AtEnd")),
                "additive": additive,
            })
    return out


def _slots(node: dict) -> list[dict]:
    """Material slots below a requirement node, in file order."""
    found: list[dict] = []
    children = node.get("Children") or []
    leaves = [child for child in children
              if child.get("Kind") in ("resource", "item")]
    if leaves:
        options = [option for option in map(_option, leaves) if option]
        if options:
            first = options[0]
            slot = {"slot": str(node.get("Name") or "").strip(), **first,
                    "modifiers": _modifiers(node)}
            if len(options) > 1:
                slot["options"] = options
            found.append(slot)
    for child in children:
        if child not in leaves:
            found.extend(_slots(child))
    return found


def build_crafting(blueprints: list[dict], awarded: set[str]) -> dict[str, dict]:
    crafting: dict[str, dict] = {}
    for blueprint in blueprints:
        name = _clean((blueprint.get("Output") or {}).get("Name"))
        if not name:
            continue
        tiers = [{"craftTime": tier.get("CraftTimeSeconds"),
                  "materials": _slots(tier.get("Requirements") or {})}
                 for tier in blueprint.get("Tiers") or []]
        if tiers:
            crafting[name] = {"tag": str(blueprint.get("Key") or ""),
                              "awarded": name.casefold() in awarded,
                              "tiers": tiers}
    return crafting


# The files say "calculated reward" instead of a number. These base payouts were
# published for the 5.0 LIVE build and matched on title and cargo size:
# https://timesaver.gg/blog/star-citizen-nyx-1-guide (checked 2026-12-23).
KNOWN_PAYOUTS = {
    ("Large Multi-Delivery Supply Run", 465): 112000,
    ("Large Supply Delivery to Planet", 380): 103250,
    ("Medium Supply Delivery to Planet", 224): 80000,
    ("Large Multi-Delivery Construction Run", 435): 137250,
}


def build_hauls(contracts: list[dict]) -> list[dict]:
    """Covalex cargo runs of the 5.0 Nyx I transport guild."""
    rows = []
    for contract in contracts:
        debug = str(contract.get("DebugName") or "")
        if not released(contract) or "ITG_Covalex" not in debug:
            continue
        # A leftover order without an upper amount is a template placeholder.
        cargo = [{"cargo": _clean(order.get("Name")),
                  "scu": int(order.get("MinScu") or 0),
                  "pickups": [], "destination": "Shown when you accept"}
                 for order in contract.get("HaulingOrders") or []
                 if order.get("MinScu") and order.get("MaxScu")]
        if not cargo:
            continue
        crates = [int(order.get("MaxContainerSize") or 0)
                  for order in contract.get("HaulingOrders") or []]
        gate = contract.get("ReputationPrerequisite") or {}
        guild_rank, guild_rep = _standing(gate.get("MinStanding"))
        title, scu = title_of(contract), sum(row["scu"] for row in cargo)
        reward = KNOWN_PAYOUTS.get((title, scu), 0)
        rows.append({
            "title": title,
            "contractor": contractor_of(contract),
            "rank": _standing(contract.get("MinStanding"))[0],
            "guild": (f"{_clean(gate.get('Faction'))} {guild_rank} "
                      f"({int(guild_rep)} rep)"
                      if gate.get("Scope") == "Guild" and guild_rep else ""),
            "type": "Nyx I", "system": "Nyx", "scu": scu,
            "maxCrate": max(crates, default=0),
            "reward": reward,
            "rate": round(reward / scu, 2) if reward else 0,
            "locations": ["Nyx I"], "pickups": [], "destinations": [],
            "deliveries": cargo, "source_file": debug,
        })
    rows.sort(key=lambda row: (row["scu"], row["title"], row["source_file"]))
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("dump", type=Path, help="folder of the unpacked data")
    parser.add_argument("--out", type=Path, default=ROOT / "app" / "data")
    parser.add_argument("--source", default="unpacked game files")
    parser.add_argument("--titles", type=Path, default=None,
                        help="game-contracts.json, adds alternative titles")
    args = parser.parse_args(argv)

    contracts = load_contracts(args.dump)
    sets = build_sets(contracts, load_variants(args.titles))
    if not sets:
        print("No contracts with blueprint rewards found", file=sys.stderr)
        return 1
    with open(args.dump / "blueprints.json", "r", encoding="utf-8") as handle:
        blueprints = json.load(handle)
    mapped = {name.casefold() for entry in sets.values()
              for name in entry["blueprints"]}
    # A blueprint also counts as earnable when it sits in any reward pool, even
    # if no released contract in the dump points at that pool.
    pooled = {_clean((entry.get("Output") or {}).get("Name")).casefold()
              for entry in blueprints
              if (entry.get("Availability") or {}).get("RewardPools")}
    awarded = (mapped | pooled) - {""}
    crafting = build_crafting(blueprints, awarded)

    note = (f"Generated by tools/gamedata_import.py from {args.source}, "
            f"Star Citizen {dump_version(args.dump)}. "
            "Re-run after a patch to refresh.")
    args.out.mkdir(parents=True, exist_ok=True)
    for filename, payload in (
            ("blueprint_sets.json",
             {"note": note, "sets": sets, "blueprints": {}}),
            ("blueprint_crafting.json", {"note": note, "crafting": crafting}),
            ("nyx_contracts.json",
             {"note": note, "missions": build_hauls(contracts)})):
        (args.out / filename).write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8")
    print(f"{len(sets)} mission pools, {len(awarded)} blueprints awarded, "
          f"{len(crafting)} recipes -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
