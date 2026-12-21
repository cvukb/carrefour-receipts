-- The nutrition benchmarks, each with its source, on a common per-day basis.
select
    system,
    target_key,
    position,
    label_fr,
    direction,
    target,
    period,
    target / case period when 'week' then 7 else 1 end as target_per_day,
    unit_fr,
    serving_fr,
    is_measurable,
    note_fr,
    source_url,
    topic_url
from {{ ref('seed_nutrition_targets') }}
