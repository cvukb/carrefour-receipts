-- Payment splits per receipt (card, loyalty wallet, vouchers...). Negative on returns.
with payments as (
    {{ raw_table('receipts__attributes__payment_info', {
        '_dlt_parent_id': 'varchar',
        'choice': 'varchar',
        'type': 'varchar',
        'amount': 'double',
    }) }}
)

select
    r.receipt_id,
    r.receipt_date,
    p.choice                            as payment_choice,
    p.type                              as payment_type_code,
    {{ payment_method('p.choice') }}    as payment_method,
    p.amount                            as payment_amount
from payments p
inner join {{ ref('stg_receipts') }} r
    on p._dlt_parent_id = r.receipt_dlt_key
