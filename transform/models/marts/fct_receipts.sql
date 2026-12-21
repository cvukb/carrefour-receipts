-- Receipt-grain fact with the main payment methods (all of them: fct_payments).
--
-- Accounting identity, checked in mart_purchase_reconciliation:
--   total_before_discount - total_immediate_discount = total_paid = sum of payments
-- `total_deferred_discount` is the cagnotte earned: money given back later, not a
-- reduction of this receipt.
with payments as (
    select
        receipt_id,
        sum(payment_amount)                                                       as total_payment,
        sum(payment_amount) filter (where payment_method = 'loyalty_wallet')      as loyalty_payment,
        sum(payment_amount) filter (where payment_method in ('bank_card', 'pass_card')) as card_payment,
        sum(payment_amount) filter (where payment_method = 'gift_voucher')        as gift_voucher_payment
    from {{ ref('stg_payments') }}
    group by 1
)

select
    r.receipt_id,
    r.receipt_date,
    r.transaction_at,
    r.store_name,
    r.is_return,
    r.total_before_discount,
    r.total_immediate_discount,
    r.total_deferred_discount,
    r.total_paid,
    r.total_vat,
    coalesce(p.total_payment, 0)        as total_payment,
    coalesce(p.loyalty_payment, 0)      as loyalty_payment,
    coalesce(p.card_payment, 0)         as card_payment,
    coalesce(p.gift_voucher_payment, 0) as gift_voucher_payment
from {{ ref('stg_receipts') }} r
left join payments p using (receipt_id)
