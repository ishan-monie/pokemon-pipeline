-- One row per type combo: defensive profile (weaknesses/resistances) next to average stats.
with defense as (
    select
        type_combo,
        count_if(multiplier > 1) as weaknesses,
        count_if(multiplier >= 4) as double_weaknesses,
        count_if(multiplier > 0 and multiplier < 1) as resistances,
        count_if(multiplier = 0) as immunities
    from {{ ref('fct_type_matchups') }}
    group by type_combo
),

stats as (
    select
        d.type_combo,
        count(*) as pokemon_count,
        round(avg(f.total_stats), 1) as avg_total_stats
    from {{ ref('dim_pokemon') }} d
    join {{ ref('fct_pokemon_stats') }} f on d.pokemon_id = f.pokemon_id
    group by d.type_combo
)

select
    s.type_combo,
    s.pokemon_count,
    s.avg_total_stats,
    d.weaknesses,
    d.double_weaknesses,
    d.resistances,
    d.immunities,
    d.resistances + d.immunities - d.weaknesses as net_defense_score
from stats s
join defense d on s.type_combo = d.type_combo
