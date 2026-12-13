-- One row per job, load day and requirement found in its description.
-- Only jobs with a description can be read.

with jobs as (

    select
        job_day_id,
        job_id,
        source,
        load_date,
        role_family,
        is_open_to_spain,
        lower(description_text) as description_lower
    from {{ ref('int_jobs_unioned') }}
    where has_description

),

requirements as (

    select * from {{ ref('requirements') }}

)

-- several patterns can map to the same requirement (Looker, lookml): count it once
select distinct
    jobs.job_day_id,
    jobs.job_id,
    jobs.source,
    jobs.load_date,
    jobs.role_family,
    jobs.is_open_to_spain,
    requirements.requirement,
    requirements.requirement_group,
    requirements.in_job_filter
from jobs
inner join requirements
    on regexp_contains(
        jobs.description_lower,
        concat(r'(^|[^a-z0-9])', requirements.pattern)
    )
