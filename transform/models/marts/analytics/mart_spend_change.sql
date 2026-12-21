-- Why the spending changed: the last 12 months against the 12 before, split into effects
-- that add up *exactly* to the change in the amount paid (tested).
--
--   price        the same products got dearer or cheaper on the shelf
--   quantity     more or fewer articles, the same ones or others of the same kind
--   assortment   dearer or cheaper choices: the products that came in, against the ones
--                that went out of the same subcategory
--   discount     more (negative) or less (positive) checkout discount on the articles
--   other        what is not tied to an article: coupons, promo codes, bag deposits
--
-- When price and quantity move together their joint effect is shared equally (Bennet):
-- price change x average quantity, quantity change x average price. Nothing is left over.
-- `price` only covers the products found in both years (`price_coverage`): a cut label
-- that changes on the till looks like a new product, so part of a price rise may hide in
-- `assortment`. One row per (window_month, category, subcategory, effect).
with products as (
    select * from {{ ref('int_product_windows') }}
),

same as (
    select
        window_month, category, subcategory,
        (price_now - price_before) * (quantity_now + quantity_before) / 2 as price_effect,
        (quantity_now - quantity_before) * (price_now + price_before) / 2 as quantity_effect
    from products
    where is_comparable
),

-- Products bought in one year only, compared as a group within their subcategory.
turnover as (
    select
        window_month, category, subcategory, is_sold_by_weight,
        sum(shelf_spend_now)                                as spend_now,
        sum(shelf_spend_before)                             as spend_before,
        sum(quantity_now)                                   as quantity_now,
        sum(quantity_before)                                as quantity_before
    from products
    where not is_comparable
    group by window_month, category, subcategory, is_sold_by_weight
),

turnover_effects as (
    select
        *,
        case when least(spend_now, spend_before, quantity_now, quantity_before) > 0
             then (spend_now / quantity_now - spend_before / quantity_before)
                  * (quantity_now + quantity_before) / 2
             else 0
        end                                                 as choice_effect
    from turnover
),

effects as (
    select window_month, category, subcategory, 'price' as effect, price_effect as amount
    from same
    union all
    select window_month, category, subcategory, 'quantity', quantity_effect
    from same
    union all
    select
        window_month, category, subcategory, 'quantity',
        spend_now - spend_before - choice_effect
    from turnover_effects
    union all
    select window_month, category, subcategory, 'assortment', choice_effect
    from turnover_effects
    union all
    select
        window_month, category, subcategory, 'discount',
        (paid_now - shelf_spend_now) - (paid_before - shelf_spend_before)
    from products
),

windows as (
    select
        window_end,
        window_month,
        sum(shelf_spend_now) filter (where is_comparable)
            / nullif(sum(shelf_spend_now), 0)               as price_coverage
    from products
    group by window_end, window_month
),

paid as (
    select
        w.window_month,
        any_value(w.price_coverage)                         as price_coverage,
        coalesce(sum(p.total_paid) filter (
            where p.purchase_date >= w.window_end - interval 11 month
        ), 0)                                               as total_now,
        coalesce(sum(p.total_paid) filter (
            where p.purchase_date < w.window_end - interval 11 month
        ), 0)                                               as total_before
    from windows w
    inner join {{ ref('int_purchases') }} p
        on p.purchase_date < w.window_end + interval 1 month
        and p.purchase_date >= w.window_end - interval 23 month
    group by w.window_month
),

everything as (
    select window_month, category, subcategory, effect, sum(amount) as amount
    from effects
    group by all

    union all
    select
        p.window_month, 'unallocated', null, 'other',
        p.total_now - p.total_before - sum(e.amount)
    from paid p
    inner join effects e using (window_month)
    group by p.window_month, p.total_now, p.total_before
)

select
    e.*,
    p.total_now,
    p.total_before,
    p.price_coverage
from everything e
inner join paid p using (window_month)
order by e.window_month, e.effect, e.category, e.subcategory
