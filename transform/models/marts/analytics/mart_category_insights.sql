-- Category spend per month and channel: total, bio share, non-food (VAT 20%) share, and
-- the food split between animal and plant products (dim_subcategories.diet; the mixed
-- ones, such as prepared meals, are in neither). Long format - one row per (year_month,
-- category, channel) - so a BI layer can compute shares and filter/sum by channel.
-- Orders carry no per-line VAT, so non_food_vat_spend is store-only.
select
    l.year_month,
    l.category,
    l.channel,
    count(*)                                                                    as line_count,
    sum(l.total_after_discount)                                                 as spend,
    sum(case when regexp_matches(lower(l.product_label), '\bbio\b')
             then l.total_after_discount else 0 end)                            as bio_spend,
    sum(case when l.vat_percentage = '20.0' then l.total_after_discount else 0 end) as non_food_vat_spend,
    sum(case when s.diet = 'animal' then l.total_after_discount else 0 end)     as animal_spend,
    sum(case when s.diet = 'plant'  then l.total_after_discount else 0 end)     as plant_spend
from {{ ref('int_purchase_lines') }} l
left join {{ ref('dim_subcategories') }} s using (subcategory)
group by 1, 2, 3
order by 1, 2, 3
