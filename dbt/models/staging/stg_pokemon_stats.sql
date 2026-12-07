select
    pokemon_id,
    replace(stat_name, '-', '_') as stat_name,
    base_stat
from {{ source('pokeapi', 'pokemon_stats') }}
