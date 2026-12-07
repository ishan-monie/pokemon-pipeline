-- Average stats per generation, split by primary type, whether the Pokemon is fully evolved,
-- and whether it is legendary/mythical. Used for the power creep charts.
select
    d.generation_id,
    d.generation_name,
    d.region,
    d.type_1,
    d.is_final_stage,
    d.is_legendary_or_mythical,
    count(*) as pokemon_count,
    round(avg(f.total_stats), 1) as avg_total_stats,
    round(avg(f.attack + f.special_attack), 1) as avg_offense,
    round(avg(f.speed), 1) as avg_speed,
    round(avg(f.offense_speed_share), 4) as avg_offense_speed_share
from {{ ref('dim_pokemon') }} d
join {{ ref('fct_pokemon_stats') }} f on d.pokemon_id = f.pokemon_id
group by all
