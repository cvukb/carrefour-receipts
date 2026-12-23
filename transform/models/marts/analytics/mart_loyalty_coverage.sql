-- Cagnotte earned and spent, one row per month, over the whole period - and how sure we
-- are of it. The loyalty history only reaches back about a year, far less than the
-- receipts, so each month says where its `earned_amount` comes from:
--
--   operations        extracted history: exact, bonuses without a receipt included
--   operations_empty  extracted month without any operation: a true zero
--   receipts          summed from the receipts and orders. Where both sources overlap it
--                     matches the history, minus the bonuses that have no receipt
--   unknown           nothing says what was earned: NULL, never 0
--
-- "Unknown" covers the months where no receipt mentions the cagnotte at all: a true zero
-- and a missing figure look the same there. `burned_amount` comes from the payments, so
-- it is known for every month, history or not: the history can miss spends (none is
-- recorded before March 2026 in one real extract, while the receipts show hundreds of
-- euros paid with the cagnotte). `burned_gap` measures it.
with store as (
    select
        strftime(receipt_date, '%Y-%m')           as year_month,
        count(*) filter (where not is_return)     as receipt_count,
        sum(coalesce(total_deferred_discount, 0)) as earned,
        sum(loyalty_payment)                      as burned
    from {{ ref('fct_receipts') }}
    group by 1
),

drive as (
    select
        strftime(order_date, '%Y-%m')             as year_month,
        sum(loyalty_earned)                       as earned,
        sum(loyalty_payment)                      as burned
    from {{ ref('fct_orders') }}
    where not is_cancelled
    group by 1
),

operations as (
    select
        year_month,
        count(*)                                  as operation_count,
        sum(earned_amount)                        as earned,
        sum(burned_amount)                        as burned
    from {{ ref('fct_loyalty') }}
    where not is_canceled
    group by 1
),

months as (
    select year_month from {{ ref('dim_month_spine') }}
    union
    select year_month from {{ ref('stg_loyalty_months') }}
),

joined as (
    select
        m.year_month,
        case
            when l.year_month is not null and coalesce(o.operation_count, 0) > 0 then 'operations'
            when coalesce(s.earned, 0) > 0                                       then 'receipts'
            when l.year_month is not null                                        then 'operations_empty'
            when coalesce(s.receipt_count, 0) = 0 and coalesce(d.earned, 0) > 0  then 'receipts'
            else 'unknown'
        end                                       as coverage,
        coalesce(o.operation_count, 0)            as operation_count,
        o.earned                                  as earned_operations,
        o.burned                                  as burned_operations,
        coalesce(s.earned, 0) + coalesce(d.earned, 0) as earned_receipts,
        coalesce(s.burned, 0) + coalesce(d.burned, 0) as burned_receipts
    from months m
    left join store s using (year_month)
    left join drive d using (year_month)
    left join operations o using (year_month)
    left join {{ ref('stg_loyalty_months') }} l using (year_month)
)

select
    year_month,
    coverage,
    operation_count,
    case coverage
        when 'operations'       then earned_operations
        when 'operations_empty' then 0
        when 'receipts'         then earned_receipts
    end                                           as earned_amount,
    burned_receipts                               as burned_amount,
    -- What the history says was spent: a second opinion, NULL without history.
    case when coverage = 'operations' then burned_operations end
                                                  as burned_history,
    -- Measured only where both sources exist: how far the receipts are from the truth.
    case when coverage = 'operations' then earned_operations - earned_receipts end
                                                  as earned_gap,
    case when coverage = 'operations' then burned_operations - burned_receipts end
                                                  as burned_gap
from joined
order by year_month
