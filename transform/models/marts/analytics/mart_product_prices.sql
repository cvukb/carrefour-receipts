-- Per-product monthly price series per channel, for tracking the price of the most
-- frequently bought products and of the staple baskets.
--
-- `avg_unit_price` is per kilogram for loose produce (`is_sold_by_weight`), per article
-- otherwise, before discounts. Refund lines are left out: they would repeat an old price.
-- Grain: one row per (product_label, year_month, channel).
with monthly_price as (
    select
        product_label,
        subcategory,
        channel,
        year_month,
        bool_or(is_sold_by_weight)                         as is_sold_by_weight,
        sum(total_price) / nullif(sum(priced_quantity), 0) as avg_unit_price,
        sum(quantity)                                      as quantity,
        count(*)                                           as line_count
    from {{ ref('int_purchase_lines') }}
    where quantity > 0 and total_price > 0
    group by 1, 2, 3, 4
),

product_totals as (
    select product_label, sum(quantity) as total_quantity
    from monthly_price
    group by 1
)

select
    mp.product_label,
    mp.subcategory,
    mp.channel,
    mp.year_month,
    mp.is_sold_by_weight,
    mp.avg_unit_price,
    mp.quantity,
    mp.line_count,
    pt.total_quantity,
    (pt.total_quantity >= 5)                          as is_top_product
from monthly_price mp
join product_totals pt using (product_label)
order by mp.product_label, mp.channel, mp.year_month
