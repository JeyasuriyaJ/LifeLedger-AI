package app.lifeledger;

import java.math.BigDecimal;
import java.sql.*;
import java.time.*;
import java.util.*;
import java.util.stream.Collectors;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.util.MultiValueMap;
import com.fasterxml.jackson.databind.*;
import com.fasterxml.jackson.databind.node.ObjectNode;
import static app.lifeledger.Api.*;
import static app.lifeledger.Catalog.*;

@Service
class Records {
    final JdbcTemplate db;
    final ObjectMapper json;
    final Audit audit;
    Records(JdbcTemplate db,ObjectMapper json,Audit audit){this.db=db;this.json=json;this.audit=audit;}
    static Map<String,Object> page(List<?> rows,int page,int size,long count){return Map.of("data",rows,"pagination",Map.of("page",page,"size",size,"totalElements",count,"totalPages",(count+size-1)/size));}
    static String scope(Catalog c){return c==CATEGORIES?"(owner_user_id=? or system)":"owner_user_id=?";}
    Object decode(ResultSet rs,String col) throws SQLException{
        Object v=rs.getObject(col);
        if(v instanceof BigDecimal n)return n.toPlainString();
        if(v instanceof Timestamp t)return t.toInstant();
        if(v instanceof java.sql.Date d)return d.toLocalDate();
        if(v instanceof java.sql.Array a)return a.getArray();
        if(v instanceof org.postgresql.util.PGobject obj){try{return json.readTree(obj.getValue());}catch(Exception e){throw new SQLException("Invalid stored JSON",e);}}
        return v;
    }
    Map<String,Object> row(Catalog c,ResultSet rs) throws SQLException{
        Map<String,Object> out=new LinkedHashMap<>();
        for(String key:c.fields)out.put(key,decode(rs,column(key)));
        for(String key:List.of("id","createdAt","updatedAt","archivedAt"))out.put(key,decode(rs,column(key)));
        if(c==OBLIGATIONS)out.put("sourceId",rs.getObject(rs.getString("source_type")+"_id"));
        return out;
    }
    Map<String,Object> get(Catalog c,UUID user,UUID id,boolean lock){
        var rows=db.query("select * from "+c.table+" where "+scope(c)+" and id=?"+(lock?" for update":""),(rs,i)->row(c,rs),user,id);
        if(rows.isEmpty())throw missing();return rows.getFirst();
    }
    BigDecimal paid(UUID user,String target,UUID id){return db.queryForObject("select coalesce(sum(amount),0) from payments where owner_user_id=? and "+column(target)+"=?",BigDecimal.class,user,id);}
    ZoneId zone(UUID user){return ZoneId.of(db.queryForObject("select timezone from users where id=?",String.class,user));}
    Map<String,Object> enrich(Catalog c,UUID user,Map<String,Object> row){
        UUID id=(UUID)row.get("id");
        if(c==OBLIGATIONS){
            var payments=db.query("select * from payments where owner_user_id=? and obligation_id=? order by payment_date,created_at,id",(rs,n)->row(PAYMENTS,rs),user,id);
            BigDecimal total=payments.stream().map(p->new BigDecimal(p.get("amount").toString())).reduce(BigDecimal.ZERO,BigDecimal::add);
            row.put("payments",payments);row.put("paidAmount",total.toPlainString());row.put("outstandingAmount",new BigDecimal(row.get("amountDue").toString()).subtract(total).toPlainString());
            if(row.get("status").equals("upcoming")&&((LocalDate)row.get("dueDate")).isBefore(LocalDate.now(zone(user))))row.put("status","overdue");
        }
        if(c==SUBSCRIPTIONS){
            var prices=db.query("select * from subscription_prices where owner_user_id=? and subscription_id=? and effective_from<=? and (effective_to is null or effective_to>?) order by effective_from desc limit 1",(rs,i)->row(PRICES,rs),user,id,LocalDate.now(zone(user)),LocalDate.now(zone(user)));
            row.put("currentPrice",prices.isEmpty()?null:prices.getFirst());
        }
        if(Set.of(EXPENSES,WARRANTIES,MAINTENANCE).contains(c))row.put("documentIds",db.queryForList("select document_id from "+c.table+"_documents where owner_user_id=? and entity_id=? order by document_id",UUID.class,user,id));
        return row;
    }
    static int integer(String value,int min,int max){try{int n=Integer.parseInt(value);if(n>=min&&n<=max)return n;}catch(NumberFormatException ignored){}throw new Failure(400,"MALFORMED_REQUEST","Invalid integer parameter.");}
    Object list(Catalog c,UUID user,MultiValueMap<String,String> params){
        int page=integer(params.getFirst("page")==null?"0":params.getFirst("page"),0,Integer.MAX_VALUE),size=integer(params.getFirst("size")==null?"20":params.getFirst("size"),1,100);
        var args=new ArrayList<Object>();args.add(user);
        StringBuilder where=new StringBuilder(scope(c));
        String date=switch(c){case EXPENSES->"expenseDate";case INCOME->"incomeDate";case PAYMENTS->"paymentDate";case MAINTENANCE->"maintenanceDate";case BUDGETS->"periodStart";case OBLIGATIONS,INSTALLMENTS->"dueDate";case BILLS->"nextDueDate";case SUBSCRIPTIONS->"nextRenewalDate";default->"createdAt";};
        if(!Set.of(CATEGORIES,METHODS).contains(c)){String archived=params.getFirst("archived");if(archived!=null&&!Set.of("true","false").contains(archived))throw invalid("Invalid archived filter.");where.append(" and archived_at is ").append("true".equals(archived)?"not null":"null");}
        var order=new ArrayList<String>();
        for(var entry:params.entrySet()){
            String k=entry.getKey(),v=entry.getValue().getFirst();
            if(!k.equals("sort")&&entry.getValue().size()!=1)throw new Failure(400,"MALFORMED_REQUEST","Repeated filter.");
            if(Set.of("page","size","archived").contains(k))continue;
            if(k.equals("sort")){
                for(String spec:entry.getValue()){
                    var s=spec.split(",",-1);
                    if(s.length!=2||(!c.fields.contains(s[0])&&!Set.of("id","createdAt","updatedAt").contains(s[0]))||!Set.of("asc","desc").contains(s[1]))throw new Failure(400,"MALFORMED_REQUEST","Invalid sort.");
                    order.add(column(s[0])+" "+s[1]);
                }continue;
            }
            if(Set.of("from","to","dueFrom","dueTo","renewalFrom","renewalTo").contains(k)){
                boolean from=k.toLowerCase(Locale.ROOT).endsWith("from");
                where.append(" and ").append(column(date)).append(from?">=?":"<=?");try{args.add(LocalDate.parse(v));}catch(DateTimeException e){throw invalid("Invalid date.");}continue;
            }
            if(!c.fields.contains(k)||!Set.of("status","sourceType","categoryId","paymentMethodId","merchant","provider","source","active","type","category","assetId","loanId","subscriptionId","obligationId","expenseId","maintenanceId").contains(k))throw new Failure(400,"MALFORMED_REQUEST","Unsupported filter.");
            if(Set.of("merchant","provider","source","category").contains(k)){where.append(" and strpos(lower(").append(column(k)).append("),lower(?))>0");args.add(v);}
            else if(k.equals("status")&&c==OBLIGATIONS){where.append(" and (case when status='upcoming' and due_date<? then 'overdue' else status end)=?");args.add(LocalDate.now(zone(user)));args.add(v);}
            else{where.append(" and ").append(column(k)).append("=?");args.add(k.endsWith("Id")?uuid(v):k.equals("active")?bool(v):v);}
        }
        long count=db.queryForObject("select count(*) from "+c.table+" where "+where,Long.class,args.toArray());
        if(order.isEmpty())order.add(c==OBLIGATIONS?"due_date asc":"created_at desc");
        order.add("id asc");args.add(size);args.add((long)page*size);
        var rows=db.query("select * from "+c.table+" where "+where+" order by "+String.join(",",order)+" limit ? offset ?",(rs,i)->row(c,rs),args.toArray());
        rows.forEach(r->enrich(c,user,r));return page(rows,page,size,count);
    }
    static boolean bool(String v){if(!v.equals("true")&&!v.equals("false"))throw invalid("Expected true or false.");return Boolean.parseBoolean(v);}
    static UUID uuid(String v){try{return UUID.fromString(v);}catch(IllegalArgumentException e){throw invalid("Invalid record ID.");}}
    void references(UUID user,ObjectNode input){
        for(var link:Map.of("assetId",ASSETS,"categoryId",CATEGORIES,"paymentMethodId",METHODS).entrySet()){
            if(input.hasNonNull(link.getKey())){
                var target=get(link.getValue(),user,uuid(input.get(link.getKey()).asText()),false);
                if(target.get("archivedAt")!=null||Boolean.FALSE.equals(target.get("active")))throw invalid("Linked record is inactive.");
            }
        }
    }
    @Transactional
    Map<String,Object> save(Catalog c,UUID user,UUID id,ObjectNode input){
        boolean create=id==null;
        Map<String,Object> old=create?Map.of():get(c,user,id,true);
        if(Boolean.TRUE.equals(old.get("system"))||old.get("archivedAt")!=null)throw conflict("CONFLICT","This record is read-only.");
        var allowed=new HashSet<>(c.editable);
        if(create)allowed.addAll(c.required);
        if(create&&c==CATEGORIES)allowed.remove("active");
        if(Set.of(EXPENSES,WARRANTIES,MAINTENANCE).contains(c))allowed.add("documentIds");
        var values=new LinkedHashMap<String,Object>();
        input.fieldNames().forEachRemaining(k->{
            if(!allowed.contains(k))throw new Failure(400,"MALFORMED_REQUEST","Unknown write field: "+k);
            if(!Set.of("documentIds","newPrice").contains(k)&&!(c==SUBSCRIPTIONS&&k.equals("amount")))values.put(k,c.value(k,input.get(k)));
        });
        for(String k:c.required)if((create||input.has(k))&&!input.hasNonNull(k))throw invalid("Missing "+k+".");
        references(user,input);
        if(!create&&c==EXPENSES){
            BigDecimal linked=paid(user,"expenseId",id);
            if(linked.signum()>0){
                if(input.has("currency")&&!Objects.equals(old.get("currency"),input.path("currency").asText())||input.has("status")&&!input.path("status").asText().equals("completed"))throw conflict("PAYMENT_TARGET_UPDATE_CONFLICT","Existing payments require the same currency and completed status.");
                if(values.get("amount") instanceof BigDecimal a && a.compareTo(linked)<0)throw conflict("PAYMENT_EXCEEDS_OUTSTANDING","Amount is below payments already recorded.");
            }
            if(input.has("status")&&!old.get("status").equals(input.path("status").asText()))throw conflict("CONFLICT","Expense status transitions await a defined correction policy.");
        }
        if(!create&&c==MAINTENANCE){
            BigDecimal linked=paid(user,"maintenanceId",id);
            if(linked.signum()>0){
                if(input.has("currency")&&!Objects.equals(old.get("currency"),values.get("currency"))||input.has("cost")&&values.get("cost")==null)throw conflict("PAYMENT_TARGET_UPDATE_CONFLICT","Existing payments require a cost and matching currency.");
                if(values.get("cost") instanceof BigDecimal a&&a.compareTo(linked)<0)throw conflict("PAYMENT_EXCEEDS_OUTSTANDING","Cost is below prior payments.");
            }
        }
        if(c==OBLIGATIONS&&paid(user,"obligationId",id).signum()>0)throw conflict("OBLIGATION_HAS_PAYMENTS","A payment has already been recorded.");
        if(c==OBLIGATIONS&&old.get("status").equals("cancelled"))throw conflict("CONFLICT","Obligation is cancelled.");
        if(c==SUBSCRIPTIONS&&input.has("newPrice")&&input.has("currency"))throw invalid("Supply currency inside newPrice.");
        if(create){
            var cols=new ArrayList<>(values.keySet().stream().map(Catalog::column).toList());cols.add("owner_user_id");
            var bindings=new ArrayList<>(values.keySet().stream().map(c::bind).toList());bindings.add("?");
            var args=new ArrayList<>(values.values());args.add(user);
            id=db.queryForObject("insert into "+c.table+"("+String.join(",",cols)+") values("+String.join(",",bindings)+") returning id",UUID.class,args.toArray());
        }else if(!values.isEmpty()){
            var assign=values.keySet().stream().map(k->column(k)+"="+c.bind(k)).collect(Collectors.joining(","));
            var args=new ArrayList<>(values.values());args.add(user);args.add(id);
            db.update("update "+c.table+" set "+assign+",updated_at=now() where owner_user_id=? and id=?",args.toArray());
        }
        if(input.has("documentIds")){
            JsonNode links=input.get("documentIds");if(!links.isArray()||links.size()>100)throw invalid("Invalid document list.");
            db.update("delete from "+c.table+"_documents where owner_user_id=? and entity_id=?",user,id);
            for(var link:links){UUID doc=uuid(link.asText());get(DOCUMENTS,user,doc,false);db.update("insert into "+c.table+"_documents(owner_user_id,entity_id,document_id) values(?,?,?) on conflict do nothing",user,id,doc);}
        }
        if(c==SUBSCRIPTIONS&&(create||input.has("newPrice"))){
            JsonNode price=create?input:input.get("newPrice");
            LocalDate from=create?LocalDate.now(zone(user)):(LocalDate)c.value("effectiveFrom",price.get("effectiveFrom"));
            if(from==null||!price.hasNonNull("amount")||!price.hasNonNull("currency"))throw invalid("Incomplete subscription price.");
            if(!create){
                if(db.update("update subscription_prices set effective_to=? where owner_user_id=? and subscription_id=? and effective_to is null and effective_from<?",from,user,id,from)!=1)throw conflict("CONFLICT","New price must start after the current price.");
            }
            db.update("insert into subscription_prices(owner_user_id,subscription_id,amount,currency,effective_from) values(?,?,?,?,?)",user,id,c.value("amount",price.get("amount")),c.value("currency",price.get("currency")),from);
        }
        audit.record(user,create?"create":"update",c.table,id);
        return enrich(c,user,get(c,user,id,false));
    }
}
