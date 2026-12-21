-- Line-grain union of in-store receipt lines and delivered Drive lines, tagged with
-- `channel`. Left out: cancelled orders, undelivered articles and bag deposits.
--
-- `priced_quantity` is what `price per unit` applies to: kilograms for loose produce,
-- articles otherwise. `net_grams` / `net_ml` are the content bought, from the scale or
-- from the pack size in the label; both NULL when neither is known.
with store as (
    select
        'store'              as channel,
        receipt_id           as purchase_id,
        receipt_date         as purchase_date,
        product_label,
        category,
        subcategory,
        vat_percentage,
        quantity,
        weight,
        unit_price,
        total_price,
        immediate_discount,
        total_after_discount
    from {{ ref('fct_receipt_lines') }}
),

drive as (
    select
        'drive'              as channel,
        l.order_number       as purchase_id,
        l.order_date         as purchase_date,
        l.product_label,
        l.category,
        l.subcategory,
        l.vat_percentage,
        l.quantity,
        l.weight,
        l.unit_price,
        l.total_price,
        l.immediate_discount,
        l.total_after_discount
    from {{ ref('fct_order_lines') }} l
    inner join {{ ref('fct_orders') }} o using (order_number)
    where not o.is_cancelled
      and l.quantity > 0
      and not l.is_returnable_bag
),

unioned as (
    select * from store
    union all
    select * from drive
)

select
    u.*,
    strftime(u.purchase_date, '%Y-%m')                             as year_month,
    (u.weight is not null)                                         as is_sold_by_weight,
    coalesce(u.weight, u.quantity)                                 as priced_quantity,
    coalesce(u.weight * 1000, u.quantity * p.pack_grams)           as net_grams,
    case when u.weight is null then u.quantity * p.pack_ml end     as net_ml
from unioned u
left join {{ ref('dim_products') }} p using (product_label)
