create table users (
 id uuid primary key default gen_random_uuid(), email text not null unique, display_name text not null, password_hash text not null,
 timezone text not null default 'Asia/Kolkata', status text not null default 'active',
 created_at timestamptz not null default now(), updated_at timestamptz not null default now()
);
create table households (id uuid primary key default gen_random_uuid(), name text not null, created_by_user_id uuid not null references users);
create table auth_sessions (
 id uuid primary key default gen_random_uuid(), owner_user_id uuid not null references users, refresh_token_hash text unique not null,
 expires_at timestamptz not null, revoked_at timestamptz, replaced_by_session_id uuid references auth_sessions, created_at timestamptz default now(), last_used_at timestamptz default now()
);
create index on auth_sessions(owner_user_id,expires_at);
create table password_reset_tokens(id uuid primary key default gen_random_uuid(),owner_user_id uuid not null references users,token_hash text not null unique,expires_at timestamptz not null,consumed_at timestamptz,created_at timestamptz default now());
create domain positive_money as numeric(20,4) check(value>0);
create domain currency_code as varchar(3) check(value ~ '^[A-Z]{3}$');

create table categories (
 id uuid primary key default gen_random_uuid(), owner_user_id uuid  references users,
 household_id uuid references households check(household_id is null),
 name text not null, type text not null check(type='expense'), system boolean not null default false, active boolean not null default true, check(system=(owner_user_id is null)),
 created_at timestamptz not null default now(), updated_at timestamptz not null default now(), archived_at timestamptz,
 unique(id,owner_user_id)
);

create table payment_methods (
 id uuid primary key default gen_random_uuid(), owner_user_id uuid not null references users,
 household_id uuid references households check(household_id is null),
 name text not null, active boolean not null default true,
 created_at timestamptz not null default now(), updated_at timestamptz not null default now(), archived_at timestamptz,
 unique(id,owner_user_id)
);

create table expenses (
 id uuid primary key default gen_random_uuid(), owner_user_id uuid not null references users,
 household_id uuid references households check(household_id is null),
 amount positive_money not null,
 currency currency_code not null,
 expense_date date not null,
 category_id uuid not null references categories,
 payment_method_id uuid,
 merchant text,
 description text,
 tags text[] not null default '{}',
 location text,
 status text not null check(status in ('completed','pending','cancelled','refunded')),
 created_at timestamptz not null default now(), updated_at timestamptz not null default now(), archived_at timestamptz,
 unique(id,owner_user_id)
);

create table income_entries (
 id uuid primary key default gen_random_uuid(), owner_user_id uuid not null references users,
 household_id uuid references households check(household_id is null),
 amount positive_money not null,
 currency currency_code not null,
 income_date date not null,
 source text not null,
 description text,
 created_at timestamptz not null default now(), updated_at timestamptz not null default now(), archived_at timestamptz,
 unique(id,owner_user_id)
);

create table budgets (
 id uuid primary key default gen_random_uuid(), owner_user_id uuid not null references users,
 household_id uuid references households check(household_id is null),
 period_start date not null,
 period_end date not null,
 category_id uuid references categories,
 amount positive_money not null,
 currency currency_code not null,check(period_end>period_start),
 created_at timestamptz not null default now(), updated_at timestamptz not null default now(), archived_at timestamptz,
 unique(id,owner_user_id)
);

create table bills (
 id uuid primary key default gen_random_uuid(), owner_user_id uuid not null references users,
 household_id uuid references households check(household_id is null),
 provider text not null,
 account_label text,
 amount positive_money not null,
 currency currency_code not null,
 next_due_date date,
 recurrence jsonb,
 active boolean not null default true,
 created_at timestamptz not null default now(), updated_at timestamptz not null default now(), archived_at timestamptz,
 unique(id,owner_user_id)
);

