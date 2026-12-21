-- Line-item-grain fact: one row per product line of a receipt, with net price and
-- classification (dim_products). `total_after_discount` is net of the line's immediate
-- discount but not of checkout coupons, which name no product.
select
    l.receipt_id,
    l.receipt_date,
    l.line_index,
    l.product_label,
    p.category,
    p.subcategory,
    l.vat_percentage,
    l.quantity,
    l.weight,
    l.unit_price,
    l.total_price,
    l.immediate_discount,
    l.total_price - l.immediate_discount as total_after_discount
from {{ ref('stg_receipt_lines') }} l
left join {{ ref('dim_products') }} p using (product_label)
