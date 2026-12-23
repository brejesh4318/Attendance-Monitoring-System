-- One row per school: how many working days in a row it has failed to mark attendance,
-- counting back from the latest working day. Days the school was closed (not_applicable)
-- neither count nor break the streak; holidays are skipped entirely.
with latest as (
    select max(attendance_date) as latest_working_day
    from {{ ref('working_days') }}
    where is_working_day
),

last_marked as (
    select udise, max(attendance_date) as last_marked_date
    from {{ ref('school_daily') }}
    where is_working_day and has_marked
    group by udise
)

select
    s.udise,
    s.school_name,
    s.block,
    latest.latest_working_day,
    lm.last_marked_date,
    (
        select count(*)
        from {{ ref('school_daily') }} as x
        where
            x.udise = s.udise
            and x.is_working_day
            and x.marked_status in ('unmarked', 'logout_login')
            and (lm.last_marked_date is null or x.attendance_date > lm.last_marked_date)
    ) as unmarked_streak_days
from {{ ref('stg_school') }} as s
cross join latest
left join last_marked as lm on lm.udise = s.udise
