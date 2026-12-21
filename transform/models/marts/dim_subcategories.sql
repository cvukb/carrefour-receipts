-- The product taxonomy: French names, coarse category, plant/animal origin.
select
    subcategory,
    category,
    label_fr,
    diet
from {{ ref('seed_subcategories') }}
