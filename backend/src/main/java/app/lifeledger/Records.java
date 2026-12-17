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
        if(c==SUBSCRIPTIONS)out.put("cancelOn",decode(rs,"cancel_on"));
        return out;
    }
    void paymentTargets(UUID user,List<Map<String,Object>> rows){
        if(rows.isEmpty())return;
        var byId=new HashMap<UUID,Map<String,Object>>();
        for(var row:rows)byId.put((UUID)row.get("id"),row);
        db.query("""
            select p.id,coalesce(p.obligation_id,p.expense_id,p.maintenance_record_id) as target_id,
                case when p.obligation_id is not null then 'obligation'
                     when p.expense_id is not null then 'expense' else 'maintenance' end as target_type,
                coalesce(nullif(e.merchant,''),nullif(e.description,''),nullif(m.provider,''),nullif(m.notes,''),
                         b.provider,s.provider,i.insurer,l.lender,
                         case when p.expense_id is not null then 'Expense' when p.maintenance_record_id is not null
                              then 'Maintenance' else 'Obligation' end) as label
            from payments p
            left join expenses e on (e.owner_user_id,e.id)=(p.owner_user_id,p.expense_id)
            left join maintenance_records m on (m.owner_user_id,m.id)=(p.owner_user_id,p.maintenance_record_id)
            left join obligations o on (o.owner_user_id,o.id)=(p.owner_user_id,p.obligation_id)
            left join bills b on (b.owner_user_id,b.id)=(o.owner_user_id,o.bill_id)
            left join subscriptions s on (s.owner_user_id,s.id)=(o.owner_user_id,o.subscription_id)
            left join insurance_policies i on (i.owner_user_id,i.id)=(o.owner_user_id,o.insurance_policy_id)
            left join loan_installments n on (n.owner_user_id,n.id)=(o.owner_user_id,o.loan_installment_id)
            left join loans l on (l.owner_user_id,l.id)=(n.owner_user_id,n.loan_id)
            where p.owner_user_id=? and p.id=any(?)
            """,rs->{
                byId.get((UUID)rs.getObject("id")).put("target",Map.of("id",rs.getObject("target_id"),
                    "type",rs.getString("target_type"),"label",rs.getString("label")));
            },user,byId.keySet().toArray(UUID[]::new));
    }
    Map<String,Object> get(Catalog c,UUID user,UUID id,boolean lock){
        return read(c,user,id,lock?" for update":"");
    }
    private Map<String,Object> read(Catalog c,UUID user,UUID id,String lockClause){
        var rows=db.query("select * from "+c.table+" where "+scope(c)+" and id=?"+lockClause,(rs,i)->row(c,rs),user,id);
        if(rows.isEmpty())throw missing();if(c==PAYMENTS)paymentTargets(user,rows);return rows.getFirst();
    }
    BigDecimal paid(UUID user,String target,UUID id){return db.queryForObject("select coalesce(sum(amount),0) from payments where owner_user_id=? and "+column(target)+"=?",BigDecimal.class,user,id);}
    ZoneId zone(UUID user){return ZoneId.of(db.queryForObject("select timezone from users where id=?",String.class,user));}
    Map<String,Object> enrich(Catalog c,UUID user,Map<String,Object> row){
        UUID id=(UUID)row.get("id");
        if(c==OBLIGATIONS){
            var payments=db.query("select * from payments where owner_user_id=? and obligation_id=? order by payment_date,created_at,id",(rs,n)->row(PAYMENTS,rs),user,id);
            paymentTargets(user,payments);
            BigDecimal total=payments.stream().map(p->new BigDecimal(p.get("amount").toString())).reduce(BigDecimal.ZERO,BigDecimal::add);
            row.put("payments",payments);row.put("paidAmount",total.toPlainString());row.put("outstandingAmount",new BigDecimal(row.get("amountDue").toString()).subtract(total).toPlainString());
            if(row.get("status").equals("upcoming")&&((LocalDate)row.get("dueDate")).isBefore(LocalDate.now(zone(user))))row.put("status","overdue");
        }
        if(c==INSTALLMENTS){
            var obligations=db.query("select * from obligations where owner_user_id=? and loan_installment_id=? and archived_at is null",(rs,n)->row(OBLIGATIONS,rs),user,id);
            var amount=new BigDecimal(row.get("principalDue").toString()).add(new BigDecimal(row.get("interestDue").toString()));
            row.put("amountDue",amount.toPlainString());
            if(obligations.isEmpty())row.put("obligation",null);
            else{
                var obligation=enrich(OBLIGATIONS,user,obligations.getFirst());
                row.put("obligation",Map.of("id",obligation.get("id"),"status",obligation.get("status"),"outstandingAmount",obligation.get("outstandingAmount"),"paidAmount",obligation.get("paidAmount")));
            }
            if("upcoming".equals(row.get("status"))&&((LocalDate)row.get("dueDate")).isBefore(LocalDate.now(zone(user))))row.put("status","overdue");
        }
        if(c==SUBSCRIPTIONS){
            var prices=db.query("select * from subscription_prices where owner_user_id=? and subscription_id=? and effective_from<=? and (effective_to is null or effective_to>?) order by effective_from desc limit 1",(rs,i)->row(PRICES,rs),user,id,LocalDate.now(zone(user)),LocalDate.now(zone(user)));
            row.put("currentPrice",prices.isEmpty()?null:prices.getFirst());
        }
        if(Set.of(BILLS,EXPENSES,WARRANTIES,MAINTENANCE).contains(c))row.put("documentIds",db.queryForList("select document_id from "+c.table+"_documents where owner_user_id=? and entity_id=? order by document_id",UUID.class,user,id));
        return row;
    }
    static int integer(String value,int min,int max){try{int n=Integer.parseInt(value);if(n>=min&&n<=max)return n;}catch(NumberFormatException ignored){}throw new Failure(400,"MALFORMED_REQUEST","Invalid integer parameter.");}
    static void checkFilter(Catalog c,String key,String value){
        if(key.equals("archived")&&(c==CATEGORIES||c==METHODS))
            throw ListQuery.malformed("Use the active filter for this list.");
        if((key.equals("renewalFrom")||key.equals("renewalTo"))&&c!=SUBSCRIPTIONS||
           (key.equals("dueFrom")||key.equals("dueTo"))&&!Set.of(OBLIGATIONS,INSTALLMENTS,BILLS).contains(c))
            throw ListQuery.malformed("Unsupported date filter.");
        if(key.endsWith("Id")){
            try{
                if(!UUID.fromString(value).toString().equalsIgnoreCase(value))throw new IllegalArgumentException();
            }catch(IllegalArgumentException ex){throw ListQuery.malformed("Invalid filter ID.");}
        }
        Set<String> supported=switch(key){
            case "type" -> Set.of("expense");
            case "active","archived" -> Set.of("true","false");
            case "sourceType" -> Set.of("bill","subscription","insurance_policy","loan_installment");
            case "status" -> switch(c){
                case EXPENSES -> Set.of("pending","completed","cancelled","refunded");
                case SUBSCRIPTIONS -> Set.of("active","paused","trial","cancelled");
                case MAINTENANCE -> Set.of("scheduled","completed","cancelled");
                case INSURANCE -> Set.of("active","expired","cancelled");
                case OBLIGATIONS -> Set.of("upcoming","overdue","partially_paid","paid","cancelled");
                case INSTALLMENTS -> Set.of("upcoming","overdue","paid");
                case DOCUMENTS -> Set.of("pending_upload","uploaded","processing","needs_review","processed","failed","cancelled");
                default -> Set.of();
            };
            default -> Set.of();
        };
        if(!supported.isEmpty()&&!supported.contains(value))throw ListQuery.malformed("Invalid filter value.");
    }
    Object list(Catalog c,UUID user,MultiValueMap<String,String> params){
        params.forEach((key,values)->checkFilter(c,key,values.getFirst()));
        int page=integer(params.getFirst("page")==null?"0":params.getFirst("page"),0,Integer.MAX_VALUE),size=integer(params.getFirst("size")==null?"20":params.getFirst("size"),1,100);
        var args=new ArrayList<Object>();args.add(user);
        StringBuilder where=new StringBuilder(scope(c));
        String date=switch(c){case EXPENSES->"expenseDate";case INCOME->"incomeDate";case PAYMENTS->"paymentDate";case MAINTENANCE->"maintenanceDate";case BUDGETS->"periodStart";case OBLIGATIONS,INSTALLMENTS->"dueDate";case BILLS->"nextDueDate";case SUBSCRIPTIONS->"nextRenewalDate";default->"createdAt";};
        if(!Set.of(CATEGORIES,METHODS).contains(c)){String archived=params.getFirst("archived");where.append(" and archived_at is ").append("true".equals(archived)?"not null":"null");}
        String order=ListQuery.order(params.get("sort"),c==OBLIGATIONS?"due_date asc":"created_at desc",c.sortableFields());
        LocalDate lower=null,upper=null;
        for(var entry:params.entrySet()){
            String k=entry.getKey(),v=entry.getValue().getFirst();
            if(!k.equals("sort")&&entry.getValue().size()!=1)throw new Failure(400,"MALFORMED_REQUEST","Repeated filter.");
            if(Set.of("page","size","archived","sort").contains(k))continue;
            if(Set.of("from","to","dueFrom","dueTo","renewalFrom","renewalTo").contains(k)){
                boolean from=k.toLowerCase(Locale.ROOT).endsWith("from");
                LocalDate bound;
                try{bound=LocalDate.parse(v);}catch(DateTimeException e){throw ListQuery.malformed("Invalid date.");}
                if(from){
                    if(lower!=null)throw ListQuery.malformed("Repeated start date.");
                    lower=bound;
                }else{
                    if(upper!=null)throw ListQuery.malformed("Repeated end date.");
                    upper=bound;
                }
                if(date.equals("createdAt")){
                    where.append(" and created_at").append(from?">=?":"<?");
                    args.add(java.sql.Timestamp.from((from?bound:bound.plusDays(1)).atStartOfDay(zone(user)).toInstant()));
                }else{
                    where.append(" and ").append(column(date)).append(from?">=?":"<=?");
                    args.add(bound);
                }
                continue;
            }
            if(!c.fields.contains(k)||!Set.of("status","sourceType","categoryId","paymentMethodId","merchant","provider","source","active","type","category","assetId","loanId","subscriptionId","obligationId","expenseId","maintenanceId","fileName").contains(k))throw new Failure(400,"MALFORMED_REQUEST","Unsupported filter.");
            if(Set.of("merchant","provider","source","category","fileName").contains(k)){where.append(" and strpos(lower(").append(column(k)).append("),lower(?))>0");args.add(v);}
            else if(k.equals("status")&&(c==OBLIGATIONS||c==INSTALLMENTS)){where.append(" and (case when status='upcoming' and due_date<? then 'overdue' else status end)=?");args.add(LocalDate.now(zone(user)));args.add(v);}
            else{where.append(" and ").append(column(k)).append("=?");args.add(k.endsWith("Id")?uuid(v):k.equals("active")?bool(v):v);}
        }
        if(lower!=null&&upper!=null&&lower.isAfter(upper))throw ListQuery.malformed("Start date must precede or equal the end date.");
        long count=db.queryForObject("select count(*) from "+c.table+" where "+where,Long.class,args.toArray());
        args.add(size);args.add((long)page*size);
        var rows=db.query("select * from "+c.table+" where "+where+" order by "+order+" limit ? offset ?",(rs,i)->row(c,rs),args.toArray());
        if(c==PAYMENTS)paymentTargets(user,rows);
        rows.forEach(r->enrich(c,user,r));return page(rows,page,size,count);
    }
    static boolean bool(String v){if(!v.equals("true")&&!v.equals("false"))throw invalid("Expected true or false.");return Boolean.parseBoolean(v);}
    static UUID uuid(String v){try{return UUID.fromString(v);}catch(IllegalArgumentException e){throw invalid("Invalid record ID.");}}
    void references(UUID user,ObjectNode input,Map<String,Object> existing){
        for(var link:Map.of("assetId",ASSETS,"categoryId",CATEGORIES,"paymentMethodId",METHODS).entrySet()){
            if(input.hasNonNull(link.getKey())){
                UUID id=uuid(input.get(link.getKey()).asText());
                if(id.equals(existing.get(link.getKey())))continue;
                var target=read(link.getValue(),user,id," for share");
                if(target.get("archivedAt")!=null||Boolean.FALSE.equals(target.get("active")))throw invalidField(link.getKey(),"Linked record is inactive.");
            }
        }
    }
    private static boolean changed(Map<String,Object> old,Map<String,Object> values,String field){
        if(!values.containsKey(field))return false;
        Object value=values.get(field),previous=old.get(field);
        if(value instanceof BigDecimal amount&&previous instanceof String decimal)return amount.compareTo(new BigDecimal(decimal))!=0;
        return !Objects.equals(value,previous);
    }
    @Transactional
    Map<String,Object> createInvoiceExpense(UUID user,ObjectNode input){
        JsonNode links=input.path("documentIds");
        if(!links.isArray()||links.isEmpty()||links.size()>100)throw invalidField("documentIds","Choose an invoice.");
        // Lock in a stable order across tabs, including drafts with multiple attachments.
        var ids=new TreeSet<UUID>();
        for(JsonNode link:links)ids.add(uuid(link.asText()));
        for(UUID id:ids)get(DOCUMENTS,user,id,true);
        Boolean duplicate=db.queryForObject("""
            select exists(select from expenses e join expenses_documents d
              on d.owner_user_id=e.owner_user_id and d.entity_id=e.id
              where e.owner_user_id=? and e.archived_at is null and d.document_id=any(?)
              and e.expense_date=? and e.amount=? and e.currency=?)
            """,Boolean.class,user,ids.toArray(UUID[]::new),EXPENSES.value("expenseDate",input.get("expenseDate")),
            EXPENSES.value("amount",input.get("amount")),EXPENSES.value("currency",input.get("currency")));
        if(Boolean.TRUE.equals(duplicate))throw conflict("DUPLICATE_INVOICE_EXPENSE","An expense with this invoice, date and amount already exists.");
        return save(EXPENSES,user,null,input);
    }

    @Transactional
    Map<String,Object> save(Catalog c,UUID user,UUID id,ObjectNode input){
        boolean create=id==null;
        Map<String,Object> old=create?Map.of():get(c,user,id,true);
        if(Boolean.TRUE.equals(old.get("system"))||old.get("archivedAt")!=null)throw conflict("CONFLICT","This record is read-only.");
        var allowed=new HashSet<>(c.editable);
        if(create)allowed.addAll(c.required);
        if(create&&c==CATEGORIES)allowed.remove("active");
        if(Set.of(BILLS,EXPENSES,WARRANTIES,MAINTENANCE).contains(c))allowed.add("documentIds");
        var values=new LinkedHashMap<String,Object>();
        input.fieldNames().forEachRemaining(k->{
            if(!allowed.contains(k))throw new Failure(400,"MALFORMED_REQUEST","Unknown write field.");
            if(!Set.of("documentIds","newPrice").contains(k)&&!(c==SUBSCRIPTIONS&&k.equals("amount")))values.put(k,c.value(k,input.get(k)));
        });
        for(String k:c.required)if((create||input.has(k))&&!input.hasNonNull(k))throw invalidField(k,"Missing "+k+".");
        if(input.has("active")&&input.get("active").isNull())throw invalidField("active","Choose true or false.");
        if(input.has("status")&&input.get("status").isNull())throw invalidField("status","Choose a status.");
        if(input.has("tags")&&input.get("tags").isNull())throw invalidField("tags","Use an empty list to clear tags.");
        validateCombination(c,old,values);
        references(user,input,old);
        if(!create&&c==BILLS&&old.get("recurrence")==null&&Set.of("amount","currency","nextDueDate","recurrence").stream().anyMatch(field->changed(old,values,field))
            &&Boolean.TRUE.equals(db.queryForObject("select exists(select from obligations where owner_user_id=? and bill_id=?)",Boolean.class,user,id)))
            throw conflict("CONFLICT","This one-time bill already has an obligation. Existing obligations keep their original amount and due date.");
        if(!create&&c==EXPENSES){
            BigDecimal linked=paid(user,"expenseId",id);
            if(linked.signum()>0){
                if(input.has("currency")&&!Objects.equals(old.get("currency"),input.path("currency").asText())||input.has("status")&&!input.path("status").asText().equals("completed"))throw conflict("PAYMENT_TARGET_UPDATE_CONFLICT","Existing payments require the same currency and completed status.");
                if(values.get("amount") instanceof BigDecimal a && a.compareTo(linked)<0)throw conflict("PAYMENT_EXCEEDS_OUTSTANDING","Amount is below payments already recorded.");
            }
            if(input.has("status")&&!old.get("status").equals(input.path("status").asText())
                &&!("pending".equals(old.get("status"))&&Set.of("completed","cancelled").contains(input.path("status").asText())&&linked.signum()==0))
                throw conflict("CONFLICT","Only unpaid pending expenses can be completed or cancelled.");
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
        if(c==SUBSCRIPTIONS&&input.has("newPrice")){
            JsonNode price=input.get("newPrice");
            if(!price.isObject()||price.size()!=3||!price.hasNonNull("effectiveFrom")||!price.hasNonNull("currency")||!price.hasNonNull("amount"))
                throw invalidField("newPrice","Supply amount, currency and effectiveFrom.");
            if(input.has("currency"))throw invalidField("currency","Supply currency inside newPrice.");
        }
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
            if(!create)enrich(c,user,old);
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
        var persisted=enrich(c,user,get(c,user,id,false));
        if(create)audit.record(user,"create",c.table,id);
        else{
            var changedFields=new TreeSet<String>();
            input.fieldNames().forEachRemaining(field->{
                if(field.equals("newPrice")||!Objects.deepEquals(old.get(field),persisted.get(field)))changedFields.add(field);
            });
            audit.recordUpdate(user,c.table,id,changedFields);
        }
        return persisted;
    }
    private static void validateCombination(Catalog c,Map<String,Object> old,Map<String,Object> changes){
        if(c==ASSETS||c==MAINTENANCE){
            String amount=c==ASSETS?"purchaseAmount":"cost",currency=c==ASSETS?"purchaseCurrency":"currency";
            Object value=changes.getOrDefault(amount,old.get(amount));
            Object unit=changes.getOrDefault(currency,old.get(currency));
            if((value==null)!=(unit==null))throw invalidField(value==null?amount:currency,"Supply the amount and currency together.");
        }
        if(c==BUDGETS||c==WARRANTIES||c==INSURANCE||c==LOANS){
            String first=c==BUDGETS?"periodStart":"startDate",last=c==BUDGETS?"periodEnd":"endDate";
            LocalDate start=(LocalDate)changes.getOrDefault(first,old.get(first));
            LocalDate end=(LocalDate)changes.getOrDefault(last,old.get(last));
            if(start!=null&&end!=null&&(end.isBefore(start)||c==BUDGETS&&end.equals(start)))
                throw invalidField(last,c==BUDGETS?"Budget end must follow its start.":"End date must be on or after the start date.");
        }
    }
}
