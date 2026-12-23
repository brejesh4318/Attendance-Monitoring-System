-- Fails (returns rows) if a school appears twice on the same day.
select attendance_date, udise, count(*) as copies
from {{ ref('school_daily') }}
group by attendance_date, udise
having count(*) > 1
