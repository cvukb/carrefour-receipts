-- Drive order line items joined back to their order for date/grain context.
--
-- `quantity` and `total_price` are what was DELIVERED (and charged), not what was asked
-- for: `quantity_requested` keeps the request. Reusable bags are a refundable deposit,
-- not a purchase: `is_returnable_bag` lets the marts leave them out. Orders carry no
-- per-line VAT, so `vat_percentage` is NULL.
with lines as (
    {{ raw_table('orders__lines', {
        '_dlt_parent_id': 'varchar',
        '_dlt_list_idx': 'bigint',
        'order_line_index': 'bigint',
        'title': 'varchar',
        'brand': 'varchar',
        'ean': 'varchar',
        'packaging': 'varchar',
        'order_category_code': 'varchar',
        'is_substitution': 'boolean',
        'is_returnable_bag': 'boolean',
        'qty_requested': 'double',
        'qty_delivered': 'double',
        'picked_weight_kg': 'double',
        'unit_price': 'double',
        'line_total': 'double',
        'delivered_total': 'double',
        'immediate_discount': 'double',
    }) }}
),

delivered as (
    select
        *,
        -- Not delivered yet (or an older load): fall back on the request.
        coalesce(qty_delivered, qty_requested, 0) as quantity
    from lines
)

select
    o.order_number,
    o.order_date,
    l.order_line_index                             as line_index,
    o.order_number || '-' || l._dlt_list_idx       as order_line_id,
    l.title                                        as product_label,
    l.brand,
    l.ean,
    l.packaging,
    l.order_category_code,
    coalesce(l.is_substitution, false)             as is_substitution,
    coalesce(l.is_returnable_bag, false)           as is_returnable_bag,
    cast(null as varchar)                          as vat_percentage,
    l.qty_requested                                as quantity_requested,
    l.quantity,
    case when l.quantity > 0 then nullif(l.picked_weight_kg, 0) end as weight,
    l.unit_price,
    coalesce(
        case when l.quantity = 0 then 0 end,
        l.delivered_total,
        l.line_total * l.quantity / nullif(l.qty_requested, 0),
        l.unit_price * l.quantity
    )                                              as total_price,
    case when l.quantity > 0 then coalesce(l.immediate_discount, 0) else 0 end
                                                   as immediate_discount,
    'other'                                        as category
from delivered l
inner join {{ ref('stg_orders') }} o
    on l._dlt_parent_id = o.order_dlt_key
