-- Loyalty (fidélité) operations, one row per operation: the cagnotte movement of a
-- shopping trip, or a bonus without any receipt ("CHALLENGE FIDELITE"). The API reports
-- `burned` as a negative movement; both amounts are exposed as positive here. Unlike the
-- receipts, these dates carry their offset, hence the conversion to French time.
with src as (
    {{ raw_table('loyalty__history', {
        'operation_id': 'varchar',
        'date': 'timestamptz',
        'store': 'varchar',
        'earned': 'double',
        'burned': 'double',
        'canceled': 'boolean',
    }) }}
)

select
    operation_id                       as loyalty_operation_id,
    cast(timezone('Europe/Paris', date) as date) as loyalty_date,
    store,
    coalesce(earned, 0)                as earned_amount,
    abs(coalesce(burned, 0))           as burned_amount,
    coalesce(canceled, false)          as is_canceled
from src
