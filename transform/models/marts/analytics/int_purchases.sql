-- Purchase-grain union of in-store receipts and Drive orders, tagged with `channel`.
--
-- Refund slips stay in (their negative total belongs in the spending) but `is_return`
-- keeps them out of trip counts and average baskets. Cancelled orders are left out.
with store as (
    select
        'store'                                             as channel,
        receipt_id                                          as purchase_id,
        receipt_date                                        as purchase_date,
        store_name,
        is_return,
        coalesce(total_paid, 0)                             as total_paid,
        total_immediate_discount                            as immediate_discount,
        loyalty_payment
    from {{ ref('fct_receipts') }}
),

drive as (
    select
        'drive'                                             as channel,
        order_number                                        as purchase_id,
        order_date                                          as purchase_date,
        cast(null as varchar)                               as store_name,
        false                                               as is_return,
        coalesce(total_paid, 0)                             as total_paid,
        total_immediate_discount + promo_code_discount      as immediate_discount,
        loyalty_payment
    from {{ ref('fct_orders') }}
    where not is_cancelled
),

unioned as (
    select * from store
    union all
    select * from drive
)

select
    *,
    strftime(purchase_date, '%Y-%m')    as year_month,
    -- What would have been paid without the checkout discounts.
    total_paid + immediate_discount     as total_before_immediate_discount
from unioned
