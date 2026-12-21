-- Minimal date dimension derived from the observed purchase dates.
with dates as (
    select distinct purchase_date as date_day
    from {{ ref('int_purchases') }}
    where purchase_date is not null
)

select
    date_day,
    extract(year from date_day)        as year,
    extract(month from date_day)       as month,
    extract(day from date_day)         as day,
    extract(isodow from date_day)      as iso_weekday,
    strftime(date_day, '%Y-%m')        as year_month
from dates
