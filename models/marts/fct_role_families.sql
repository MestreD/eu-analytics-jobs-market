-- One row per source and role family over the last 90 days of publications:
-- how many jobs, how much remote open to Spain, salaries and top requirements.
-- Answers: which kind of role fits, pays more or offers more remote work.

with jobs as (

    select * from {{ ref('int_jobs_latest') }}
    where published_date between date_sub(current_date(), interval 90 day) and current_date()

),

requirement_share as (

    select
        jobs.source,
        jobs.role_family,
        requirements.requirement,
        count(distinct jobs.job_id) as jobs_with_requirement
    from jobs
    inner join {{ ref('int_job_requirements') }} as requirements using (job_day_id)
    group by 1, 2, 3

),

top_requirements as (

    select
        source,
        role_family,
        string_agg(requirement, ', ' order by jobs_with_requirement desc limit 8) as top_requirements
    from requirement_share
    group by 1, 2

),

families as (

    select
        source,
        role_family,
        count(*) as jobs,
        countif(is_open_to_spain) as jobs_open_to_spain,
        round(safe_divide(countif(is_senior), count(*)), 3) as senior_share,
        countif(has_description) as jobs_with_description,
        countif(salary_eur_annual is not null) as jobs_with_salary,
        approx_quantiles(salary_eur_annual, 4)[offset(1)] as salary_p25_eur,
        approx_quantiles(salary_eur_annual, 4)[offset(2)] as salary_median_eur,
        approx_quantiles(salary_eur_annual, 4)[offset(3)] as salary_p75_eur
    from jobs
    group by 1, 2

)

select
    families.*,
    top_requirements.top_requirements
from families
left join top_requirements using (source, role_family)
