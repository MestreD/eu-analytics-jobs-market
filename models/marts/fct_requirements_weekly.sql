-- How often each requirement appears in new data jobs, per publication
-- week, source and role family. Share is over jobs with a description.

with jobs as (

    select * from {{ ref('int_jobs_latest') }}
    where has_description

),

requirements as (

    select distinct job_day_id, requirement, requirement_group, in_job_filter
    from {{ ref('int_job_requirements') }}

),

jobs_per_group as (

    select
        date_trunc(published_date, isoweek) as week_start,
        source,
        role_family,
        count(*) as jobs_with_description
    from jobs
    group by 1, 2, 3

),

requirement_counts as (

    select
        date_trunc(jobs.published_date, isoweek) as week_start,
        jobs.source,
        jobs.role_family,
        requirements.requirement,
        requirements.requirement_group,
        requirements.in_job_filter,
        count(*) as jobs_with_requirement
    from jobs
    inner join requirements using (job_day_id)
    group by 1, 2, 3, 4, 5, 6

)

select
    requirement_counts.*,
    jobs_per_group.jobs_with_description,
    round(requirement_counts.jobs_with_requirement / jobs_per_group.jobs_with_description, 3)
        as share_of_jobs
from requirement_counts
inner join jobs_per_group using (week_start, source, role_family)
