select
    species_name,
    chain_id as evolution_chain_id,
    stage as evolution_stage,
    is_final_stage
from {{ source('pokeapi', 'evolution_stages') }}
