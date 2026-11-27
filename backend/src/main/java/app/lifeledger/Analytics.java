package app.lifeledger;

import java.util.*;
import java.time.*;
import java.math.*;
import org.springframework.web.bind.annotation.*;
import org.springframework.jdbc.core.JdbcTemplate;
import static app.lifeledger.Api.*;
import static app.lifeledger.Catalog.*;

@RestController
@RequestMapping("/api/v1")
class Analytics {
    final Records records;final JdbcTemplate db;
    Analytics(Records records,JdbcTemplate db){this.records=records;this.db=db;}
    static void dates(LocalDate from,LocalDate to){if(to.isBefore(from))throw invalid("End date precedes start date.");}
    List<Map<String,Object>> totals(LocalDate from,LocalDate to,String currency){
        dates(from,to);
        return db.queryForList("""
          select currency,sum(expense)::text as "completedExpenseAmount",sum(income)::text as "incomeAmount",sum(payment)::text as "paymentAmount"
          from (
            select currency,amount as expense,0 as income,0 as payment,expense_date as day from expenses where owner_user_id=? and status='completed' and archived_at is null
            union all select currency,0,amount,0,income_date from income_entries where owner_user_id=? and archived_at is null
            union all select currency,0,0,amount,payment_date from payments where owner_user_id=?
          ) a where day between ? and ? and (cast(? as text) is null or currency=?) group by currency order by currency
          """,owner(),owner(),owner(),from,to,currency,currency);
    }
    @GetMapping("/dashboard/summary") Object summary(@RequestParam LocalDate from,@RequestParam LocalDate to,@RequestParam(required=false) String currency){
        LocalDate today=LocalDate.now(records.zone(owner()));
        var counts=db.queryForMap("""
          select count(*) filter(where due_date<?) as "overdueObligationCount",count(*) filter(where due_date between ? and ?) as "upcomingObligationCount"
          from obligations where owner_user_id=? and status not in ('paid','cancelled')
          """,today,today,today.plusDays(30),owner());
        counts.put("from",from);counts.put("to",to);counts.put("totals",totals(from,to,currency));
        counts.put("activeSubscriptionCount",db.queryForObject("select count(*) from subscriptions where owner_user_id=? and status='active' and archived_at is null",Long.class,owner()));
        counts.put("activeLoanCount",db.queryForObject("select count(*) from loans where owner_user_id=? and status='active' and archived_at is null",Long.class,owner()));return data(counts);
    }
    @GetMapping("/dashboard/upcoming-obligations") Object upcoming(@RequestParam(defaultValue="30") int days,@RequestParam(required=false) LocalDate asOf){
        if(days<0||days>3660)throw invalid("Invalid horizon.");if(asOf==null)asOf=LocalDate.now(records.zone(owner()));
        var rows=db.query("select * from obligations where owner_user_id=? and due_date<=? and status not in ('paid','cancelled') order by due_date,id",(rs,i)->records.row(OBLIGATIONS,rs),owner(),asOf.plusDays(days));
        rows.forEach(r->records.enrich(OBLIGATIONS,owner(),r));return data(Map.of("asOf",asOf,"days",days,"items",rows));
    }
    @GetMapping("/dashboard/recent-transactions") Object recent(@RequestParam(defaultValue="20") int limit){
        if(limit<1||limit>100)throw invalid("Limit must be between 1 and 100.");
        return data(Map.of("items",db.queryForList("""
            select * from (
              select 'expense' as type,id,expense_date as date,amount::text,currency,coalesce(merchant,description,'Expense') as description,status from expenses where owner_user_id=? and archived_at is null
              union all select 'income',id,income_date,amount::text,currency,source,'recorded' from income_entries where owner_user_id=? and archived_at is null
              union all select 'payment',id,payment_date,amount::text,currency,'Payment','recorded' from payments where owner_user_id=?
            ) r order by date desc,id limit ?
            """,owner(),owner(),owner(),limit)));
    }
    Map<String,Object> performance(UUID id){
        var b=records.get(BUDGETS,owner(),id,false);
        BigDecimal spent=db.queryForObject("""
          select coalesce(sum(amount),0) from expenses where owner_user_id=? and currency=? and expense_date>=? and expense_date<?
          and (cast(? as uuid) is null or category_id=?) and status='completed' and archived_at is null
          """,BigDecimal.class,owner(),b.get("currency"),b.get("periodStart"),b.get("periodEnd"),b.get("categoryId"),b.get("categoryId"));
        BigDecimal amount=new BigDecimal(b.get("amount").toString());
        return Map.of("budgetId",id,"from",b.get("periodStart"),"to",b.get("periodEnd"),"currency",b.get("currency"),"budgetAmount",amount.toPlainString(),"spentAmount",spent.toPlainString(),"remainingAmount",amount.subtract(spent).toPlainString(),"utilizationPercent",spent.multiply(BigDecimal.valueOf(100)).divide(amount,2,RoundingMode.HALF_UP).toPlainString());
    }
    @GetMapping("/budgets/{id}/performance") Object budget(@PathVariable UUID id){return data(performance(id));}
    @GetMapping("/analytics/budget-performance") Object budgets(@RequestParam LocalDate from,@RequestParam LocalDate to,@RequestParam(required=false) UUID budgetId){
        dates(from,to);var ids=db.queryForList("select id from budgets where owner_user_id=? and archived_at is null and period_start<=? and period_end>? and (cast(? as uuid) is null or id=?) order by period_start,id",UUID.class,owner(),to,from,budgetId,budgetId);
        return data(Map.of("from",from,"to",to,"budgets",ids.stream().map(this::performance).toList()));
    }
    @GetMapping("/analytics/savings-summary") Object savings(@RequestParam LocalDate from,@RequestParam LocalDate to,@RequestParam(required=false) String currency){
        return data(totals(from,to,currency).stream().map(r->Map.of("from",from,"to",to,"currency",r.get("currency"),"incomeAmount",r.get("incomeAmount"),"expenseAmount",r.get("completedExpenseAmount"),"savingsAmount",new BigDecimal(r.get("incomeAmount").toString()).subtract(new BigDecimal(r.get("completedExpenseAmount").toString())).toPlainString())).toList());
    }
}
