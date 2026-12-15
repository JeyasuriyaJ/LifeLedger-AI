create table document_passages (
    owner_user_id uuid not null,
    extraction_id uuid not null,
    start_offset integer not null check (start_offset >= 0),
    excerpt text not null check (length(excerpt) between 1 and 640),
    search_terms tsvector generated always as (to_tsvector('english',excerpt)) stored,
    primary key (owner_user_id,extraction_id,start_offset),
    foreign key (extraction_id,owner_user_id) references document_extractions(id,owner_user_id)
);

create function reviewed_passages(result jsonb, corrections jsonb)
returns table(start_offset integer, excerpt text) language sql immutable as $$
    with reviewed as (
        select case when corrections is null or corrections='{}'::jsonb then result->>'text'
            else coalesce(corrections->>'text',corrections::text) end as body
    )
    select pos,substring(body from pos+1 for 640)
    from reviewed cross join lateral generate_series(0,greatest(0,length(body)-160-1),480) pos
    where length(body)>0
$$;

insert into document_passages(owner_user_id,extraction_id,start_offset,excerpt)
select e.owner_user_id,e.id,p.start_offset,p.excerpt
from document_extractions e cross join lateral reviewed_passages(e.result,e.corrections) p
where e.status='confirmed';

alter table ai_message_sources add column extraction_id uuid, add column start_offset integer,
    add check ((extraction_id is null)=(start_offset is null)),
    add foreign key (owner_user_id,extraction_id,start_offset)
        references document_passages(owner_user_id,extraction_id,start_offset);
