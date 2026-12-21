-- Operation-grain fidélité fact: one row per cagnotte movement, for the extracted months
-- only (see mart_loyalty_coverage for the whole period).
select
    loyalty_operation_id,
    loyalty_date,
    strftime(loyalty_date, '%Y-%m') as year_month,
    store,
    earned_amount,
    burned_amount,
    is_canceled
from {{ ref('stg_loyalty') }}
