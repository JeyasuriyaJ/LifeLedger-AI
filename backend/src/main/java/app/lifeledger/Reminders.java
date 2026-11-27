package app.lifeledger;

import java.util.*;
import java.time.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.mail.SimpleMailMessage;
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
    @GetMapping("/reminders") Object list(@RequestParam(defaultValue="0") int page,@RequestParam(defaultValue="20") int size,@RequestParam(required=false) String status,@RequestParam(required=false) Instant scheduledFrom,@RequestParam(required=false) Instant scheduledTo){
        if(page<0||size<1||size>100)throw invalid("Invalid page.");String where=" where owner_user_id=? and (cast(? as text) is null or status=?) and (cast(? as timestamptz) is null or scheduled_at>=?) and (cast(? as timestamptz) is null or scheduled_at<=?)";
        Object from=scheduledFrom==null?null:java.sql.Timestamp.from(scheduledFrom),to=scheduledTo==null?null:java.sql.Timestamp.from(scheduledTo);
        return Records.page(db.queryForList("select "+COLUMNS+" from reminders"+where+" order by scheduled_at,id limit ? offset ?",owner(),status,status,from,from,to,to,size,(long)page*size),page,size,db.queryForObject("select count(*) from reminders"+where,Long.class,owner(),status,status,from,from,to,to));
    }
    @PatchMapping("/reminders/{id}") Object edit(@PathVariable UUID id,@RequestBody Edit e){
        if(db.update("update reminders set scheduled_at=coalesce(?,scheduled_at),enabled=coalesce(?,enabled),updated_at=now() where owner_user_id=? and id=? and status='scheduled'",e.scheduledAt()==null?null:java.sql.Timestamp.from(e.scheduledAt()),e.enabled(),owner(),id)==0){get(id);throw conflict("CONFLICT","Only scheduled reminders can be edited.");}return read(id);
    }
    @DeleteMapping("/reminders/{id}") @ResponseStatus(HttpStatus.NO_CONTENT) void cancel(@PathVariable UUID id){get(id);db.update("update reminders set enabled=false,status='cancelled',updated_at=now() where owner_user_id=? and id=? and status='scheduled'",owner(),id);}
    @GetMapping("/notifications") Object notifications(@RequestParam(defaultValue="0") int page,@RequestParam(defaultValue="20") int size,@RequestParam(required=false) Boolean unread,@RequestParam(required=false) String channel){
        if(page<0||size<1||size>100)throw invalid("Invalid page.");String where=" where owner_user_id=? and (cast(? as boolean) is null or (read_at is null)=?) and (cast(? as text) is null or channel=?)";
        return Records.page(db.queryForList("select id,reminder_id as \"reminderId\",channel,status,read_at as \"readAt\",created_at as \"createdAt\" from notifications"+where+" order by created_at desc,id limit ? offset ?",owner(),unread,unread,channel,channel,size,(long)page*size),page,size,db.queryForObject("select count(*) from notifications"+where,Long.class,owner(),unread,unread,channel,channel));
    }
    @PatchMapping("/notifications/{id}/read") Object mark(@PathVariable UUID id){
        var rows=db.queryForList("update notifications set read_at=coalesce(read_at,now()) where id=? and owner_user_id=? returning id,read_at as \"readAt\",channel,status,reminder_id as \"reminderId\",created_at as \"createdAt\"",id,owner());if(rows.isEmpty())throw missing();return data(rows.getFirst());
    }
    @PostMapping("/notifications/read-all") @ResponseStatus(HttpStatus.NO_CONTENT) void markAll(){db.update("update notifications set read_at=now() where owner_user_id=? and channel='in_app' and read_at is null",owner());}
    @Scheduled(fixedDelay=15000) @Transactional public void send(){
        var due=db.queryForList("select r.*,u.email from reminders r join users u on u.id=r.owner_user_id where r.status='scheduled' and r.enabled and r.scheduled_at<=now() order by r.scheduled_at limit 50 for update of r skip locked");
        for(var r:due){
            String type=r.get("source_type").toString(),channel=r.get("channel").toString(),status="delivered";
            UUID user=(UUID)r.get("owner_user_id");String pref=channel.equals("email")?"email":"inApp";
            var settings=preferences(user);Catalog src=SOURCES.get(type);
            boolean active=Boolean.TRUE.equals(db.queryForObject("select exists(select from "+src.table+" where owner_user_id=? and id=? and archived_at is null)",Boolean.class,user,r.get("source_id")));
            if(!active||!settings.path("channels").path(pref).asBoolean()||!settings.path("byReminderType").path(prefKey(type)).path(pref).asBoolean())status="cancelled";
            else if(channel.equals("email")){
                if(smtp.isBlank()||sender.isBlank())status="disabled";
                else try{var m=new SimpleMailMessage();m.setFrom(sender);m.setTo(r.get("email").toString());m.setSubject("LifeLedger reminder");m.setText("You have a scheduled "+type.replace('_',' ')+" reminder. Sign in to review it.");mail.getObject().send(m);}catch(org.springframework.mail.MailException e){status="failed";}
            }
            db.update("insert into notifications(owner_user_id,reminder_id,channel,status) values(?,?,?,?) on conflict do nothing",user,r.get("id"),channel,status);
            db.update("update reminders set status=?,updated_at=now() where id=?",status,r.get("id"));
        }
    }
}
