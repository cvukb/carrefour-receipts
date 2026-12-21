-- Order-grain fact for Drive orders, with the main payment methods. The Drive equivalent
-- of fct_receipts. `total_paid` excludes the refundable deposit of reusable bags, which
-- is why payments can exceed it. Cancelled orders stay here, flagged; int_purchases
-- leaves them out.
with payments as (
    select
        order_number,
        sum(payment_amount)                                                       as total_payment,
        sum(payment_amount) filter (where payment_method = 'loyalty_wallet')      as loyalty_payment,
        sum(payment_amount) filter (where payment_method in ('bank_card', 'pass_card')) as card_payment
    from {{ ref('stg_order_payments') }}
    group by 1
)

select
    o.order_number,
    o.order_date,
    o.service_type,
    o.delivery_channel,
    o.order_status,
    o.is_cancelled,
    o.total_amount                  as total_paid,
    o.total_immediate_discount,
    o.promo_code_discount,
    o.loyalty_earned,
    o.vat_at_20,
    o.vat_at_5,
    coalesce(p.total_payment, 0)    as total_payment,
    coalesce(p.loyalty_payment, 0)  as loyalty_payment,
    coalesce(p.card_payment, 0)     as card_payment
from {{ ref('stg_orders') }} o
left join payments p using (order_number)
