select window_month, category, subcategory, effect
from {{ ref('mart_spend_change') }}
group by all
having count(*) > 1
