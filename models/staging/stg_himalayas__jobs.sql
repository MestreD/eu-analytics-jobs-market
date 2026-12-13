-- One row per Himalayas job per load day.
-- The same job comes back in several keyword searches on the same day:
-- keep one row and collect the keywords that found it.

with source as (

    select * from {{ source('raw', 'himalayas_jobs') }}

),

keywords as (

    select
        json_value(raw_json, '$.guid') as job_id,
        load_date,
        array_agg(distinct search_keyword order by search_keyword) as matched_keywords
    from source
    group by 1, 2

),

deduplicated as (

    select *
    from source
    qualify row_number() over (
        partition by json_value(raw_json, '$.guid'), load_date
        order by search_keyword, page
    ) = 1

),

renamed as (

    select
        json_value(raw_json, '$.guid') as job_id,
        load_date,
        'himalayas' as source,

        json_value(raw_json, '$.title') as job_title,
        json_value(raw_json, '$.companyName') as company_name,
        json_value(raw_json, '$.companySlug') as company_slug,
        json_value(raw_json, '$.employmentType') as employment_type,
        json_value_array(raw_json, '$.seniority') as seniority_levels,

        -- empty list = no location restriction (open worldwide)
        json_value_array(raw_json, '$.locationRestrictions') as location_restrictions,
        json_value_array(raw_json, '$.timezoneRestrictions') as timezone_restrictions,
        json_value_array(raw_json, '$.categories') as categories,
        json_value_array(raw_json, '$.parentCategories') as parent_categories,

        -- salary as published: period (annual, monthly, hourly) and currency vary
        safe_cast(json_value(raw_json, '$.minSalary') as numeric) as salary_min,
        safe_cast(json_value(raw_json, '$.maxSalary') as numeric) as salary_max,
        json_value(raw_json, '$.currency') as salary_currency,
        json_value(raw_json, '$.salaryPeriod') as salary_period,

        json_value(raw_json, '$.excerpt') as excerpt,
        json_value(raw_json, '$.description') as description_html,
        json_value(raw_json, '$.applicationLink') as job_url,

        timestamp_seconds(safe_cast(json_value(raw_json, '$.pubDate') as int64)) as published_at,
        timestamp_seconds(safe_cast(json_value(raw_json, '$.expiryDate') as int64)) as expires_at,
        loaded_at

    from deduplicated

)

select
    concat(renamed.job_id, '|', cast(renamed.load_date as string)) as job_day_id,
    renamed.*,
    keywords.matched_keywords
from renamed
left join keywords using (job_id, load_date)
