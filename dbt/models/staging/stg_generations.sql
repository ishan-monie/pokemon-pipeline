select
    id as generation_id,
    name as generation_name,
    region
from {{ source('pokeapi', 'generations') }}
