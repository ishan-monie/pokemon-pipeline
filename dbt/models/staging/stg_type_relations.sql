-- Only non-neutral pairs exist here (2x, 0.5x, 0x). A missing pair means 1x.
select
    attacking_type,
    defending_type,
    multiplier
from {{ source('pokeapi', 'type_relations') }}
where attacking_type not in ('stellar', 'unknown', 'shadow')
  and defending_type not in ('stellar', 'unknown', 'shadow')
