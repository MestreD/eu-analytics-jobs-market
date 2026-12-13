-- One row per job and source: the most recent load day in which it was seen.
-- Jobs are loaded again every day while they stay online; the marts count
-- each job once, in the week it was published, and drop non-data roles.

select *
from {{ ref('int_jobs_unioned') }}
where role_family != 'other'
qualify row_number() over (partition by source, job_id order by load_date desc) = 1
