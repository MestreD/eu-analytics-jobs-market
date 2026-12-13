-- a job is loaded every day while it's online; keep the latest row
-- and drop non-data roles (Himalayas search matches the full text)

select *
from {{ ref('int_jobs_unioned') }}
where role_family != 'other'
qualify row_number() over (partition by source, job_id order by load_date desc) = 1
