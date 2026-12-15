alter table reminders add column occurrence_date date;
create unique index reminders_automatic_occurrence
    on reminders(owner_user_id,source_type,source_id,occurrence_date,channel)
    where occurrence_date is not null;
