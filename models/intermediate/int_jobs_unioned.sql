-- Himalayas and LinkedIn jobs in one table with the same columns,
-- plus the fields the marts need: role family, open to Spain and
-- salary converted to EUR per year.

with himalayas as (

    select
        job_day_id,
        job_id,
        source,
        load_date,
        job_title,
        company_name,
        array_to_string(location_restrictions, ', ') as location,
        -- Himalayas only lists remote jobs; an empty list means no country restriction
        true as is_remote,
        array_length(location_restrictions) = 0
            or 'Spain' in unnest(location_restrictions) as is_open_to_spain,
        array_to_string(seniority_levels, ', ') as seniority,
        employment_type,
        date(published_at) as published_date,
        array_to_string(matched_keywords, ', ') as search_terms,
        -- strip HTML tags (written as hex codes)
        regexp_replace(description_html, r'\x3c[^\x3e]*\x3e', ' ') as description_text,
        salary_min,
        salary_max,
        salary_currency,
        salary_period,
        job_url
    from {{ ref('stg_himalayas__jobs') }}

),

linkedin as (

    select
        job_day_id,
        job_id,
        source,
        load_date,
        job_title,
        company_name,
        location,
        -- alert emails do not say reliably if a job is remote or open to Spain
        cast(null as bool) as is_remote,
        cast(null as bool) as is_open_to_spain,
        cast(null as string) as seniority,
        cast(null as string) as employment_type,
        first_seen_date as published_date,
        alert_name as search_terms,
        description as description_text,
        cast(null as numeric) as salary_min,
        cast(null as numeric) as salary_max,
        cast(null as string) as salary_currency,
        cast(null as string) as salary_period,
        job_url
    from {{ ref('stg_linkedin__jobs') }}

),

unioned as (

    select * from himalayas
    union all
    select * from linkedin

),

role_families as (

    select
        unioned.job_day_id,
        patterns.role_family
    from unioned
    inner join {{ ref('role_family_patterns') }} as patterns
        on regexp_contains(
            lower(unioned.job_title),
            concat(r'(^|[^a-z0-9])', patterns.pattern)
        )
    qualify row_number() over (partition by unioned.job_day_id order by patterns.priority) = 1

),

salaries as (

    select
        unioned.job_day_id,
        -- midpoint of the published range, converted to EUR and to a full year
        coalesce((unioned.salary_min + unioned.salary_max) / 2, unioned.salary_min, unioned.salary_max)
            * rates.eur_per_unit
            * case unioned.salary_period
                when 'annual' then 1
                when 'monthly' then 12
                when 'weekly' then 52
                when 'daily' then 220
                when 'hourly' then 1760
            end as salary_eur_annual_raw
    from unioned
    left join {{ ref('exchange_rates') }} as rates
        on unioned.salary_currency = rates.currency

)

select
    unioned.*,
    coalesce(role_families.role_family, 'other') as role_family,
    trim(coalesce(unioned.description_text, '')) != '' as has_description,
    regexp_contains(lower(unioned.job_title), r'(^|[^a-z])(senior|sr|lead|principal|staff)([^a-z]|$)')
        or regexp_contains(lower(coalesce(unioned.seniority, '')), r'senior|director|executive|manager')
        as is_senior,
    round(salaries.salary_eur_annual_raw, 0) as salary_eur_annual_raw,
    -- keep only believable yearly salaries; the rest are typos or wrong periods
    case
        when salaries.salary_eur_annual_raw between 15000 and 400000
            then round(salaries.salary_eur_annual_raw, 0)
    end as salary_eur_annual
from unioned
left join role_families using (job_day_id)
left join salaries using (job_day_id)
