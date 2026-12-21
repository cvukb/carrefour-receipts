-- Cagnotte earned per programme on a receipt ("AVANTAGES -15% PASS"...). Carrefour only
-- details it on recent receipts; there, the groups add up to `total_deferred_discount`.
with rewards as (
    {{ raw_table('receipts__attributes__reward_groups', {
        '_dlt_parent_id': 'varchar',
        'group_name': 'varchar',
        'total_amount_with_vat': 'double',
    }) }}
)

select
    r.receipt_id,
    r.receipt_date,
    w.group_name                as reward_programme,
    w.total_amount_with_vat     as earned_amount
from rewards w
inner join {{ ref('stg_receipts') }} r
    on w._dlt_parent_id = r.receipt_dlt_key
