-- Drive order header, cleaned and renamed. One row per order. The nested product list is
-- flattened by the loader; here we rename, cast and flag cancelled orders, which are kept
-- for the record but must not count as spending. Times: see stg_receipts.
with src as (
    {{ raw_table('orders', {
        'order_number': 'varchar',
        '_dlt_id': 'varchar',
        'date': 'timestamptz',
        'service_type': 'varchar',
        'delivery_channel': 'varchar',
        'order_status': 'varchar',
        'total_amount': 'double',
        'immediate_discount_amount': 'double',
        'promo_code_amount': 'double',
        'loyalty_earned_amount': 'double',
        'vat_at_20': 'double',
        'vat_at_5': 'double',
        'slot_date_begin': 'timestamptz',
        'slot_date_end': 'timestamptz',
    }) }}
)

select
    order_number,
    _dlt_id                                        as order_dlt_key,
    cast(timezone('UTC', date) as date)            as order_date,
    service_type,
    delivery_channel,
    order_status,
    coalesce(regexp_matches(upper(order_status), 'ANNUL|CANCEL'), false) as is_cancelled,
    total_amount,
    coalesce(immediate_discount_amount, 0)         as total_immediate_discount,
    coalesce(promo_code_amount, 0)                 as promo_code_discount,
    coalesce(loyalty_earned_amount, 0)             as loyalty_earned,
    vat_at_20,
    vat_at_5,
    timezone('UTC', slot_date_begin)               as slot_begin_at,
    timezone('UTC', slot_date_end)                 as slot_end_at
from src
