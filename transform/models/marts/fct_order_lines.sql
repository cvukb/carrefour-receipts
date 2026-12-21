-- Line-item-grain fact for Drive orders: the Drive equivalent of fct_receipt_lines.
-- Quantities and prices are those delivered; `quantity_requested` keeps the request.
select
    l.order_number,
    l.order_line_id,
    l.order_date,
    l.line_index,
    l.product_label,
    l.brand,
    l.ean,
    l.is_substitution,
    l.is_returnable_bag,
    p.category,
    p.subcategory,
    l.vat_percentage,
    l.quantity_requested,
    l.quantity,
    l.weight,
    l.unit_price,
    l.total_price,
    l.immediate_discount,
    l.total_price - l.immediate_discount as total_after_discount
from {{ ref('stg_order_lines') }} l
left join {{ ref('dim_products') }} p using (product_label)
