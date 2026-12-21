-- The products that weigh the most, over the last 12 complete months against the 12
-- before. Empty until there are two years of history. One row per product (and per way of
-- selling it: by weight or by article).
with latest as (
    select *
    from {{ ref('int_product_windows') }}
    where window_end = (select max(window_end) from {{ ref('int_product_windows') }})
)

select
    window_month,
    product_label,
    is_sold_by_weight,
    category,
    subcategory,
    paid_now                                                as spend,
    paid_before                                             as spend_before,
    paid_now / nullif(sum(paid_now) over (), 0)             as spend_share,
    quantity_now                                            as quantity,
    quantity_before,
    purchases_now                                           as purchases,
    price_now,
    price_before,
    case when is_comparable then price_now / price_before - 1 end as price_change,
    -- What the price change alone cost over the year, at the average quantity.
    case when is_comparable
         then (price_now - price_before) * (quantity_now + quantity_before) / 2
    end                                                     as price_effect
from latest
where paid_now <> 0 or paid_before <> 0
order by paid_now desc
