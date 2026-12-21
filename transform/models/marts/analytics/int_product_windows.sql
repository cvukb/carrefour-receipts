-- What was bought over 12 months and over the 12 before, product by product, for every
-- month end that has two full years behind it. Feeds the spending breakdown, the product
-- summary and nothing else: `_now` / `_before` are the two halves of the comparison.
--
-- The label is split by `is_sold_by_weight`, so a price per kilogram is never compared
-- with a price per article. `is_comparable` marks the products bought in both years at
-- prices that can belong to the same article (beyond x2, a cut label hides another pack);
-- till corrections never are.
with complete as (
    select month_start, year_month
    from {{ ref('dim_month_spine') }}
    where is_complete
),

windows as (
    select month_start as window_end, year_month as window_month
    from complete
    where month_start >= (select min(month_start) from complete) + interval 23 month
),

monthly as (
    select
        product_label,
        is_sold_by_weight,
        any_value(category)                                 as category,
        any_value(subcategory)                              as subcategory,
        cast(date_trunc('month', purchase_date) as date)    as month_start,
        sum(total_price)                                    as shelf_spend,
        sum(priced_quantity)                                as quantity,
        sum(total_after_discount)                           as paid,
        count(distinct purchase_id)                         as purchases
    from {{ ref('int_purchase_lines') }}
    group by product_label, is_sold_by_weight, month_start
),

compared as (
    select
        w.window_end,
        w.window_month,
        m.product_label,
        m.is_sold_by_weight,
        any_value(m.category)                               as category,
        any_value(m.subcategory)                            as subcategory,
        {% for half, keep in [('now', '>'), ('before', '<=')] %}
        {% for measure in ['shelf_spend', 'quantity', 'paid', 'purchases'] %}
        coalesce(sum(m.{{ measure }}) filter (
            where m.month_start {{ keep }} w.window_end - interval 12 month
        ), 0)                                               as {{ measure }}_{{ half }},
        {% endfor %}
        {% endfor %}
    from windows w
    inner join monthly m
        on m.month_start <= w.window_end
        and m.month_start > w.window_end - interval 24 month
    group by w.window_end, w.window_month, m.product_label, m.is_sold_by_weight
),

priced as (
    select
        *,
        case when shelf_spend_now > 0 and quantity_now > 0
             then shelf_spend_now / quantity_now end        as price_now,
        case when shelf_spend_before > 0 and quantity_before > 0
             then shelf_spend_before / quantity_before end  as price_before
    from compared
)

select
    *,
    coalesce(price_now / price_before between 0.5 and 2, false)
        and subcategory is distinct from 'adjustment'      as is_comparable
from priced
