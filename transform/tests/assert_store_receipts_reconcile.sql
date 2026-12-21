-- In store, products minus discounts equal the amount paid, to the cent. A warning, not an
-- error: a receipt that does not add up is worth a look, not a blocked build.
{{ config(severity='warn') }}

select *
from {{ ref('mart_purchase_reconciliation') }}
where channel = 'store' and not is_reconciled
