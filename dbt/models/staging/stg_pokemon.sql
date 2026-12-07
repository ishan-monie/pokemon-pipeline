-- One row per default form. Alternate forms (megas, regional variants, etc) are dropped
-- so each species is counted once.
select
    id as pokemon_id,
    name as pokemon_name,
    species_name,
    height,
    weight,
    base_experience
from {{ source('pokeapi', 'pokemon') }}
where is_default
