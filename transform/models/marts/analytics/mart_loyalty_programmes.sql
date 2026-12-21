-- Cagnotte earned per programme and month ("AVANTAGES -15% PASS"...). Only the receipts
-- that detail it, i.e. the recent ones: check the first month before comparing.
select
    strftime(receipt_date, '%Y-%m') as year_month,
    reward_programme,
    count(distinct receipt_id)      as receipt_count,
    sum(earned_amount)              as earned_amount
from {{ ref('stg_receipt_rewards') }}
group by 1, 2
order by 1, 2
