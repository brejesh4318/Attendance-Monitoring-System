-- Fails if the block rows of a day do not add up to that day's district row.
with blocks as (
    select
        attendance_date,
        district,
        sum(schools) as schools,
        sum(unmarked_schools) as unmarked_schools,
        sum(students_present) as students_present
    from {{ ref('block_daily') }}
    group by attendance_date, district
)

select b.*, d.schools as district_schools, d.students_present as district_present
from blocks as b
inner join {{ ref('district_daily') }} as d
    on d.attendance_date = b.attendance_date and d.district = b.district
where
    b.schools != d.schools
    or b.unmarked_schools != d.unmarked_schools
    or b.students_present != d.students_present
