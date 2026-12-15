alter table extraction_jobs add column last_error_code text;
update extraction_jobs set attempts=attempts+1 where status='complete';
create index extraction_jobs_document_history on extraction_jobs(owner_user_id,document_id,created_at desc,id desc);