create table subscriptions (
 id uuid primary key default gen_random_uuid(), owner_user_id uuid not null references users,
 household_id uuid references households check(household_id is null),
 provider text not null,
 plan text,
 billing_cycle text not null,
 currency currency_code not null,
 next_renewal_date date not null,
 status text not null default 'active' check(status in ('active','trial','paused','cancelled')),
 cancel_on date,
 created_at timestamptz not null default now(), updated_at timestamptz not null default now(), archived_at timestamptz,
 unique(id,owner_user_id)
);

create table subscription_prices (
 id uuid primary key default gen_random_uuid(), owner_user_id uuid not null references users,
 household_id uuid references households check(household_id is null),
 subscription_id uuid not null,
 amount positive_money not null,
 currency currency_code not null,
 effective_from date not null,
 effective_to date,check(effective_to is null or effective_to>effective_from),unique(subscription_id,effective_from),
 created_at timestamptz not null default now(), updated_at timestamptz not null default now(), archived_at timestamptz,
 unique(id,owner_user_id)
);

create table assets (
 id uuid primary key default gen_random_uuid(), owner_user_id uuid not null references users,
 household_id uuid references households check(household_id is null),
 name text not null,
 category text not null,
 purchase_date date,
 purchase_amount positive_money,
 purchase_currency currency_code,
 identifier text,
 location text,check((purchase_amount is null)=(purchase_currency is null)),
 created_at timestamptz not null default now(), updated_at timestamptz not null default now(), archived_at timestamptz,
 unique(id,owner_user_id)
);

create table warranties (
 id uuid primary key default gen_random_uuid(), owner_user_id uuid not null references users,
 household_id uuid references households check(household_id is null),
 asset_id uuid not null,
 provider text not null,
 coverage text,
 start_date date not null,
 end_date date,check(end_date>=start_date),
 created_at timestamptz not null default now(), updated_at timestamptz not null default now(), archived_at timestamptz,
 unique(id,owner_user_id)
);

create table maintenance_records (
 id uuid primary key default gen_random_uuid(), owner_user_id uuid not null references users,
 household_id uuid references households check(household_id is null),
 asset_id uuid,
 maintenance_date date not null,
 status text not null check(status in ('scheduled','completed','cancelled')),
 cost positive_money,
 currency currency_code,
 provider text,
 notes text,check((cost is null)=(currency is null)),
 created_at timestamptz not null default now(), updated_at timestamptz not null default now(), archived_at timestamptz,
 unique(id,owner_user_id)
);

create table insurance_policies (
 id uuid primary key default gen_random_uuid(), owner_user_id uuid not null references users,
 household_id uuid references households check(household_id is null),
 insurer text not null,
 policy_number text,
 category text not null,
 coverage jsonb,
 insured_parties text[] default '{}',
 start_date date not null,
 end_date date,
 status text not null default 'active',
 premium_schedule jsonb,check(end_date>=start_date),
 created_at timestamptz not null default now(), updated_at timestamptz not null default now(), archived_at timestamptz,
 unique(id,owner_user_id)
);

create table loans (
 id uuid primary key default gen_random_uuid(), owner_user_id uuid not null references users,
 household_id uuid references households check(household_id is null),
 lender text not null,
 principal positive_money not null,
 currency currency_code not null,
 interest_rate numeric(9,6) check(interest_rate>=0),
 start_date date not null,
 end_date date,
 payment_frequency text not null,
 status text not null default 'active',check(end_date>=start_date),
 created_at timestamptz not null default now(), updated_at timestamptz not null default now(), archived_at timestamptz,
 unique(id,owner_user_id)
);

create table loan_installments (
 id uuid primary key default gen_random_uuid(), owner_user_id uuid not null references users,
 household_id uuid references households check(household_id is null),
 loan_id uuid not null,
 sequence_number int not null,
 due_date date not null,
 principal_due numeric(20,4) not null check(principal_due>=0),
 interest_due numeric(20,4) not null check(interest_due>=0),
 currency currency_code not null,
 status text not null default 'upcoming',unique(loan_id,sequence_number),
 created_at timestamptz not null default now(), updated_at timestamptz not null default now(), archived_at timestamptz,
 unique(id,owner_user_id)
);

