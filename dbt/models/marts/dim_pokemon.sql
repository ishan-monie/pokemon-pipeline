-- One row per Pokemon (default form) with its generation, evolution stage and types.
-- competitive_tier is the Smogon tier from Pokemon Showdown (Illegal = not usable in current play).
-- type_combo is alphabetical so Fire/Flying and Flying/Fire count as the same combo.
with types as (
    select
        pokemon_id,
        max(case when slot = 1 then type_name end) as type_1,
        max(case when slot = 2 then type_name end) as type_2
    from {{ ref('stg_pokemon_types') }}
    group by pokemon_id
)

select
    p.pokemon_id,
    p.pokemon_name,
    p.species_name,
    p.height,
    p.weight,
    g.generation_id,
    g.generation_name,
    g.region,
    s.is_legendary,
    s.is_mythical,
    s.is_baby,
    (s.is_legendary or s.is_mythical) as is_legendary_or_mythical,
    e.evolution_stage,
    e.is_final_stage,
    t.type_1,
    t.type_2,
    (t.type_2 is not null) as is_dual_type,
    coalesce(ct.tier, 'Illegal') as competitive_tier,
    ct.tier_rank,
    (ct.tier_rank is not null) as is_ranked_tier,
    case
        when t.type_2 is null then t.type_1
        else least(t.type_1, t.type_2) || '/' || greatest(t.type_1, t.type_2)
    end as type_combo
from {{ ref('stg_pokemon') }} p
join {{ ref('stg_pokemon_species') }} s on p.species_name = s.species_name
join {{ ref('stg_generations') }} g on s.generation_name = g.generation_name
join {{ ref('stg_evolution_stages') }} e on p.species_name = e.species_name
join types t on p.pokemon_id = t.pokemon_id
left join {{ ref('stg_competitive_tiers') }} ct
    on regexp_replace(p.species_name, '[^a-z0-9]', '') = ct.showdown_id
