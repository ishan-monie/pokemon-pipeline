-- Compares each Pokemon's total stats with others at the same evolution stage.
-- stage_group separates lone Pokemon (never evolve) from Pokemon that are part of a chain.
select
    d.pokemon_id,
    d.pokemon_name,
    d.generation_id,
    d.type_combo,
    d.is_legendary_or_mythical,
    d.evolution_stage,
    d.is_final_stage,
    f.total_stats,
    round(avg(f.total_stats) over (partition by d.evolution_stage, d.is_final_stage), 1) as stage_avg_total,
    round((f.total_stats - avg(f.total_stats) over (partition by d.evolution_stage, d.is_final_stage))
        / nullif(stddev(f.total_stats) over (partition by d.evolution_stage, d.is_final_stage), 0), 2) as z_score
from {{ ref('dim_pokemon') }} d
join {{ ref('fct_pokemon_stats') }} f on d.pokemon_id = f.pokemon_id