create table obligations (
 id uuid primary key default gen_random_uuid(), owner_user_id uuid not null references users,
 household_id uuid references households check(household_id is null),
 due_date date not null,
 amount_due positive_money not null,
 currency currency_code not null,
 status text not null default 'upcoming' check(status in ('upcoming','overdue','partially_paid','paid','cancelled')),
 source_type text not null,
 bill_id uuid,
 subscription_id uuid,
 insurance_policy_id uuid,
 loan_installment_id uuid,
 recurrence_key date not null,check(num_nonnulls(bill_id,subscription_id,insurance_policy_id,loan_installment_id)=1),
 check(case source_type when 'bill' then bill_id is not null when 'subscription' then subscription_id is not null when 'insurance_policy' then insurance_policy_id is not null when 'loan_installment' then loan_installment_id is not null else false end),
 created_at timestamptz not null default now(), updated_at timestamptz not null default now(), archived_at timestamptz,
 unique(id,owner_user_id)
);

create table payments (
 id uuid primary key default gen_random_uuid(), owner_user_id uuid not null references users,
 household_id uuid references households check(household_id is null),
 amount positive_money not null,
 currency currency_code not null,
 payment_date date not null,
 payment_method_id uuid,
 obligation_id uuid,
 expense_id uuid,
 maintenance_record_id uuid,
 idempotency_key text not null,unique(owner_user_id,idempotency_key),check(num_nonnulls(obligation_id,expense_id,maintenance_record_id)=1),
 created_at timestamptz not null default now(), updated_at timestamptz not null default now(), archived_at timestamptz,
 unique(id,owner_user_id)
);

create table documents (
 id uuid primary key default gen_random_uuid(), owner_user_id uuid not null references users,
 household_id uuid references households check(household_id is null),
 object_key text not null unique,
 file_name text not null,
 mime_type text not null,size_bytes bigint not null check(size_bytes>0),
 content_hash text,
 status text not null default 'pending_upload',
 created_at timestamptz not null default now(), updated_at timestamptz not null default now(), archived_at timestamptz,
 unique(id,owner_user_id)
);

create table document_extractions (
 id uuid primary key default gen_random_uuid(), owner_user_id uuid not null references users,
 household_id uuid references households check(household_id is null),
 document_id uuid not null,
 provider text not null,
 model text,
 version text,
 status text not null,
 result jsonb,
 corrections jsonb,
 confidence jsonb,
 error text,
 confirmed_at timestamptz,
 rejected_at timestamptz,
 created_at timestamptz not null default now(), updated_at timestamptz not null default now(), archived_at timestamptz,
 unique(id,owner_user_id)
);

create table ai_conversations (
 id uuid primary key default gen_random_uuid(), owner_user_id uuid not null references users,
 household_id uuid references households check(household_id is null),
 title text not null,
 created_at timestamptz not null default now(), updated_at timestamptz not null default now(), archived_at timestamptz,
 unique(id,owner_user_id)
);

create table ai_messages (
 id uuid primary key default gen_random_uuid(), owner_user_id uuid not null references users,
 household_id uuid references households check(household_id is null),
 conversation_id uuid not null,
 role text not null,
 content text not null,
 created_at timestamptz not null default now(), updated_at timestamptz not null default now(), archived_at timestamptz,
 unique(id,owner_user_id)
);

