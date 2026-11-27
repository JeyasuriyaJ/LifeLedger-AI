create unique index documents_owner_hash on documents(owner_user_id,content_hash) where content_hash is not null;
create table extraction_jobs (
 id uuid primary key default gen_random_uuid(),owner_user_id uuid not null references users,document_id uuid not null,
 status text not null default 'queued', attempts int not null default 0, available_at timestamptz not null default now(),
 foreign key(document_id,owner_user_id) references documents(id,owner_user_id),created_at timestamptz not null default now()
);
create unique index one_active_job on extraction_jobs(document_id) where status in ('queued','processing');
create table ai_message_sources (
 message_id uuid not null,owner_user_id uuid not null references users,source_type text not null,source_id uuid not null,label text not null,
 foreign key(message_id,owner_user_id) references ai_messages(id,owner_user_id),primary key(message_id,source_type,source_id)
);

