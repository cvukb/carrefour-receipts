-- Servings bought against each benchmark, per month and channel (0 when nothing was
-- bought). Benchmarks a receipt cannot measure (spices, water, exercise) are left out.
--
-- `amount` is in the unit of the benchmark and adds up across months and channels. It is a
-- minimum when `unweighed_spend` is not 0: that part of the group has no known weight.
-- `per_person_per_day` divides it by the days of the month seen in the data and by the
-- household size declared in `.env`: compare it with `target_per_day`.
with bounds as (
    select min(purchase_date) as first_day, max(purchase_date) as last_day
    from {{ ref('int_purchases') }}
),

months as (
    select
        s.year_month,
        s.is_complete,
        1 + date_diff(
            'day',
            greatest(s.month_start, cast(b.first_day as date)),
            least(cast(s.month_start + interval '1 month' - interval '1 day' as date),
                  cast(b.last_day as date))
        ) as days
    from {{ ref('dim_month_spine') }} s
    cross join bounds b
),

amounts as (
    select
        year_month, channel, 'daily_dozen' as system, dozen_group as target_key,
        sum(dozen_servings) as amount, sum(spend) as spend,
        sum(spend) filter (weight_source = 'unknown') as unweighed_spend
    from {{ ref('mart_nutrition') }}
    where dozen_group is not null
    group by all

    union all

    select
        year_month, channel, 'pnns', pnns_group, sum(pnns_servings), sum(spend),
        sum(spend) filter (weight_source = 'unknown')
    from {{ ref('mart_nutrition') }}
    where pnns_group is not null
    group by all

    union all

    select year_month, channel, system, target_key, amount, spend, unweighed_spend
    from (
        select
            year_month, channel, sum(spend) as spend,
            sum(spend) filter (weight_source = 'unknown') as unweighed_spend,
            sum(fibre) as fibre, sum(salt) as salt,
            sum(saturated_fat) as saturated_fat, sum(sugars) as sugars
        from {{ ref('mart_nutrition') }}
        where is_nutritive
        group by all
    )
    cross join lateral (
        values
            ('pnns', 'fibre', fibre),
            ('pnns', 'salt', salt),
            ('eu_reference', 'saturated_fat', saturated_fat),
            ('eu_reference', 'sugars', sugars)
    ) as nutrients (system, target_key, amount)
),

channels as (
    select distinct channel from {{ ref('mart_nutrition') }}
)

select
    m.year_month,
    m.is_complete,
    m.days,
    c.channel,
    t.system,
    t.target_key,
    t.position,
    t.label_fr,
    t.direction,
    t.unit_fr,
    coalesce(a.amount, 0)                                       as amount,
    coalesce(a.spend, 0)                                        as spend,
    coalesce(a.unweighed_spend, 0)                              as unweighed_spend,
    coalesce(a.amount, 0) / m.days / settings.household_size    as per_person_per_day,
    t.target_per_day
from months m
cross join channels c
cross join {{ ref('dim_nutrition_targets') }} t
cross join {{ ref('dim_settings') }} settings
left join amounts a
    on a.year_month = m.year_month
    and a.channel = c.channel
    and a.system = t.system
    and a.target_key = t.target_key
where t.is_measurable
