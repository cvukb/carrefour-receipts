-- One row per payment, both channels, with a normalized `payment_method`.
select
    'store'             as channel,
    receipt_id          as purchase_id,
    receipt_date        as purchase_date,
    payment_method,
    payment_choice,
    payment_amount
from {{ ref('stg_payments') }}
union all
select
    'drive',
    p.order_number,
    p.order_date,
    p.payment_method,
    p.payment_choice,
    p.payment_amount
from {{ ref('stg_order_payments') }} p
inner join {{ ref('stg_orders') }} o using (order_number)
where not o.is_cancelled
