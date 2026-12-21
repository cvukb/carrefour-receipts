-- What each food line brought home: edible grams, nutrients and servings.
--
-- A receipt rarely gives a weight for everything, so `weight_source` says where it comes
-- from, best first:
--   measured  the scale, or the pack size in the label;
--   piece     a number of pieces times the usual weight of one (a kiwi, an egg);
--   price     the amount paid, at the average price per kilogram of the same food in your
--             own purchases, or of its whole subcategory when it was never weighed;
--   unknown   none of these: the line has no nutrients and no servings.
--
-- Nutrients apply to the food as sold (dry pasta, raw meat), servings to the food as eaten:
-- `eaten_factor` turns dry lentils into cooked ones. Alcohol is left out of the energy and
-- nutrients: it only feeds `alcohol_grams`.
with profiles as (
    select
        f.*,
        c.energy_kcal,
        c.protein,
        c.fibre,
        c.sugars,
        c.saturated_fat,
        c.salt,
        c.alcohol
    from {{ ref('seed_foods') }} f
    left join {{ ref('seed_ciqual_2025') }} c using (ciqual_code)
),

lines as (
    select
        l.channel,
        l.purchase_id,
        l.purchase_date,
        l.year_month,
        l.product_label,
        l.subcategory,
        p.food,
        l.total_price,
        l.total_after_discount                                      as spend,
        l.quantity,
        p.pack_pieces,
        coalesce(l.net_grams, l.net_ml * coalesce(f.grams_per_ml, 1))
            * f.edible_share                                        as measured_grams,
        l.quantity * f.piece_grams * coalesce(
            p.pack_pieces,
            case
                when f.sold_singly
                    or regexp_matches(lower(l.product_label), '\b(piece|pièce|pce)\b')
                    then 1
            end
        )                                                           as piece_grams
    from {{ ref('int_purchase_lines') }} l
    left join {{ ref('dim_products') }} p using (product_label)
    left join profiles f on f.food = p.food
    where l.category = 'food'
),

known as (
    select
        *,
        coalesce(measured_grams, piece_grams) as known_grams
    from lines
),

food_prices as (
    select food, sum(total_price) / sum(known_grams) as price_per_gram
    from known
    where known_grams > 0 and total_price > 0
    group by food
),

subcategory_prices as (
    select subcategory, sum(total_price) / sum(known_grams) as price_per_gram
    from known
    where known_grams > 0 and total_price > 0
    group by subcategory
),

weighed as (
    select
        k.*,
        coalesce(
            k.known_grams,
            k.total_price / coalesce(f.price_per_gram, s.price_per_gram)
        ) as edible_grams,
        case
            when k.measured_grams is not null then 'measured'
            when k.piece_grams is not null then 'piece'
            when coalesce(f.price_per_gram, s.price_per_gram) is not null then 'price'
            else 'unknown'
        end as weight_source
    from known k
    left join food_prices f using (food)
    left join subcategory_prices s using (subcategory)
)

select
    w.channel,
    w.purchase_id,
    w.purchase_date,
    w.year_month,
    w.product_label,
    w.subcategory,
    w.food,
    f.label_fr                                                      as food_label_fr,
    s.diet,
    f.processing,
    w.spend,
    -- Water, coffee, salt and alcohol are not expected to feed anyone.
    coalesce(w.subcategory, '') not in (
        'water', 'coffee_tea', 'grocery_other', 'alcohol'
    )                                                               as is_nutritive,
    case when f.ciqual_code is null then 'unknown' else w.weight_source end as weight_source,
    case when f.ciqual_code is not null then w.edible_grams end     as edible_grams,
    {% for nutrient in ['energy_kcal', 'protein', 'fibre', 'sugars', 'saturated_fat', 'salt'] -%}
    case
        when w.subcategory <> 'alcohol' then w.edible_grams * f.{{ nutrient }} / 100
    end                                                             as {{ nutrient }},
    {% endfor -%}
    case when f.pnns_group = 'alcohol' then w.edible_grams * f.alcohol / 100 end as alcohol_grams,
    f.dozen_group,
    w.edible_grams * f.eaten_factor / f.dozen_grams                 as dozen_servings,
    f.pnns_group,
    -- A standard drink is a weight of pure alcohol, not of beverage.
    case
        when f.pnns_group = 'alcohol' then w.edible_grams * f.alcohol / 100
        else w.edible_grams * f.eaten_factor
    end / f.pnns_grams                                              as pnns_servings
from weighed w
left join profiles f using (food)
left join {{ ref('dim_subcategories') }} s on s.subcategory = w.subcategory
