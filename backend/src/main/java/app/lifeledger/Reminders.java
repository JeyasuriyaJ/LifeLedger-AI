package app.lifeledger;

import java.util.*;
import java.time.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.mail.SimpleMailMessage;
import org.springframework.mail.MailException;
import org.springframework.mail.MailSendException;
import org.eclipse.angus.mail.smtp.SMTPSendFailedException;
import org.springframework.mail.javamail.JavaMailSender;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;
import org.springframework.http.*;
import com.fasterxml.jackson.databind.*;
import com.fasterxml.jackson.databind.node.ObjectNode;
import static app.lifeledger.Api.*;

@RestController
@RequestMapping("/api/v1")
class Reminders {
    static final Map<String,Catalog> SOURCES=Map.of("bill",Catalog.BILLS,"subscription",Catalog.SUBSCRIPTIONS,"loan_installment",Catalog.INSTALLMENTS,"insurance_policy",Catalog.INSURANCE,"warranty",Catalog.WARRANTIES,"maintenance",Catalog.MAINTENANCE,"budget",Catalog.BUDGETS);
    static final String COLUMNS="id,source_type as \"sourceType\",source_id as \"sourceId\",scheduled_at as \"scheduledAt\",status,channel,enabled,created_at as \"createdAt\",updated_at as \"updatedAt\"";
    final JdbcTemplate db;final Records records;final ObjectMapper json;final ObjectProvider<JavaMailSender> mail;
    @Value("${SMTP_HOST:}") String smtp;@Value("${SMTP_FROM:}") String sender;
    @Value("${REMINDER_LEAD_DAYS:-1}") int leadDays;
    @Value("${REMINDER_EMAIL_RETRY_SECONDS:60}") int retrySeconds;
    private static final int MAX_EMAIL_ATTEMPTS=3;
    static final String EVENTS="""
        select o.owner_user_id,coalesce(o.bill_id,o.subscription_id,o.insurance_policy_id,o.loan_installment_id) as source_id,
            o.due_date as event_date from obligations o
        where o.source_type=? and o.archived_at is null and o.status in ('upcoming','partially_paid','overdue')
        """;
    static final Map<String,String> DATE_EVENTS=Map.of(
        "warranty","select w.owner_user_id,w.id as source_id,w.end_date as event_date from warranties w join assets a on a.id=w.asset_id and a.owner_user_id=w.owner_user_id where w.archived_at is null and a.archived_at is null",
        "maintenance","select owner_user_id,id as source_id,maintenance_date as event_date from maintenance_records where archived_at is null and status='scheduled'",
        "budget","select owner_user_id,id as source_id,period_end as event_date from budgets where archived_at is null"
    );
    Reminders(JdbcTemplate db,Records records,ObjectMapper json,ObjectProvider<JavaMailSender> mail){this.db=db;this.records=records;this.json=json;this.mail=mail;}
    record Create(String sourceType,UUID sourceId,Instant scheduledAt,String channel){}
    record Edit(Instant scheduledAt,Boolean enabled){}
    static String prefKey(String type){return switch(type){case "insurance_policy"->"insurancePremium";case "loan_installment"->"loanInstallment";default->type;};}
    ObjectNode preferences(UUID user){
        var rows=db.queryForList("select preferences::text from notification_preferences where owner_user_id=?",String.class,user);
        if(!rows.isEmpty()){try{return (ObjectNode)json.readTree(rows.getFirst());}catch(Exception e){throw new IllegalStateException(e);}}
        var result=json.createObjectNode();var channels=result.putObject("channels");channels.put("inApp",true).put("email",false);
        var types=result.putObject("byReminderType");for(String k:SOURCES.keySet())types.set(prefKey(k),channels.deepCopy());return result;
    }
    @GetMapping("/notification-preferences") Object prefs(){return data(preferences(owner()));}
    @PatchMapping("/notification-preferences") @Transactional Object prefs(@RequestBody ObjectNode input){
        db.queryForObject("select id from users where id=? for update",UUID.class,owner());
        var result=preferences(owner());merge(result,input);
        db.update("insert into notification_preferences values(?,?::jsonb) on conflict(owner_user_id) do update set preferences=excluded.preferences",owner(),result.toString());return data(result);
    }
    void merge(ObjectNode dest,ObjectNode input){
        input.fields().forEachRemaining(e->{String k=e.getKey();JsonNode v=e.getValue();if(!dest.has(k))throw invalid("Invalid preference.");
            if(dest.get(k).isObject()&&v.isObject())merge((ObjectNode)dest.get(k),(ObjectNode)v);
            else if(dest.get(k).isBoolean()&&v.isBoolean()){if(k.equals("email")&&v.booleanValue()&&(smtp.isBlank()||sender.isBlank()))throw invalid("Email delivery is disabled.");dest.set(k,v);}
            else throw invalid("Invalid preference value.");
        });
    }
    @PostMapping("/reminders") @Transactional ResponseEntity<?> create(@RequestBody Create r){
        Catalog source=r.sourceType()==null?null:SOURCES.get(r.sourceType());if(source==null||r.sourceId()==null||r.scheduledAt()==null)throw invalid("Choose a source and scheduled time.");
        var row=records.get(source,owner(),r.sourceId(),true);if(row.get("archivedAt")!=null)throw invalid("Source is archived.");
        String ch=r.channel()==null?"in_app":r.channel();
        if(!Set.of("in_app","email").contains(ch)||ch.equals("email")&&(smtp.isBlank()||sender.isBlank()))throw invalid("Channel unavailable.");
        UUID id=db.queryForObject("insert into reminders(owner_user_id,source_type,"+r.sourceType()+"_id,scheduled_at,channel) values(?,?,?,?,?) on conflict(owner_user_id,source_type,source_id,scheduled_at,channel) do update set channel=excluded.channel returning id",UUID.class,owner(),r.sourceType(),r.sourceId(),java.sql.Timestamp.from(r.scheduledAt()),ch);
        return LedgerApi.created("reminders",get(id));
    }
    Map<String,Object> get(UUID id){var rows=db.queryForList("select "+COLUMNS+" from reminders where id=? and owner_user_id=?",id,owner());if(rows.isEmpty())throw missing();return rows.getFirst();}
    @GetMapping("/reminders/{id}") Object read(@PathVariable UUID id){return data(get(id));}
    @GetMapping("/reminders") Object list(@RequestParam(defaultValue="0") int page,@RequestParam(defaultValue="20") int size,@RequestParam(required=false) String status,@RequestParam(required=false) Instant scheduledFrom,@RequestParam(required=false) Instant scheduledTo,@RequestParam org.springframework.util.MultiValueMap<String,String> query){
        ListQuery.validate(query,page,size,"status","scheduledFrom","scheduledTo");
        String ordering=ListQuery.order(query.get("sort"),"scheduled_at asc","scheduledAt","status","createdAt");
        String where=" where owner_user_id=? and (cast(? as text) is null or status=?) and (cast(? as timestamptz) is null or scheduled_at>=?) and (cast(? as timestamptz) is null or scheduled_at<=?)";
        if(scheduledFrom!=null&&scheduledTo!=null&&scheduledFrom.isAfter(scheduledTo))
            throw ListQuery.malformed("The start of the reminder window must precede its end.");
        Object from=scheduledFrom==null?null:java.sql.Timestamp.from(scheduledFrom),to=scheduledTo==null?null:java.sql.Timestamp.from(scheduledTo);
        return Records.page(db.queryForList("select "+COLUMNS+" from reminders"+where+" order by "+ordering+" limit ? offset ?",owner(),status,status,from,from,to,to,size,(long)page*size),page,size,db.queryForObject("select count(*) from reminders"+where,Long.class,owner(),status,status,from,from,to,to));
    }
    @PatchMapping("/reminders/{id}") Object edit(@PathVariable UUID id,@RequestBody Edit e){
        var timestamp=e.scheduledAt()==null?null:java.sql.Timestamp.from(e.scheduledAt());
        if(db.update("""
            update reminders set scheduled_at=coalesce(?,scheduled_at),enabled=coalesce(?,enabled),updated_at=now(),
                retry_not_before=case when coalesce(?,scheduled_at)<>scheduled_at then null else retry_not_before end,
                delivery_attempts=case when coalesce(?,scheduled_at)<>scheduled_at then 0 else delivery_attempts end
            where owner_user_id=? and id=? and status='scheduled'
            """,timestamp,e.enabled(),timestamp,timestamp,owner(),id)==0){get(id);throw conflict("CONFLICT","Only scheduled reminders can be edited.");}return read(id);
    }
    @DeleteMapping("/reminders/{id}") @ResponseStatus(HttpStatus.NO_CONTENT) void cancel(@PathVariable UUID id){get(id);db.update("update reminders set enabled=false,status='cancelled',updated_at=now() where owner_user_id=? and id=? and status='scheduled'",owner(),id);}
    static final String NOTIFICATION_COLUMNS="id,reminder_id as \"reminderId\",channel,status,read_at as \"readAt\",archived_at as \"archivedAt\",created_at as \"createdAt\"";
    @GetMapping("/notifications") Object notifications(@RequestParam(defaultValue="0") int page,@RequestParam(defaultValue="20") int size,@RequestParam(required=false) Boolean unread,@RequestParam(required=false) String channel,@RequestParam(defaultValue="false") boolean archived,@RequestParam org.springframework.util.MultiValueMap<String,String> query){
        ListQuery.validate(query,page,size,"unread","channel","archived");
        String ordering=ListQuery.order(query.get("sort"),"created_at desc","createdAt","readAt","channel");

        String where=" where owner_user_id=? and (archived_at is not null)=? and (cast(? as boolean) is null or (read_at is null)=?) and (cast(? as text) is null or channel=?)";
        return Records.page(db.queryForList("select "+NOTIFICATION_COLUMNS+" from notifications"+where+" order by "+ordering+" limit ? offset ?",owner(),archived,unread,unread,channel,channel,size,(long)page*size),page,size,
            db.queryForObject("select count(*) from notifications"+where,Long.class,owner(),archived,unread,unread,channel,channel));
    }
    @GetMapping("/notifications/{id}") Object notification(@PathVariable UUID id){
        var rows=db.queryForList("select "+NOTIFICATION_COLUMNS+" from notifications where id=? and owner_user_id=?",id,owner());
        if(rows.isEmpty())throw missing();
        return data(rows.getFirst());
    }
    @PatchMapping("/notifications/{id}/read") Object mark(@PathVariable UUID id){
        var rows=db.queryForList("update notifications set read_at=coalesce(read_at,now()) where id=? and owner_user_id=? returning "+NOTIFICATION_COLUMNS,id,owner());
        if(rows.isEmpty())throw missing();
        return data(rows.getFirst());
    }
    @PostMapping("/notifications/{id}/archive") Object archive(@PathVariable UUID id){
        var rows=db.queryForList("update notifications set archived_at=coalesce(archived_at,now()) where id=? and owner_user_id=? returning "+NOTIFICATION_COLUMNS,id,owner());
        if(rows.isEmpty())throw missing();
        return data(rows.getFirst());
    }
    @PostMapping("/notifications/read-all") @ResponseStatus(HttpStatus.NO_CONTENT) void markAll(){db.update("update notifications set read_at=now() where owner_user_id=? and channel='in_app' and archived_at is null and read_at is null",owner());}
    @Scheduled(fixedDelayString="${REMINDER_GENERATION_INTERVAL_MS:15000}") @Transactional
    public void generate(){
        if(leadDays<0||leadDays>30)return;
        for(String type:SOURCES.keySet()){
            String events=DATE_EVENTS.getOrDefault(type,EVENTS);
            var arguments=new ArrayList<Object>();
            arguments.add(type);
            arguments.add(leadDays);
            if(events.equals(EVENTS))arguments.add(type);
            arguments.add(leadDays);
            db.update("""
                insert into reminders(owner_user_id,source_type,%s_id,occurrence_date,scheduled_at,channel)
                select e.owner_user_id,?,e.source_id,e.event_date,
                    ((e.event_date-cast(? as integer)) + time '09:00') at time zone u.timezone,'in_app'
                from (%s) e join users u on u.id=e.owner_user_id
                where u.status='active' and e.event_date between (now() at time zone u.timezone)::date
                    and (now() at time zone u.timezone)::date+cast(? as integer)+1
                on conflict do nothing
                """.formatted(type,events),arguments.toArray());
        }
    }

