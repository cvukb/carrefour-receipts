-- Contiguous monthly spine from the first to the last purchase month (store + Drive).
--
-- Months without any shopping are otherwise missing. Rolling 3/6/12-month averages
-- and year-over-year (lag 12) windows must run over a gap-free month series, otherwise
-- empty months are silently skipped and the windows span the wrong period. All
-- time-series analytics marts left-join onto this spine (per channel).
--
-- `is_complete` tells the months seen in full, the only ones fit for year-over-year
-- comparisons and forecasts. The month of the last purchase never is (the next purchases
-- may not be loaded yet), nor is a first month whose first purchase comes after the 7th.
with bounds as (
    select
        min(purchase_date)                      as first_day,
        date_trunc('month', min(purchase_date)) as start_month,
        date_trunc('month', max(purchase_date)) as end_month
    from {{ ref('int_purchases') }}
),

months as (
    select
        unnest(generate_series(start_month, end_month, interval '1 month')) as month_start,
        first_day,
        end_month
    from bounds
)

select
    cast(month_start as date)        as month_start,
    strftime(month_start, '%Y-%m')   as year_month,
    extract(year from month_start)   as year,
    extract(month from month_start)  as month,
    month_start < end_month
        and (month_start >= first_day or extract(day from first_day) <= 7) as is_complete
from months
