-- DEFINITION: a day is a working day when at least one school in the district marked
-- attendance (fully or partially). Days where nobody marked (e.g. 2026-12-18, 2026-12-23)
-- are treated as holidays and excluded from averages and streaks.
select
    attendance_date,
    count(*) as schools_reported,
    sum(case when has_marked then 1 else 0 end) as schools_marked,
    sum(case when has_marked then 1 else 0 end) > 0 as is_working_day
from {{ ref('stg_attendance') }}
group by attendance_date
