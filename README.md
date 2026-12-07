# Pokémon Team Builder: an end-to-end data pipeline

MLDS 430 Data Warehousing final project. A pipeline that pulls Pokémon data from PokeAPI and Smogon's
competitive tiers, loads it into Snowflake, models it with dbt, and serves an interactive Streamlit
dashboard for building and stress-testing a competitive team.

## Pipeline

```
PokeAPI ─┐
         ├─> Fivetran Connector SDK ──> Snowflake (raw) ──> dbt (staging + marts) ──> Streamlit
Showdown ┘     extract/connector.py       PC_FIVETRAN_DB        DBT_DB.POKEMON           app/
```

| Layer | Tool | Where |
|---|---|---|
| Extract + load | Fivetran Connector SDK (Python) | [extract/connector.py](extract/connector.py) |
| Warehouse | Snowflake | raw: `PC_FIVETRAN_DB.POKEMON_POKEAPI`, modeled: `DBT_DB.POKEMON` |
| Transform | dbt (dbt-snowflake) | [dbt/](dbt/) |
| Dashboard | Streamlit + Altair | [app/streamlit_app.py](app/streamlit_app.py) |

## Data sources

- **PokeAPI** (pokeapi.co): Pokémon, species, types, evolution chains, generations.
- **Pokémon Showdown `formats-data.ts`** (github.com/smogon/pokemon-showdown): the Smogon competitive tier
  (OU, UU, RU, ...) for each species. PokeAPI has no competitive data. This is a **snapshot** of current
  Generation 9 singles tiers, taken in December 2026.

## 1. Extract and load (Fivetran Connector SDK)

`extract/connector.py` defines a schema of 8 tables and an `update()` function that calls the PokeAPI
endpoints in parallel and upserts rows. It deploys to Fivetran with `fivetran deploy`, and Fivetran loads
the tables into Snowflake.

Raw tables: `pokemon` (1,351 incl. alternate forms), `pokemon_stats`, `pokemon_types`, `pokemon_species`
(1,025), `evolution_stages`, `type_relations`, `generations`, `competitive_tiers` (1,416).

Deploy (the API key is a base64 `key:secret`, set in your terminal, never committed):

```powershell
cd extract
$env:FIVETRAN_KEY = "<base64 key>"
fivetran deploy --api-key $env:FIVETRAN_KEY --destination Snowflake --connection pokemon_pokeapi --python-version 3.14
```

To test locally without Fivetran: `python connector.py` (writes a local DuckDB file, which is git-ignored).

## 2. Warehouse (Snowflake)

Raw tables land in `PC_FIVETRAN_DB.POKEMON_POKEAPI`. dbt builds staging views and mart tables in
`DBT_DB.POKEMON`. Authentication for dbt and the app is key-pair (`SNOWFLAKE_USER`,
`SNOWFLAKE_PRIVATE_KEY_PATH` environment variables).

## 3. Transform (dbt)

```powershell
cd dbt
$env:SNOWFLAKE_USER = "<user>"
$env:SNOWFLAKE_PRIVATE_KEY_PATH = "<path to private key>"
dbt deps
dbt run --profiles-dir .
dbt test --profiles-dir .
dbt docs generate --profiles-dir . ; dbt docs serve --profiles-dir .
```

**Staging (views)** clean the raw tables: `stg_pokemon` (default forms only), `stg_pokemon_stats`,
`stg_pokemon_types` (drops stellar/unknown/shadow), `stg_pokemon_species`, `stg_evolution_stages`,
`stg_type_relations`, `stg_generations`, `stg_competitive_tiers` (adds a numeric tier rank).

**Marts (tables)**, each one Snowflake table:

