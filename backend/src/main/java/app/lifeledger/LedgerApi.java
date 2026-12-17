package app.lifeledger;

import java.net.URI;
import java.util.*;
import java.time.LocalDate;
import com.fasterxml.jackson.databind.node.ObjectNode;
import org.springframework.http.*;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.util.MultiValueMap;
import org.springframework.web.bind.annotation.*;
import static app.lifeledger.Api.*;
import static app.lifeledger.Catalog.*;

@RestController
@RequestMapping("/api/v1")
class LedgerApi {
    final Records records;final PaymentService payments;
    final org.springframework.jdbc.core.JdbcTemplate db;
    final Audit audit;
    LedgerApi(Records records,PaymentService payments,org.springframework.jdbc.core.JdbcTemplate db,Audit audit){this.records=records;this.payments=payments;this.db=db;this.audit=audit;}
    Catalog resource(String path){
        Catalog c=Catalog.path(path);if(Set.of(WARRANTIES,INSTALLMENTS,PRICES,CONVERSATIONS).contains(c))throw missing();return c;
    }
    @GetMapping("/{resource}") Object list(@PathVariable String resource,@RequestParam MultiValueMap<String,String> params){return records.list(resource(resource),owner(),params);}
    @GetMapping("/{resource}/{id}") Object detail(@PathVariable String resource,@PathVariable UUID id){
        Catalog c=resource.equals("warranties")?WARRANTIES:resource(resource);
        return data(records.enrich(c,owner(),records.get(c,owner(),id,false)));
    }
    @PostMapping("/{resource}") ResponseEntity<?> create(@PathVariable String resource,@RequestBody ObjectNode body,
            @RequestParam(defaultValue="false") boolean checkInvoice){
        Catalog c=resource(resource);if(Set.of(OBLIGATIONS,PAYMENTS,DOCUMENTS).contains(c))throw missing();
        if(c==EXPENSES&&checkInvoice)return created(resource,records.createInvoiceExpense(owner(),body));
        return created(resource,records.save(c,owner(),null,body));
    }
    static ResponseEntity<?> created(String path,Map<String,Object> row){return ResponseEntity.created(URI.create("/api/v1/"+path+"/"+row.get("id"))).body(data(row));}
    @PatchMapping("/{resource}/{id}") Object update(@PathVariable String resource,@PathVariable UUID id,@RequestBody ObjectNode body){
        Catalog c=resource.equals("warranties")?WARRANTIES:resource(resource);
        if(Set.of(PAYMENTS,DOCUMENTS).contains(c))throw missing();return data(records.save(c,owner(),id,body));
    }
    @PostMapping("/payments") ResponseEntity<?> payment(@RequestHeader("Idempotency-Key") String key,@RequestBody ObjectNode body){return created("payments",payments.create(owner(),key,body));}
    @PostMapping("/{resource}/{id}/archive") @Transactional Object archive(@PathVariable String resource,@PathVariable UUID id){
        Catalog c=resource(resource);if(!Set.of(BILLS,EXPENSES,INCOME,BUDGETS,ASSETS,INSURANCE,LOANS,DOCUMENTS).contains(c))throw missing();
        if(records.get(c,owner(),id,true).get("archivedAt")!=null)return detail(resource,id);
        db.update("update "+c.table+" set archived_at=now(),updated_at=now() where id=? and owner_user_id=?",id,owner());
        audit.record(owner(),"archive",c.table,id);return detail(resource,id);
    }
    @PostMapping("/obligations/{id}/cancel") @Transactional Object cancelObligation(@PathVariable UUID id,@RequestBody(required=false) Reason body){
        if("cancelled".equals(records.get(OBLIGATIONS,owner(),id,true).get("status")))return detail("obligations",id);
        if(records.paid(owner(),"obligationId",id).signum()>0)throw conflict("OBLIGATION_HAS_PAYMENTS","This obligation has payments.");
        db.update("update obligations set status='cancelled',updated_at=now() where id=? and owner_user_id=?",id,owner());
        audit.record(owner(),"cancel","obligations",id);return detail("obligations",id);
    }
    record Reason(String reason){}
    record Cancellation(LocalDate effectiveDate){}
    @PostMapping("/subscriptions/{id}/cancel") @Transactional Object cancelSubscription(@PathVariable UUID id,@RequestBody(required=false) Cancellation input){
        records.get(SUBSCRIPTIONS,owner(),id,true);LocalDate now=LocalDate.now(records.zone(owner()));
        LocalDate date=input==null||input.effectiveDate()==null?now:input.effectiveDate();
        boolean immediate=!date.isAfter(now);
        int changed=db.update("""
            update subscriptions set cancel_on=?,status=case when ? then 'cancelled' else status end,updated_at=now()
            where owner_user_id=? and id=? and (cancel_on is distinct from ? or (? and status<>'cancelled'))
            """,date,immediate,owner(),id,date,immediate);
        if(changed>0)audit.record(owner(),"cancel","subscriptions",id);
        return detail("subscriptions",id);
    }
    @DeleteMapping("/{resource}/{id}") @Transactional @ResponseStatus(HttpStatus.NO_CONTENT) void remove(@PathVariable String resource,@PathVariable UUID id){
        Catalog c=resource(resource);if(c!=CATEGORIES&&c!=METHODS)throw missing();
        var row=records.get(c,owner(),id,true);if(Boolean.TRUE.equals(row.get("system")))throw conflict("CONFLICT","System category is read-only.");
        if(c==CATEGORIES&&Boolean.TRUE.equals(db.queryForObject("select exists(select from expenses where category_id=? union all select from budgets where category_id=?)",Boolean.class,id,id)))throw conflict("CATEGORY_IN_USE","This category is in use.");
        db.update("delete from "+c.table+" where owner_user_id=? and id=?",owner(),id);
    }
    @GetMapping({"/assets/{id}/warranties","/subscriptions/{id}/price-history","/loans/{id}/installments"})
    Object children(@PathVariable UUID id,@RequestParam MultiValueMap<String,String> params,jakarta.servlet.http.HttpServletRequest req){
        String path=req.getRequestURI();Catalog parent=path.endsWith("warranties")?ASSETS:path.endsWith("installments")?LOANS:SUBSCRIPTIONS;
        Catalog child=parent==ASSETS?WARRANTIES:parent==LOANS?INSTALLMENTS:PRICES;
        records.get(parent,owner(),id,false);params.set(parent==ASSETS?"assetId":parent==LOANS?"loanId":"subscriptionId",id.toString());return records.list(child,owner(),params);
    }
    @PostMapping("/assets/{id}/warranties") ResponseEntity<?> warranty(@PathVariable UUID id,@RequestBody ObjectNode body){
        if(body.has("assetId"))throw invalid("Use the asset in the request path.");body.put("assetId",id.toString());return created("warranties",records.save(WARRANTIES,owner(),null,body));
    }
    record InstallmentInput(LocalDate dueDate,String principalDue,String interestDue){}
    @PostMapping("/loans/{loan}/installments") @Transactional ResponseEntity<?> addInstallment(@PathVariable UUID loan,@RequestBody InstallmentInput input){
        UUID user=owner();
        var parent=records.get(LOANS,user,loan,true);
        if(parent.get("archivedAt")!=null||!"active".equals(parent.get("status")))throw conflict("CONFLICT","Only an active loan can receive installments.");
        if(input.dueDate()==null||input.dueDate().isBefore((LocalDate)parent.get("startDate")))throw invalid("Choose a due date on or after the loan starts.");
        var principal=installmentAmount(input.principalDue());
        var interest=installmentAmount(input.interestDue());
        var total=principal.add(interest);
        if(total.signum()==0||total.precision()-total.scale()>16)throw invalid("The installment total must be positive and fit the ledger amount.");
        Integer sequence=db.queryForObject("select coalesce(max(sequence_number),0)+1 from loan_installments where owner_user_id=? and loan_id=?",Integer.class,user,loan);
        UUID id=db.queryForObject("insert into loan_installments(owner_user_id,loan_id,sequence_number,due_date,principal_due,interest_due,currency) values(?,?,?,?,?,?,?) returning id",
            UUID.class,user,loan,sequence,input.dueDate(),principal,interest,parent.get("currency"));
        db.update("insert into obligations(owner_user_id,loan_installment_id,source_type,due_date,recurrence_key,amount_due,currency) values(?,?,'loan_installment',?,?,?,?)",
            user,id,input.dueDate(),input.dueDate(),total,parent.get("currency"));
        audit.record(user,"create","loan_installments",id);
        return created("loans/"+loan+"/installments",installmentRow(loan,id));
    }
    private static java.math.BigDecimal installmentAmount(String input){
        if(input==null||!input.matches("[0-9]{1,16}(\\.[0-9]{1,4})?"))throw invalid("Enter principal and interest as nonnegative decimals.");
        return new java.math.BigDecimal(input);
    }
    @GetMapping("/loans/{loan}/installments/{id}") Object installment(@PathVariable UUID loan,@PathVariable UUID id){return data(installmentRow(loan,id));}
    private Map<String,Object> installmentRow(UUID loan,UUID id){
        var row=records.get(INSTALLMENTS,owner(),id,false);if(!loan.equals(row.get("loanId")))throw missing();return records.enrich(INSTALLMENTS,owner(),row);
    }
}
