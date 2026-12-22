-- The month in one row, both channels together: what was paid, what was saved, how often.
--
-- Savings have two parts of different natures: `immediate_discount` never left the
-- wallet, `loyalty_earned` is only a promise until it is spent (`loyalty_burned`), and is
-- NULL when unknown. `voucher_saving` happened before the till, when gift vouchers were
-- bought below their face value (rate declared in `.env`). `is_complete` is false for a first or last month seen only in part.
--
-- `immediate_discount` splits into the checkout coupons ("Coupon Rem Caisse": they reduce
-- the total without naming an article, receipts only) and the rest, the promotions on the
-- articles themselves.
with purchases as (
    select
        year_month,
        sum(total_paid)                                     as total_paid,
        sum(immediate_discount)                             as immediate_discount,
        count(*) filter (where not is_return)               as trip_count,
        sum(total_paid) filter (where not is_return)        as trip_spend,
        count(*) filter (where not is_return and channel = 'drive') as drive_count
    from {{ ref('int_purchases') }}
    group by year_month
),

coupons as (
    select
        strftime(receipt_date, '%Y-%m')                     as year_month,
        sum(coupon_amount)                                  as coupon_discount
    from {{ ref('stg_receipt_coupons') }}
    group by 1
),

vouchers as (
    select
        strftime(purchase_date, '%Y-%m')                    as year_month,
        sum(payment_amount)                                 as voucher_payment
    from {{ ref('fct_payments') }}
    where payment_method = 'gift_voucher'
    group by 1
)

select
    s.year_month,
    s.month_start,
    s.is_complete,
    coalesce(p.total_paid, 0)                               as total_paid,
    coalesce(p.immediate_discount, 0)                       as immediate_discount,
    coalesce(c.coupon_discount, 0)                          as coupon_discount,
    coalesce(p.immediate_discount, 0) - coalesce(c.coupon_discount, 0) as promotion_discount,
    coalesce(p.total_paid, 0) + coalesce(p.immediate_discount, 0) as shelf_spend,
    p.immediate_discount / nullif(p.total_paid + p.immediate_discount, 0) as discount_rate,
    l.coverage                                              as loyalty_coverage,
    l.earned_amount                                         as loyalty_earned,
    coalesce(l.burned_amount, 0)                            as loyalty_burned,
    l.burned_history                                        as loyalty_burned_history,
    coalesce(v.voucher_payment, 0)                          as voucher_payment,
    round(coalesce(v.voucher_payment, 0) * settings.gift_voucher_discount, 2) as voucher_saving,
    coalesce(p.trip_count, 0)                               as trip_count,
    coalesce(p.drive_count, 0)                              as drive_count,
    p.trip_spend / nullif(p.trip_count, 0)                  as average_basket
from {{ ref('dim_month_spine') }} s
cross join {{ ref('dim_settings') }} settings
left join purchases p using (year_month)
left join coupons c using (year_month)
left join vouchers v using (year_month)
left join {{ ref('mart_loyalty_coverage') }} l using (year_month)
order by s.year_month
