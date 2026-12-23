-- name: ten_seconds
-- One row per run and ten seconds: the mean of every sensor and how much it moved inside the ten seconds.
with numbered as (
    select *, row_number() over (partition by run order by clock) - 1 as second
    from readings
)
select
    run,
    cast(second // {step} as integer) as tick,
    min(clock) as clock,
    cast(case when bool_or(label = '2') then 2
              when bool_or(label = '1') then 1
              when bool_or(label = '3') then 3
              else 0 end as tinyint) as label,
    {columns}
from numbered
group by run, second // {step}
order by run, tick;

-- name: run_list
-- One row per run with its length and how much of it an expert marked.
select
    run,
    split_part(run, '/', 1) as mixture,
    split_part(run, '/', 1) || '/' || split_part(run, '/', 2) as operating_point,
    case when run like '%train_normal%' then 'normal' else 'fault' end as kind,
    count(*) as seconds,
    count(*) filter (label = '2') as fault_seconds
from readings
group by run
order by run;

-- name: checks
-- Every line must be zero before the data is used.
select 'seconds without a label' as problem, count(*) as rows_found from readings where label is null
union all
select 'repeated seconds', count(*) from (select run, clock from readings group by run, clock having count(*) > 1)
union all
select 'empty top pressure', count(*) from readings where PY23 is null
union all
select 'normal runs with a marked fault', count(distinct run) from readings where run like '%train_normal%' and label <> '0';
