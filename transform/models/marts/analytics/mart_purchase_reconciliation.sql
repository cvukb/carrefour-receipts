-- Does every purchase add up? One row per purchase: products, minus discounts, against
-- what was paid. `gap` is shown on the data-quality page instead of being hidden.
--
-- In store the figures reconcile to the cent. Drive orders keep small gaps (weighed
-- articles, refunds, a promo code that did not apply).
with store_lines as (
    select receipt_id, sum(total_price) as products, sum(immediate_discount) as line_discounts
    from {{ ref('fct_receipt_lines') }}
    group by 1
),

coupons as (
    select receipt_id, sum(coupon_amount) as coupons
    from {{ ref('stg_receipt_coupons') }}
    group by 1
),

drive_lines as (
    select order_number, sum(total_price) as products, sum(immediate_discount) as line_discounts
    from {{ ref('fct_order_lines') }}
    group by 1
),

checked as (
    select
        'store'                              as channel,
        r.receipt_id                         as purchase_id,
        r.receipt_date                       as purchase_date,
        coalesce(l.products, 0)              as products_amount,
        coalesce(l.line_discounts, 0)        as line_discounts,
        coalesce(c.coupons, 0)               as other_discounts,
        coalesce(r.total_paid, 0)            as total_paid,
        r.total_payment
    from {{ ref('fct_receipts') }} r
    left join store_lines l using (receipt_id)
    left join coupons c using (receipt_id)
    union all
    select
        'drive',
        o.order_number,
        o.order_date,
        coalesce(l.products, 0),
        coalesce(l.line_discounts, 0),
        o.promo_code_discount,
        coalesce(o.total_paid, 0),
        o.total_payment
    from {{ ref('fct_orders') }} o
    left join drive_lines l using (order_number)
    where not o.is_cancelled
)

select
    *,
    round(total_paid - (products_amount - line_discounts - other_discounts), 2) as gap,
    abs(total_paid - (products_amount - line_discounts - other_discounts)) < 0.02 as is_reconciled
from checked
