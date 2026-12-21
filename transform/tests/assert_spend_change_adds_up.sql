-- The effects must explain the change in the amount paid to the cent, with nothing hidden.
select window_month, sum(amount) as explained, any_value(total_now - total_before) as change
from {{ ref('mart_spend_change') }}
group by window_month
having abs(sum(amount) - any_value(total_now - total_before)) > 0.01
