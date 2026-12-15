create table bills_documents (
    owner_user_id uuid not null references users,
    entity_id uuid not null,
    document_id uuid not null,
    primary key(entity_id, document_id),
    foreign key(entity_id, owner_user_id) references bills(id, owner_user_id),
    foreign key(document_id, owner_user_id) references documents(id, owner_user_id)
);

alter table notifications add column archived_at timestamptz;
