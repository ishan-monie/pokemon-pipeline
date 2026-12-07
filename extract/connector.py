"""Fivetran Connector SDK connector: loads Pokemon data from PokeAPI (pokeapi.co).

Tables: pokemon, pokemon_stats, pokemon_types, pokemon_species, evolution_stages,
type_relations, generations, competitive_tiers (Smogon tiers from Pokemon Showdown's data).
"""
import re
import time
from concurrent.futures import ThreadPoolExecutor

import requests
from fivetran_connector_sdk import Connector
from fivetran_connector_sdk import Logging as log
from fivetran_connector_sdk import Operations as op

BASE = "https://pokeapi.co/api/v2"
TIERS_URL = "https://raw.githubusercontent.com/smogon/pokemon-showdown/master/data/formats-data.ts"
TIER_ENTRY = r"^[\t](\w+): [{](.*?)^[\t][}],"
TIER_FIELD = r'(?<![A-Za-z])tier: "([^"]*)"'
DOUBLES_FIELD = r'doublesTier: "([^"]*)"'
HEADERS = {"User-Agent": "mlds430-final-project/1.0 (student data pipeline)"}


def schema(configuration: dict):
    return [
        {"table": "pokemon", "primary_key": ["id"]},
        {"table": "pokemon_stats", "primary_key": ["pokemon_id", "stat_name"]},
        {"table": "pokemon_types", "primary_key": ["pokemon_id", "slot"]},
        {"table": "pokemon_species", "primary_key": ["id"]},
        {"table": "evolution_stages", "primary_key": ["species_name"]},
        {"table": "type_relations", "primary_key": ["attacking_type", "defending_type"]},
        {"table": "generations", "primary_key": ["id"]},
        {"table": "competitive_tiers", "primary_key": ["showdown_id"]},
    ]


def get(url, tries=4):
    for i in range(tries):
        try:
            r = requests.get(url, headers=HEADERS, timeout=30)
            if r.status_code == 404:
                return None
            r.raise_for_status()
            return r.json()
        except requests.RequestException:
            time.sleep(1.5 * (i + 1))
    return None


def fetch_all(endpoint):
    # list the urls for an endpoint, then fetch each one in parallel
    urls = [x["url"] for x in get(f"{BASE}/{endpoint}?limit=5000")["results"]]
    with ThreadPoolExecutor(max_workers=6) as ex:
        rows = [r for r in ex.map(get, urls) if r]
    log.info(f"{endpoint}: {len(rows)} of {len(urls)} fetched")
    return rows


def parse_tiers(text):
    # formats-data.ts looks like:  venusaur: { tier: "ZU", doublesTier: "(DUU)", ... },
    for m in re.finditer(TIER_ENTRY, text, re.S | re.M):
        tier = re.search(TIER_FIELD, m.group(2))
        doubles = re.search(DOUBLES_FIELD, m.group(2))
        if tier:
            yield {"showdown_id": m.group(1), "tier": tier.group(1),
                   "doubles_tier": doubles.group(1) if doubles else None}


def walk_chain(node, stage, chain_id):
    # one row per species: stage 1 = base form, 2 = first evolution, ...
    yield {"species_name": node["species"]["name"], "chain_id": chain_id, "stage": stage,
           "is_final_stage": len(node["evolves_to"]) == 0}
    for child in node["evolves_to"]:
        yield from walk_chain(child, stage + 1, chain_id)


def update(configuration: dict, state: dict):
    # Smogon competitive tiers (snapshot of Pokemon Showdown's data, not part of PokeAPI)
    text = requests.get(TIERS_URL, headers=HEADERS, timeout=60).text
    tier_rows = list(parse_tiers(text))
    log.info(f"competitive_tiers: {len(tier_rows)} parsed")
    for row in tier_rows:
        yield op.upsert("competitive_tiers", row)

    for g in fetch_all("generation"):
        yield op.upsert("generations", {"id": g["id"], "name": g["name"], "region": g["main_region"]["name"]})

    for t in fetch_all("type"):
        attacker = t["name"]
        rel = t["damage_relations"]
        for key, mult in [("double_damage_to", 2.0), ("half_damage_to", 0.5), ("no_damage_to", 0.0)]:
            for target in rel[key]:
                yield op.upsert("type_relations", {"attacking_type": attacker, "defending_type": target["name"],
                                                   "multiplier": mult})

    for s in fetch_all("pokemon-species"):
        yield op.upsert("pokemon_species", {
            "id": s["id"], "name": s["name"], "generation": s["generation"]["name"],
            "is_legendary": s["is_legendary"], "is_mythical": s["is_mythical"], "is_baby": s["is_baby"],
            "evolves_from": s["evolves_from_species"]["name"] if s["evolves_from_species"] else None,
            "evolution_chain_id": int(s["evolution_chain"]["url"].rstrip("/").split("/")[-1]),
        })

    for c in fetch_all("evolution-chain"):
        for row in walk_chain(c["chain"], 1, c["id"]):
            yield op.upsert("evolution_stages", row)

    for p in fetch_all("pokemon"):
        yield op.upsert("pokemon", {
            "id": p["id"], "name": p["name"], "height": p["height"], "weight": p["weight"],
            "base_experience": p["base_experience"], "is_default": p["is_default"],
            "species_name": p["species"]["name"],
        })
        for s in p["stats"]:
            yield op.upsert("pokemon_stats", {"pokemon_id": p["id"], "stat_name": s["stat"]["name"],
                                              "base_stat": s["base_stat"]})
        for t in p["types"]:
            yield op.upsert("pokemon_types", {"pokemon_id": p["id"], "slot": t["slot"], "type_name": t["type"]["name"]})

    yield op.checkpoint(state={"last_sync": time.strftime("%Y-%m-%d")})


connector = Connector(update=update, schema=schema)

if __name__ == "__main__":
    connector.debug(configuration={})
