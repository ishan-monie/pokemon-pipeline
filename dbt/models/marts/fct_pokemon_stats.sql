-- One row per Pokemon: the six base stats pivoted into columns plus derived totals.
with pivoted as (
    select
        pokemon_id,
        max(case when stat_name = 'hp' then base_stat end) as hp,
        max(case when stat_name = 'attack' then base_stat end) as attack,
        max(case when stat_name = 'defense' then base_stat end) as defense,
        max(case when stat_name = 'special_attack' then base_stat end) as special_attack,
        max(case when stat_name = 'special_defense' then base_stat end) as special_defense,
        max(case when stat_name = 'speed' then base_stat end) as speed
    from {{ ref('stg_pokemon_stats') }}
    group by pokemon_id
)

select
    pv.*,
    hp + attack + defense + special_attack + special_defense + speed as total_stats,
    attack + special_attack + speed as offense_speed_total,
    round((attack + special_attack + speed)
        / (hp + attack + defense + special_attack + special_defense + speed), 4) as offense_speed_share
from pivoted pv
join {{ ref('dim_pokemon') }} d on pv.pokemon_id = d.pokemon_id
