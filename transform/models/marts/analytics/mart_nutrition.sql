-- Nutrients bought per month, channel and food, with how their weight was obtained.
--
-- Purchases, not intake: nothing here knows about restaurants, guests or what was thrown
-- away. `food` is NULL when a product has no nutrition profile. Sums of `spend` cover every
-- food line, so that the share left out can always be told.
select
    year_month,
    channel,
    subcategory,
    food,
    food_label_fr,
    diet,
    processing,
    weight_source,
    is_nutritive,
    sum(spend)                as spend,
    sum(edible_grams) / 1000  as edible_kg,
    sum(energy_kcal)          as energy_kcal,
    sum(protein)              as protein,
    sum(fibre)                as fibre,
    sum(sugars)               as sugars,
    sum(saturated_fat)        as saturated_fat,
    sum(salt)                 as salt,
    sum(alcohol_grams)        as alcohol_grams,
    any_value(dozen_group)    as dozen_group,
    sum(dozen_servings)       as dozen_servings,
    any_value(pnns_group)     as pnns_group,
    sum(pnns_servings)        as pnns_servings
from {{ ref('int_food_content') }}
group by all
