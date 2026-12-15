package app.lifeledger;

import java.util.*;
import java.math.BigDecimal;
import com.fasterxml.jackson.databind.node.ObjectNode;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import static app.lifeledger.Api.*;
import static app.lifeledger.Catalog.*;

@Service
class PaymentService {
    final Records records;
    final org.springframework.jdbc.core.JdbcTemplate db;
    final Audit audit;
    PaymentService(Records records,org.springframework.jdbc.core.JdbcTemplate db,Audit audit){this.records=records;this.db=db;this.audit=audit;}
    @Transactional
    public Map<String,Object> create(UUID user,String key,ObjectNode input){
        if(key.isBlank()||key.length()>200)throw invalid("Supply an idempotency key of up to 200 characters.");
        var args=new LinkedHashMap<String,Object>();
        input.fieldNames().forEachRemaining(k->{if(!PAYMENTS.fields.contains(k))throw new Failure(400,"MALFORMED_REQUEST","Unknown payment field.");});
        for(String k:PAYMENTS.fields)args.put(k,PAYMENTS.value(k,input.get(k)));
        for(String k:PAYMENTS.required)if(args.get(k)==null)throw invalid("Missing "+k+".");
        var links=List.of("obligationId","expenseId","maintenanceId").stream().filter(k->args.get(k)!=null).toList();
        if(links.size()!=1)throw new Failure(422,links.isEmpty()?"PAYMENT_TARGET_REQUIRED":"PAYMENT_TARGET_CONFLICT","Choose exactly one payment target.");
        // Serialize retries by owner, including concurrent requests with the same key and different targets.
        db.queryForObject("select id from users where id=? for update",UUID.class,user);
        var previous=db.queryForList("select id from payments where owner_user_id=? and idempotency_key=?",UUID.class,user,key);
        if(!previous.isEmpty()){
            var saved=records.get(PAYMENTS,user,previous.getFirst(),false);
            for(String k:args.keySet()){
                boolean same=k.equals("amount")?new BigDecimal(saved.get(k).toString()).compareTo((BigDecimal)args.get(k))==0:Objects.equals(saved.get(k),args.get(k));
                if(!same)throw conflict("IDEMPOTENCY_CONFLICT","This key belongs to a different payment.");
            }return saved;
        }
        String link=links.getFirst();UUID target=(UUID)args.get(link);
        Catalog kind=switch(link){case "obligationId"->OBLIGATIONS;case "expenseId"->EXPENSES;default->MAINTENANCE;};
        var row=records.get(kind,user,target,true);
        records.references(user,input,Map.of());
        Object amount=row.get(switch(kind){case OBLIGATIONS->"amountDue";case MAINTENANCE->"cost";default->"amount";});
        if(row.get("archivedAt")!=null||amount==null||row.get("currency")==null||kind==OBLIGATIONS&&"cancelled".equals(row.get("status"))||kind==EXPENSES&&!"completed".equals(row.get("status")))throw new Failure(422,"PAYMENT_TARGET_NOT_PAYABLE","Target cannot receive this payment.");
        if(!args.get("currency").equals(row.get("currency")))throw invalid("Payment and target currencies must match.");
        BigDecimal remaining=new BigDecimal(amount.toString()).subtract(records.paid(user,link,target)).subtract((BigDecimal)args.get("amount"));
        if(remaining.signum()<0)throw conflict("PAYMENT_EXCEEDS_OUTSTANDING","Payment exceeds the remaining balance.");
        UUID id=db.queryForObject("insert into payments(owner_user_id,idempotency_key,amount,currency,payment_date,payment_method_id,"+column(link)+") values(?,?,?,?,?,?,?) returning id",UUID.class,user,key,args.get("amount"),args.get("currency"),args.get("paymentDate"),args.get("paymentMethodId"),target);
        if(kind==OBLIGATIONS){
            db.update("update obligations set status=?,updated_at=now() where owner_user_id=? and id=?",remaining.signum()==0?"paid":"partially_paid",user,target);
            if(remaining.signum()==0&&"loan_installment".equals(row.get("sourceType")))db.update("update loan_installments set status='paid',updated_at=now() where owner_user_id=? and id=?",user,row.get("sourceId"));
        }
        audit.record(user,"record_payment","payments",id);return records.get(PAYMENTS,user,id,false);
    }
}
