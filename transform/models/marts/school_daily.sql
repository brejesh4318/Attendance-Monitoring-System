-- One row per school per day, with school details and attendance %.
-- DEFINITION: attendance_pct = present / students in marked sections, only for schools that
-- fully or partially marked. Unmarked, closed and logout schools get NULL (not 0), so they
-- never pull an average down.
select
    a.attendance_date,
    d.is_working_day,
    s.udise,
    s.school_name,
    s.district,
    s.education_district,
    s.block,
    s.school_type,
    s.category,
    s.management,
    a.marked_status,
    a.has_marked,
    a.students_total,
    a.students_present,
    a.students_absent,
    case
        when a.has_marked and a.students_total > 0
            then round(100.0 * a.students_present / a.students_total, 1)
    end as attendance_pct,
    a.total_sections,
    a.marked_sections,
    a.unmarked_sections,
    a.na_sections
from {{ ref('stg_attendance') }} as a
inner join {{ ref('stg_school') }} as s on s.udise = a.udise
inner join {{ ref('working_days') }} as d on d.attendance_date = a.attendance_date
