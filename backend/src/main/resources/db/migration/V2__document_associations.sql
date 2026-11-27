create table expenses_documents (
    owner_user_id uuid not null references users,
    entity_id uuid not null,
    document_id uuid not null,
    primary key(entity_id,document_id),
    foreign key(entity_id,owner_user_id) references expenses(id,owner_user_id),
    foreign key(document_id,owner_user_id) references documents(id,owner_user_id)
);
create table warranties_documents (
    owner_user_id uuid not null references users,
    entity_id uuid not null,
    document_id uuid not null,
    primary key(entity_id,document_id),
    foreign key(entity_id,owner_user_id) references warranties(id,owner_user_id),
    foreign key(document_id,owner_user_id) references documents(id,owner_user_id)
);
create table maintenance_records_documents (
    owner_user_id uuid not null references users,
    entity_id uuid not null,
    document_id uuid not null,
    primary key(entity_id,document_id),
    foreign key(entity_id,owner_user_id) references maintenance_records(id,owner_user_id),
    foreign key(document_id,owner_user_id) references documents(id,owner_user_id)
);
