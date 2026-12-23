-- One row per district per working day.
select
    attendance_date,
    district,
    {{ attendance_summary() }}
from {{ ref('school_daily') }}
where is_working_day
group by attendance_date, district
