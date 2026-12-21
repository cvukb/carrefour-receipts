-- Loyalty (fidélité) operations, one row per operation: the cagnotte movement of a
-- shopping trip, or a bonus without any receipt ("CHALLENGE FIDELITE"). The API reports
-- `burned` as a negative movement; both amounts are exposed as positive here. Unlike the
-- receipts, these dates carry their offset, hence the conversion to French time.
--
-- Two quirks of the API: spends come without an operation id, and an operation can be listed
-- twice, id and all. A repeated id with the same content counts once (a different content
-- under one id still fails the uniqueness test). Without an id nothing is dropped: the key is
-- built from the content, numbered in case two spends are alike.
with src as (
    {{ raw_table('loyalty__history', {
        'operation_id': 'varchar',
        'date': 'timestamptz',
        'store': 'varchar',
        'earned': 'double',
        'burned': 'double',
        'canceled': 'boolean',
    }) }}
),

numbered as (
    select
        *,
        row_number() over (
            partition by operation_id, date, store, earned, burned, canceled
        )                              as copy
    from src
)

select
    coalesce(
        operation_id,
        'no-id-' || md5(concat_ws(
            '|', epoch(date), coalesce(store, ''), coalesce(earned, 0),
            coalesce(burned, 0), coalesce(canceled, false)
        )) || '-' || copy
    )                                  as loyalty_operation_id,
    cast(timezone('Europe/Paris', date) as date) as loyalty_date,
    store,
    coalesce(earned, 0)                as earned_amount,
    abs(coalesce(burned, 0))           as burned_amount,
    coalesce(canceled, false)          as is_canceled
from numbered
where operation_id is null or copy = 1
