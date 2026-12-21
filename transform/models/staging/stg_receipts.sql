-- Receipt header, cleaned and renamed. One row per receipt.
--
-- `total_paid` is what the payments add up to: already net of the immediate (checkout)
-- discount, but not of the cagnotte, which is a means of payment. `is_return` flags the
-- refund slips (negative total), which are not shopping trips.
--
-- The API writes local times without an offset and dlt reads them as UTC: the UTC view of
-- the stored instant is therefore the time printed on the receipt.
with src as (
    {{ raw_table('receipts', {
        'id': 'varchar',
        '_dlt_id': 'varchar',
        'attributes__date_key': 'varchar',
        'attributes__gln': 'varchar',
        'attributes__store_name': 'varchar',
        'attributes__receipt_number': 'varchar',
        'attributes__transaction_date': 'timestamptz',
        'attributes__loyalty_card_number': 'varchar',
        'attributes__total_amount_before_discount': 'double',
        'attributes__total_amount_immediate_discount': 'double',
        'attributes__total_amount_deferred_discount': 'double',
        'attributes__total_paid_amount': 'double',
        'attributes__total_amount_vats': 'double',
    }) }}
)

select
    id                                                       as receipt_id,
    _dlt_id                                                  as receipt_dlt_key,
    cast(strptime(attributes__date_key, '%Y%m%d') as date)   as receipt_date,
    attributes__gln                                          as store_gln,
    attributes__store_name                                   as store_name,
    attributes__receipt_number                               as receipt_number,
    timezone('UTC', attributes__transaction_date)            as transaction_at,
    attributes__loyalty_card_number                          as loyalty_card_number,
    attributes__total_amount_before_discount                 as total_before_discount,
    -coalesce(attributes__total_amount_immediate_discount, 0) as total_immediate_discount,
    attributes__total_amount_deferred_discount               as total_deferred_discount,
    attributes__total_paid_amount                            as total_paid,
    attributes__total_amount_vats                            as total_vat,
    coalesce(attributes__total_paid_amount < 0, false)       as is_return
from src
