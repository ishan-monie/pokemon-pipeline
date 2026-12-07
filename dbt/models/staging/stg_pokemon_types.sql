-- Drops the non-battle types PokeAPI lists (stellar, unknown, shadow).
select
    pokemon_id,
    slot,
    type_name
from {{ source('pokeapi', 'pokemon_types') }}
where type_name not in ('stellar', 'unknown', 'shadow')