create table audit_logs (
 id uuid primary key default gen_random_uuid(), owner_user_id uuid not null references users,
 household_id uuid references households check(household_id is null),
 action text not null,
 entity_type text not null,
 entity_id uuid not null,
 change_metadata jsonb not null default '{}',
 request_id uuid not null,
 created_at timestamptz not null default now(), updated_at timestamptz not null default now(), archived_at timestamptz,
 unique(id,owner_user_id)
);
alter table expenses add foreign key (payment_method_id,owner_user_id) references payment_methods(id,owner_user_id);
create index on expenses(owner_user_id,payment_method_id);
alter table warranties add foreign key (asset_id,owner_user_id) references assets(id,owner_user_id);
create index on warranties(owner_user_id,asset_id);
alter table maintenance_records add foreign key (asset_id,owner_user_id) references assets(id,owner_user_id);
create index on maintenance_records(owner_user_id,asset_id);
alter table subscription_prices add foreign key (subscription_id,owner_user_id) references subscriptions(id,owner_user_id);
create index on subscription_prices(owner_user_id,subscription_id);
alter table loan_installments add foreign key (loan_id,owner_user_id) references loans(id,owner_user_id);
create index on loan_installments(owner_user_id,loan_id);
alter table obligations add foreign key (bill_id,owner_user_id) references bills(id,owner_user_id);
create index on obligations(owner_user_id,bill_id);
alter table obligations add foreign key (subscription_id,owner_user_id) references subscriptions(id,owner_user_id);
create index on obligations(owner_user_id,subscription_id);
alter table obligations add foreign key (insurance_policy_id,owner_user_id) references insurance_policies(id,owner_user_id);
create index on obligations(owner_user_id,insurance_policy_id);
alter table obligations add foreign key (loan_installment_id,owner_user_id) references loan_installments(id,owner_user_id);
create index on obligations(owner_user_id,loan_installment_id);
alter table payments add foreign key (obligation_id,owner_user_id) references obligations(id,owner_user_id);
create index on payments(owner_user_id,obligation_id);
alter table payments add foreign key (expense_id,owner_user_id) references expenses(id,owner_user_id);
create index on payments(owner_user_id,expense_id);
alter table payments add foreign key (maintenance_record_id,owner_user_id) references maintenance_records(id,owner_user_id);
create index on payments(owner_user_id,maintenance_record_id);
alter table payments add foreign key (payment_method_id,owner_user_id) references payment_methods(id,owner_user_id);
create index on payments(owner_user_id,payment_method_id);
alter table document_extractions add foreign key (document_id,owner_user_id) references documents(id,owner_user_id);
create index on document_extractions(owner_user_id,document_id);
alter table ai_messages add foreign key (conversation_id,owner_user_id) references ai_conversations(id,owner_user_id);
create index on ai_messages(owner_user_id,conversation_id);
create unique index on obligations(bill_id,recurrence_key) where bill_id is not null;
create unique index on obligations(subscription_id,recurrence_key) where subscription_id is not null;
create unique index on obligations(insurance_policy_id,recurrence_key) where insurance_policy_id is not null;
create unique index on obligations(loan_installment_id) where loan_installment_id is not null;
create unique index on budgets(owner_user_id,period_start,period_end,category_id,currency) nulls not distinct where archived_at is null;
create unique index on categories(owner_user_id,lower(name)) nulls not distinct;
insert into categories(name,type,system) values ('Groceries','expense',true),('Housing','expense',true),('Transport','expense',true),('Health','expense',true),('Other','expense',true);
create index on obligations(owner_user_id,due_date);
create index on expenses(owner_user_id,expense_date);
create index on payments(owner_user_id,payment_date);
create index on income_entries(owner_user_id,income_date);
create function validate_category_owner() returns trigger language plpgsql as $$
begin
 if new.category_id is not null and not exists (select from categories where id=new.category_id and (system or owner_user_id=new.owner_user_id)) then
   raise foreign_key_violation using message='Category is unavailable';
 end if;
 return new;
end $$;
create trigger expense_category_owner before insert or update on expenses for each row execute function validate_category_owner();
create trigger budget_category_owner before insert or update on budgets for each row execute function validate_category_owner();

