package app.lifeledger;

import com.fasterxml.jackson.databind.*;
import java.time.*;
import java.util.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Transactional;
import static app.lifeledger.Api.*;

@Component
class Schedule {
    final JdbcTemplate db;
    final ObjectMapper json;
    Schedule(JdbcTemplate db,ObjectMapper json){this.db=db;this.json=json;}
    static void validate(JsonNode r,String kind){
        if(!r.isObject()||!Set.of("weekly","monthly","yearly","custom").contains(r.path("frequency").asText())||!r.path("interval").isInt()||r.path("interval").intValue()<1||r.path("interval").intValue()>1000||!ZoneId.getAvailableZoneIds().contains(r.path("timeZone").asText()))throw invalid("Invalid recurrence frequency, interval, or timezone.");
        var keys=new HashSet<>(Set.of("frequency","interval","timeZone"));
        if(kind.equals("recurrence")){
            String frequency=r.path("frequency").asText();
            if(Set.of("monthly","yearly").contains(frequency))keys.add("dayOfMonth");
            if(frequency.equals("yearly"))keys.add("monthOfYear");
            if(r.path("frequency").asText().equals("custom"))throw invalid("Custom bill recurrence is awaiting a defined schedule rule.");
            if(r.has("dayOfMonth")&&(!r.get("dayOfMonth").isInt()||r.get("dayOfMonth").intValue()<1||r.get("dayOfMonth").intValue()>31))throw invalid("Invalid day of month.");
            if(r.has("monthOfYear")&&(!r.get("monthOfYear").isInt()||r.get("monthOfYear").intValue()<1||r.get("monthOfYear").intValue()>12))throw invalid("Invalid month.");
        }else{
            // Insurance custom intervals are expressed in calendar days (API section 13).
            keys.addAll(List.of("amount","currency","nextDueDate"));
            for(String k:List.of("amount","currency","nextDueDate"))if(!r.hasNonNull(k))throw invalid("Missing premium "+k);else Catalog.INSURANCE.value(k,r.get(k));
        }
        r.fieldNames().forEachRemaining(k->{if(!keys.contains(k))throw invalid("Unsupported schedule field.");});
    }
    static LocalDate next(LocalDate date,JsonNode r){
        int n=r.path("interval").intValue();
        LocalDate next=switch(r.path("frequency").asText()){
            case "weekly"->date.plusWeeks(n);case "monthly"->date.plusMonths(n);case "yearly"->date.plusYears(n).withMonth(r.path("monthOfYear").asInt(date.getMonthValue()));default->date.plusDays(n);
        };
        if(Set.of("monthly","yearly").contains(r.path("frequency").asText()))next=next.withDayOfMonth(Math.min(r.path("dayOfMonth").asInt(date.getDayOfMonth()),next.lengthOfMonth()));
        return next;
    }
    @Scheduled(fixedDelayString="${SCHEDULE_INTERVAL_MS:3000}") @Transactional
    public void generate(){
        // One-time sources keep their due date. A stable occurrence key makes repeated scans safe.
        db.update("""
            insert into obligations(owner_user_id,bill_id,source_type,due_date,recurrence_key,amount_due,currency)
            select owner_user_id,id,'bill',next_due_date,next_due_date,amount,currency from bills b
            where active and archived_at is null and recurrence is null and next_due_date is not null
                and not exists(select from obligations o where o.bill_id=b.id and o.owner_user_id=b.owner_user_id)
            for update of b skip locked on conflict do nothing
            """);
        var bills=db.queryForList("""
            select b.*,timezone from bills b join users u on u.id=b.owner_user_id
            where active and archived_at is null and recurrence is not null and next_due_date <= (now() at time zone (recurrence->>'timeZone'))::date+30
            order by next_due_date limit 100 for update of b skip locked
            """);
        for(var b:bills){
            JsonNode rule=parse(b.get("recurrence"));LocalDate due=((java.sql.Date)b.get("next_due_date")).toLocalDate();
            insert("bill",b,due,b.get("amount"),b.get("currency"));
            db.update("update bills set next_due_date=?,updated_at=now() where id=?",next(due,rule),b.get("id"));
        }
        db.update("""
            insert into obligations(owner_user_id,loan_installment_id,source_type,due_date,recurrence_key,amount_due,currency)
            select i.owner_user_id,i.id,'loan_installment',i.due_date,i.due_date,i.principal_due+i.interest_due,i.currency
            from loan_installments i join loans l on l.id=i.loan_id where l.archived_at is null and i.archived_at is null and i.principal_due+i.interest_due>0
            on conflict do nothing
            """);
        var policies=db.queryForList("""
            select * from insurance_policies where status='active' and archived_at is null and premium_schedule is not null
            and (premium_schedule->>'nextDueDate')::date <= (now() at time zone (premium_schedule->>'timeZone'))::date + 30
            and (end_date is null or (premium_schedule->>'nextDueDate')::date<=end_date) limit 100 for update skip locked
            """);
        for(var p:policies){
            var rule=(com.fasterxml.jackson.databind.node.ObjectNode)parse(p.get("premium_schedule"));LocalDate due=LocalDate.parse(rule.path("nextDueDate").asText());
            insert("insurance_policy",p,due,new java.math.BigDecimal(rule.path("amount").asText()),rule.path("currency").asText());
            rule.put("nextDueDate",next(due,rule).toString());db.update("update insurance_policies set premium_schedule=?::jsonb where id=?",rule.toString(),p.get("id"));
        }
        var subs=db.queryForList("""
            select s.*,p.amount,p.currency as price_currency from subscriptions s join users u on u.id=s.owner_user_id
            join subscription_prices p on p.subscription_id=s.id and p.effective_from<=s.next_renewal_date and (p.effective_to is null or p.effective_to>s.next_renewal_date)
            where s.status in ('active','trial') and s.archived_at is null and s.next_renewal_date<=(now() at time zone u.timezone)::date+30
            and (s.cancel_on is null or s.next_renewal_date<s.cancel_on) and s.billing_cycle in ('weekly','monthly','yearly')
            limit 100 for update of s skip locked
            """);
        for(var s:subs){
            LocalDate due=((java.sql.Date)s.get("next_renewal_date")).toLocalDate();insert("subscription",s,due,s.get("amount"),s.get("price_currency"));
            var r=json.createObjectNode().put("frequency",s.get("billing_cycle").toString()).put("interval",1);
            db.update("update subscriptions set next_renewal_date=?,updated_at=now() where id=?",next(due,r),s.get("id"));
        }
        db.update("update subscriptions s set status='cancelled' from users u where u.id=s.owner_user_id and s.cancel_on<=(now() at time zone u.timezone)::date and s.status<>'cancelled'");
    }
    JsonNode parse(Object raw){try{return json.readTree(raw.toString());}catch(Exception e){throw new IllegalStateException(e);}}
    void insert(String type,Map<String,Object> source,LocalDate due,Object amount,Object currency){
        db.update("insert into obligations(owner_user_id,"+type+"_id,source_type,due_date,recurrence_key,amount_due,currency) values(?,?,?,?,?,?,?) on conflict do nothing",source.get("owner_user_id"),source.get("id"),type,due,due,amount,currency);
    }
}
