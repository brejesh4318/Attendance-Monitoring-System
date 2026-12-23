-- Fails if school_daily lost rows (e.g. a school missing from dim_school): it must have
-- exactly one row for every raw fact_attendance row.
select 'raw' as side, count(*) as n from {{ source('raw', 'fact_attendance') }}
except
select 'raw', count(*) from {{ ref('school_daily') }}
