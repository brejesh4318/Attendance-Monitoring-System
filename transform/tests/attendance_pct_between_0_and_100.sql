-- Fails if any attendance % is impossible, at any level.
select 'school_daily' as model, attendance_date, attendance_pct
from {{ ref('school_daily') }}
where attendance_pct < 0 or attendance_pct > 100
union all
select 'block_daily', attendance_date, attendance_pct
from {{ ref('block_daily') }}
where attendance_pct < 0 or attendance_pct > 100
union all
select 'district_daily', attendance_date, attendance_pct
from {{ ref('district_daily') }}
where attendance_pct < 0 or attendance_pct > 100
