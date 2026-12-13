-- One row per LinkedIn job per load day (private data).
-- Ads come from LinkedIn job-alert emails; column names in the source
-- database are Spanish and are renamed to English here.

with source as (

    select * from {{ source('raw', 'linkedin_jobs') }}

),

renamed as (

    select
        json_value(raw_json, '$.job_id') as job_id,
        load_date,
        'linkedin' as source,

        json_value(raw_json, '$.titulo') as job_title,
        json_value(raw_json, '$.empresa') as company_name,
        json_value(raw_json, '$.ubicacion') as location,
        json_value(raw_json, '$.alerta') as alert_name,

        safe_cast(json_value(raw_json, '$.primera_vez') as date) as first_seen_date,
        safe_cast(json_value(raw_json, '$.ultima_vez') as date) as last_seen_date,

        -- where the full text was found: greenhouse, lever, 'web empresa'... or null
        json_value(raw_json, '$.fuente_texto') as description_source,
        json_value(raw_json, '$.descripcion') as description,
        json_value(raw_json, '$.url_original') as company_job_url,
        concat('https://www.linkedin.com/jobs/view/', json_value(raw_json, '$.job_id'), '/') as job_url,
        loaded_at

    from source
    -- a rerun on the same day replaces the partition, but be safe
    qualify row_number() over (
        partition by json_value(raw_json, '$.job_id'), load_date
        order by loaded_at desc
    ) = 1

)

select
    concat(job_id, '|', cast(load_date as string)) as job_day_id,
    *,
    trim(coalesce(description, '')) != '' as has_description
from renamed
