-- Shelf spend and quantity per food product and month: the input of the price indexes.
-- Discounts, refunds and till corrections are left out, they are not prices. The product
-- key keeps loose and packed sales of one label apart (euros per kilogram or per article).
select
    product_label || case when is_sold_by_weight then ' [kg]' else '' end as product_label,
    cast(extract(year from purchase_date) * 12 + extract(month from purchase_date) - 1
         as integer)                                        as month_number,
    sum(total_price)                                        as spend,
    sum(priced_quantity)                                    as quantity
from {{ ref('int_purchase_lines') }}
where category = 'food'
  and quantity > 0
  and total_price > 0
group by 1, 2