| Model | Grain | Purpose |
|---|---|---|
| `dim_pokemon` | one row per Pokémon | generation, evolution stage, types, competitive tier |
| `dim_types` | one row per type | the 18 battle types |
| `fct_pokemon_stats` | one row per Pokémon | six stats pivoted, total, offense/speed share |
| `fct_type_matchups` | type combo x attacking type | damage multiplier (dual types multiply) |
| `fct_pokemon_matchups` | Pokémon x attacking type | multiplier each Pokémon takes (feeds the weakness grid) |
| `type_combo_summary` | one row per type combo | weaknesses, resistances, immunities, average stats |
| `fct_stat_outliers` | one row per Pokémon | z-score of total stats within its evolution stage |
| `agg_generation_stats` | generation x type x stage | averages by generation |

**Tests** (see the `schema.yml` files): `unique`, `not_null`, `accepted_values` (stats, slots, multipliers,
evolution stages, effectiveness), `relationships` (Pokémon to generations/types, facts to dimensions), and
`dbt_utils.unique_combination_of_columns` on composite keys. Every model and key column has a description,
and `dbt docs` shows the lineage graph.

## 4. Dashboard (Streamlit)

```powershell
pip install -r requirements.txt
cd app
$env:SNOWFLAKE_USER = "<user>"
$env:SNOWFLAKE_PRIVATE_KEY_PATH = "<path to private key>"
streamlit run streamlit_app.py
```

Pick up to six Pokémon and the page shows:

- **Team cards** with artwork, typing, competitive tier and total stats.
- **Weakness grid** and **exposure chart**: which attacking types hurt the team and where it is covered.
- **Threat check**: choose an opponent's one or two types and see how each team member fares, both damage
  taken and damage dealt back, with the best answer highlighted.
- **Suggestions**: Pokémon from chosen tiers that resist the types hurting the team most.
- **Stat ladder**: total stats by competitive tier, with the team marked.

Interactive controls: team multiselect, tier multiselect, opponent-type multiselect, hover tooltips on
every chart.

## 5. Orchestration (Airflow, optional)

An Astro Airflow project in [airflow/](airflow/) runs the whole pipeline as one DAG, `pokemon_pipeline`:

```
fivetran_sync  ->  dbt_run  ->  dbt_test
```

- `fivetran_sync` calls the Fivetran REST API to start a sync of the connector and waits for it to finish.
  Set the DAG param `run_fivetran_sync` to `false` to run only the dbt steps.
- `dbt_run` and `dbt_test` run the dbt project, which is mounted into the container.
- It is scheduled weekly, since the source data rarely changes.

Run it locally (needs Docker and the Astro CLI):

```powershell
cd airflow
copy .env.example .env        # then fill in FIVETRAN_API_KEY, FIVETRAN_CONNECTION_ID and the key path
$env:SNOWFLAKE_KEY_FILE = "C:/path/to/rsa_key.p8"
astro dev start               # Airflow UI at http://localhost:8080
```

Secrets stay out of the repo: the `.env` file is git-ignored and the Snowflake key is mounted from the
host at run time. A successful run is in [screenshots/airflow_dag_success.png](screenshots/airflow_dag_success.png).

## Notes and limitations

- Tiers are a snapshot and only species legal in current play have a ranked tier; the rest show as
  `Illegal`, `LC` or `NFE`. Tier reflects usage and banlists, not just stats.
- Type matchups use type effectiveness only. Abilities, moves and items are not modeled.
- Alternate forms (megas, regional variants) are excluded so each species counts once.
- The source changes rarely (new games every year or two; Smogon tiers every few months), so the connector is
  meant to run on a slow schedule (weekly or on demand), mainly to pick up new releases and tier updates.
- Credentials are never committed: the private key and API keys stay in the user's environment.

## Repo layout

```
extract/      Fivetran connector (connector.py, configuration.json)
airflow/      Airflow DAG that runs sync, dbt run and dbt test
dbt/          dbt project (models/staging, models/marts, tests in schema.yml)
app/          Streamlit dashboard
screenshots/  pipeline run evidence
requirements.txt
```
