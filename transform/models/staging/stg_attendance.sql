-- Raw daily rows, plus one flag every later model relies on: did the school mark?
-- DECISION (2026-12-23): 'logout_login' schools are NOT counted as marked, even though
-- EMIS reports student numbers for them (about 600-700 students a day), because their
-- marking did not go through properly. This makes the district % differ by about 0.1
-- from a % computed over EMIS's raw totals.
select
    attendance_date,
    udise,
    marked_status,
    marked_status in ('fully_marked', 'partially_marked') as has_marked,
    working_status,
    total_sections,
    working_sections,
    marked_sections,
    unmarked_sections,
    na_sections,
    students_total,
    students_present,
    students_absent,
    source_last_updated
from {{ source('raw', 'fact_attendance') }}
