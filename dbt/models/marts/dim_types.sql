-- One row per battle type (18).
select distinct type_name
from (
    select type_name from {{ ref('stg_pokemon_types') }}
    union
    select attacking_type from {{ ref('stg_type_relations') }}
    union
    select defending_type from {{ ref('stg_type_relations') }}
)
