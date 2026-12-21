-- Payment splits per Drive order (card, loyalty wallet, PayPal...). Mirrors stg_payments.
with payments as (
    {{ raw_table('orders__payments', {
        '_dlt_parent_id': 'varchar',
        'choice': 'varchar',
        'amount': 'double',
    }) }}
)

select
    o.order_number,
    o.order_date,
    p.choice                            as payment_choice,
    {{ payment_method('p.choice') }}    as payment_method,
    p.amount                            as payment_amount
from payments p
inner join {{ ref('stg_orders') }} o
    on p._dlt_parent_id = o.order_dlt_key
