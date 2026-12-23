{#
  The columns every summary (block, district) shares, so the formula exists once.
  Use inside a SELECT over school_daily that has a GROUP BY.
#}
{% macro attendance_summary() %}
    count(*) as schools,
    sum(case when marked_status = 'fully_marked' then 1 else 0 end) as fully_marked_schools,
    sum(case when marked_status = 'partially_marked' then 1 else 0 end) as partially_marked_schools,
    sum(case when marked_status = 'unmarked' then 1 else 0 end) as unmarked_schools,
    sum(case when marked_status = 'logout_login' then 1 else 0 end) as logout_login_schools,
    sum(case when marked_status = 'not_applicable' then 1 else 0 end) as not_working_schools,
    sum(case when has_marked then students_total else 0 end) as students_in_marked_sections,
    sum(case when has_marked then students_present else 0 end) as students_present,
    round(
        100.0 * sum(case when has_marked then students_present else 0 end)
        / nullif(sum(case when has_marked then students_total else 0 end), 0),
        1
    ) as attendance_pct
{% endmacro %}
