alter table reminders
    add column delivery_attempts integer not null default 0 check (delivery_attempts >= 0),
    add column retry_not_before timestamptz;
