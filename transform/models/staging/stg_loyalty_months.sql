-- Months for which the loyalty history was actually extracted. A month listed here
-- without any operation is a true zero; a month missing here is unknown.
with src as (
    {{ raw_table('loyalty', {'_id': 'varchar'}) }}
)

select left(_id, 4) || '-' || right(_id, 2) as year_month
from src
where _id is not null
