-- Checkout coupons, one row per coupon line. They reduce the receipt total but name no
-- product ("Coupon Rem Caisse"), so their value cannot be spread over the lines.
with coupons as (
    {{ raw_table('receipts__attributes__products__coupon', {
        '_dlt_parent_id': 'varchar',
        'label': 'varchar',
        'immediate_discount': 'double',
    }) }}
)

select
    r.receipt_id,
    r.receipt_date,
    c.label                                as coupon_label,
    -coalesce(c.immediate_discount, 0)     as coupon_amount
from coupons c
inner join {{ ref('stg_receipts') }} r
    on c._dlt_parent_id = r.receipt_dlt_key
