-- No food line may be lost or duplicated on the way to the nutrition marts, and a line is
-- 'unknown' exactly when it has no weight.
select
    (select round(sum(total_after_discount), 2) from {{ ref('int_purchase_lines') }}
     where category = 'food')                                              as food_spend,
    (select round(sum(spend), 2) from {{ ref('mart_nutrition') }})         as nutrition_spend,
    (select count(*) from {{ ref('int_food_content') }}
     where (weight_source = 'unknown') <> (edible_grams is null))          as inconsistent
where food_spend is distinct from nutrition_spend or inconsistent > 0
