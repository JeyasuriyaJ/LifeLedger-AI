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
    @PostMapping("/{resource}") ResponseEntity<?> create(@PathVariable String resource,@RequestBody ObjectNode body){
        Catalog c=resource(resource);if(Set.of(OBLIGATIONS,PAYMENTS,DOCUMENTS).contains(c))throw missing();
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
        records.get(c,owner(),id,true);
        db.update("update "+c.table+" set archived_at=coalesce(archived_at,now()),updated_at=now() where id=? and owner_user_id=?",id,owner());
        audit.record(owner(),"archive",c.table,id);return detail(resource,id);
    }
    @PostMapping("/obligations/{id}/cancel") @Transactional Object cancelObligation(@PathVariable UUID id,@RequestBody(required=false) Reason body){
        records.get(OBLIGATIONS,owner(),id,true);
        if(records.paid(owner(),"obligationId",id).signum()>0)throw conflict("OBLIGATION_HAS_PAYMENTS","This obligation has payments.");
        db.update("update obligations set status='cancelled',updated_at=now() where id=? and owner_user_id=?",id,owner());
        audit.record(owner(),"cancel","obligations",id);return detail("obligations",id);
    }
    record Reason(String reason){}
    record Cancellation(LocalDate effectiveDate){}
    @PostMapping("/subscriptions/{id}/cancel") @Transactional Object cancelSubscription(@PathVariable UUID id,@RequestBody(required=false) Cancellation input){
        records.get(SUBSCRIPTIONS,owner(),id,true);LocalDate now=LocalDate.now(records.zone(owner()));
        LocalDate date=input==null||input.effectiveDate()==null?now:input.effectiveDate();
        db.update("update subscriptions set cancel_on=?,status=case when ? then 'cancelled' else status end where owner_user_id=? and id=?",date,!date.isAfter(now),owner(),id);
        audit.record(owner(),"cancel","subscriptions",id);return detail("subscriptions",id);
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
    @GetMapping("/loans/{loan}/installments/{id}") Object installment(@PathVariable UUID loan,@PathVariable UUID id){
        var row=records.get(INSTALLMENTS,owner(),id,false);if(!loan.equals(row.get("loanId")))throw missing();return data(row);
    }
}
