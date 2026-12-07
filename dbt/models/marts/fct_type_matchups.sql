-- One row per (type combo, attacking type): the damage multiplier the combo takes.
-- Dual types multiply the two single-type multipliers. Missing pairs in the raw data are 1x.
with combos as (
    select distinct
        type_combo,
        case when is_dual_type then least(type_1, type_2) else type_1 end as type_a,
        case when is_dual_type then greatest(type_1, type_2) end as type_b
    from {{ ref('dim_pokemon') }}
)

select
    c.type_combo,
    a.type_name as attacking_type,
    coalesce(r1.multiplier, 1) * coalesce(r2.multiplier, 1) as multiplier
from combos c
cross join {{ ref('dim_types') }} a
left join {{ ref('stg_type_relations') }} r1
    on r1.attacking_type = a.type_name and r1.defending_type = c.type_a
left join {{ ref('stg_type_relations') }} r2
    on r2.attacking_type = a.type_name and r2.defending_type = c.type_b
