select
    id as species_id,
    name as species_name,
    generation as generation_name,
    is_legendary,
    is_mythical,
    is_baby,
    evolves_from,
    evolution_chain_id
from {{ source('pokeapi', 'pokemon_species') }}
