create table reminders (
 id uuid primary key default gen_random_uuid(), owner_user_id uuid not null references users,
 source_type text not null,
 bill_id uuid, foreign key (bill_id,owner_user_id) references bills(id,owner_user_id),
 subscription_id uuid, foreign key (subscription_id,owner_user_id) references subscriptions(id,owner_user_id),
 insurance_policy_id uuid, foreign key (insurance_policy_id,owner_user_id) references insurance_policies(id,owner_user_id),
 loan_installment_id uuid, foreign key (loan_installment_id,owner_user_id) references loan_installments(id,owner_user_id),
 warranty_id uuid, foreign key (warranty_id,owner_user_id) references warranties(id,owner_user_id),
 maintenance_id uuid, foreign key (maintenance_id,owner_user_id) references maintenance_records(id,owner_user_id),
 budget_id uuid, foreign key (budget_id,owner_user_id) references budgets(id,owner_user_id),
 source_id uuid generated always as (coalesce(bill_id,subscription_id,insurance_policy_id,loan_installment_id,warranty_id,maintenance_id,budget_id)) stored,
 check(num_nonnulls(bill_id,subscription_id,insurance_policy_id,loan_installment_id,warranty_id,maintenance_id,budget_id)=1),
 check(case source_type when 'bill' then bill_id is not null when 'subscription' then subscription_id is not null when 'insurance_policy' then insurance_policy_id is not null when 'loan_installment' then loan_installment_id is not null when 'warranty' then warranty_id is not null when 'maintenance' then maintenance_id is not null when 'budget' then budget_id is not null else false end),
 scheduled_at timestamptz not null, channel text not null check(channel in ('in_app','email')),
 status text not null default 'scheduled',enabled boolean not null default true,
 created_at timestamptz not null default now(),updated_at timestamptz not null default now(),
 unique(owner_user_id,source_type,source_id,scheduled_at,channel),unique(id,owner_user_id)
);
create table notifications (
 id uuid primary key default gen_random_uuid(),owner_user_id uuid not null references users,reminder_id uuid not null,
 channel text not null,status text not null,read_at timestamptz,created_at timestamptz not null default now(),
 foreign key(reminder_id,owner_user_id) references reminders(id,owner_user_id),unique(reminder_id,channel)
);
create table notification_preferences(owner_user_id uuid primary key references users, preferences jsonb not null);
create index on reminders(scheduled_at) where status='scheduled' and enabled;
create index on notifications(owner_user_id,created_at);

