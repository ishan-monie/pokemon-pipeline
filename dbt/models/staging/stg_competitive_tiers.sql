-- Smogon tiers from Pokemon Showdown. tier_rank orders the main singles ladder
-- (1 = strongest). LC, NFE and Illegal have no rank because they are not on that ladder.
select
    showdown_id,
    tier,
    doubles_tier,
    case tier
        when 'AG' then 1 when 'Uber' then 2 when 'OU' then 3 when 'UUBL' then 4
        when 'UU' then 5 when 'RUBL' then 6 when 'RU' then 7 when 'NUBL' then 8
        when 'NU' then 9 when 'PUBL' then 10 when 'PU' then 11 when 'ZUBL' then 12
        when 'ZU' then 13
    end as tier_rank
from {{ source('pokeapi', 'competitive_tiers') }}
