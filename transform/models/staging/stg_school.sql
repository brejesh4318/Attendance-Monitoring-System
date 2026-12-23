select
    udise,
    school_name,
    district,
    education_district,
    block,
    school_type,
    category,
    management,
    last_seen
from {{ source('raw', 'dim_school') }}
