-- One row per block per working day.
select
    attendance_date,
    district,
    block,
    {{ attendance_summary() }}
from {{ ref('school_daily') }}
where is_working_day
group by attendance_date, district, block
