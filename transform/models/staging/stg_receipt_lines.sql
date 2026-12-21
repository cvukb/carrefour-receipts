-- Line items joined back to their receipt for date/grain context.
--
-- `category` is a fallback for labels nobody classified: the 5.5% rate is food, while
-- the 20% rate (hygiene, but also alcohol and sweets) and the 10% rate (takeaway food,
-- but also plants and flowers) prove nothing.
with lines as (
    {{ raw_table('receipts__attributes__products__product', {
        '_dlt_parent_id': 'varchar',
        '_dlt_id': 'varchar',
        '_dlt_list_idx': 'bigint',
        'label': 'varchar',
        'vat_percentage': 'varchar',
        'quantity': 'double',
        'weight': 'double',
        'unit_type_code': 'varchar',
        'unit_price': 'double',
        'total_price': 'double',
        'immediate_discount': 'double',
    }) }}
)

select
    r.receipt_id,
    r.receipt_date,
    l._dlt_list_idx                                as line_index,
    l._dlt_id                                      as line_dlt_key,
    l.label                                        as product_label,
    l.vat_percentage,
    l.quantity,
    l.weight,
    l.unit_type_code,
    l.unit_price,
    l.total_price,
    -coalesce(l.immediate_discount, 0)             as immediate_discount,
    case when l.vat_percentage = '5.5' then 'food' else 'other' end as category
from lines l
inner join {{ ref('stg_receipts') }} r
    on l._dlt_parent_id = r.receipt_dlt_key
