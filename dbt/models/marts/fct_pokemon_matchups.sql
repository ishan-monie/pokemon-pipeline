-- One row per (Pokemon, attacking type): the damage multiplier that Pokemon takes.
-- Built by joining each Pokemon to the matchup row for its type combo.
-- 4 = double weakness, 2 = weak, 1 = neutral, 0.5 / 0.25 = resists, 0 = immune.
select
    d.pokemon_id,
    m.attacking_type,
    m.multiplier,
    case
        when m.multiplier = 0 then 'immune'
        when m.multiplier < 1 then 'resists'
        when m.multiplier > 1 then 'weak'
        else 'neutral'
    end as effectiveness
from {{ ref('dim_pokemon') }} d
join {{ ref('fct_type_matchups') }} m on d.type_combo = m.type_combo