    boolean occurrenceStillOpen(String type,UUID user,Object source,Object date){
        if(date==null)return true;
        String events=DATE_EVENTS.getOrDefault(type,EVENTS);
        var args=new ArrayList<Object>();
        if(events.equals(EVENTS))args.add(type);
        Collections.addAll(args,user,source,date);
        return Boolean.TRUE.equals(db.queryForObject("select exists(select from ("+events+") e where owner_user_id=? and source_id=? and event_date=?)",Boolean.class,args.toArray()));
    }
    @Scheduled(fixedDelayString="${REMINDER_DELIVERY_INTERVAL_MS:15000}") @Transactional public void send(){
        var due=db.queryForList("""
            select r.*,u.email,u.status as account_status from reminders r join users u on u.id=r.owner_user_id
            where r.status='scheduled' and r.enabled and r.scheduled_at<=now()
                and (r.retry_not_before is null or r.retry_not_before<=now())
            order by r.scheduled_at limit 50 for update of r skip locked
            """);
        for(var r:due){
            String type=r.get("source_type").toString(),channel=r.get("channel").toString(),status="delivered";
            UUID user=(UUID)r.get("owner_user_id");String pref=channel.equals("email")?"email":"inApp";
            var settings=preferences(user);Catalog src=SOURCES.get(type);
            boolean active=Boolean.TRUE.equals(db.queryForObject("select exists(select from "+src.table+" where owner_user_id=? and id=? and archived_at is null)",Boolean.class,user,r.get("source_id")));
            int attempts=((Number)r.get("delivery_attempts")).intValue();
            if(!"active".equals(r.get("account_status"))||!active||!occurrenceStillOpen(type,user,r.get("source_id"),r.get("occurrence_date"))||!settings.path("channels").path(pref).asBoolean()||!settings.path("byReminderType").path(prefKey(type)).path(pref).asBoolean())status="cancelled";
            else if(channel.equals("email")){
                if(smtp.isBlank()||sender.isBlank())status="disabled";
                else{
                    attempts++;
                    try{var m=new SimpleMailMessage();m.setFrom(sender);m.setTo(r.get("email").toString());m.setSubject("LifeLedger reminder");m.setText("You have a scheduled "+type.replace('_',' ')+" reminder. Sign in to review it.");mail.getObject().send(m);}
                    catch(MailException failure){
                        if(attempts<MAX_EMAIL_ATTEMPTS&&explicitTemporaryRejection(failure)){
                            int delay=Math.clamp(retrySeconds,1,3600)*attempts;
                            db.update("update reminders set delivery_attempts=?,retry_not_before=now()+?*interval '1 second',updated_at=now() where id=?",attempts,delay,r.get("id"));
                            continue;
                        }
                        status="failed";
                    }
                }
            }
            if(!status.equals("cancelled"))db.update("insert into notifications(owner_user_id,reminder_id,channel,status) values(?,?,?,?) on conflict do nothing",user,r.get("id"),channel,status);
            db.update("update reminders set status=?,delivery_attempts=?,retry_not_before=null,updated_at=now() where id=?",status,attempts,r.get("id"));
        }
    }

    private static boolean explicitTemporaryRejection(MailException failure){
        if(!(failure instanceof MailSendException send))return false;
        return Arrays.stream(send.getMessageExceptions()).anyMatch(error->
            error instanceof SMTPSendFailedException reply&&reply.getReturnCode()>=400&&reply.getReturnCode()<500);
    }
}
