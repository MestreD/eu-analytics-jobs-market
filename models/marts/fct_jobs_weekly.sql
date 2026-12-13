-- new data jobs per week (by publish date), source and role family

with jobs as (

    select * from {{ ref('int_jobs_latest') }}

)

select
    date_trunc(published_date, isoweek) as week_start,
    source,
    role_family,
    count(*) as jobs,
    countif(is_open_to_spain) as jobs_open_to_spain,
    countif(is_senior) as senior_jobs,
    countif(has_description) as jobs_with_description,
    countif(salary_eur_annual is not null) as jobs_with_salary,
    approx_quantiles(salary_eur_annual, 2)[offset(1)] as median_salary_eur
from jobs
group by 1, 2, 3
