-- An unknown month must never be shown as a zero, nor a known one as missing.
select *
from {{ ref('mart_loyalty_coverage') }}
where (coverage = 'unknown') <> (earned_amount is null)
