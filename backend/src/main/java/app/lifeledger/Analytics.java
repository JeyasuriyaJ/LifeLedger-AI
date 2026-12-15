package app.lifeledger;

import java.util.*;
import java.time.*;
import java.math.*;
import org.springframework.web.bind.annotation.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.annotation.Isolation;
import org.springframework.transaction.annotation.Transactional;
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
    @GetMapping("/dashboard/upcoming-obligations")
    @Transactional(readOnly=true,isolation=Isolation.REPEATABLE_READ)
    Object upcoming(@RequestParam(defaultValue="30") int days,@RequestParam(required=false) LocalDate asOf){
        if(days<0||days>3660)throw invalid("Invalid horizon.");
        UUID user=owner();
        if(asOf==null)asOf=LocalDate.now(records.zone(user));
        LocalDate until=asOf.plusDays(days);
        var rows=db.query("""
            select * from obligations where owner_user_id=? and due_date<=?
            and status not in ('paid','cancelled') and archived_at is null order by due_date,id
            """,(rs,i)->records.row(OBLIGATIONS,rs),user,until);
        rows.forEach(r->records.enrich(OBLIGATIONS,user,r));
        var balances=db.queryForList("""
            select currency, sum(balance)::text as "outstandingAmount", count(*) as "obligationCount",
                coalesce(sum(balance) filter(where due_date<?),0)::text as "overdueAmount",
                count(*) filter(where due_date<?) as "overdueCount",
                count(*) filter(where due_date between ? and ?) as "upcomingCount"
            from (
                select o.currency,o.due_date,o.amount_due-coalesce((
                    select sum(p.amount) from payments p
                    where p.owner_user_id=o.owner_user_id and p.obligation_id=o.id
                ),0) as balance
                from obligations o where o.owner_user_id=?
                    and o.status not in ('paid','cancelled') and o.archived_at is null
            ) outstanding
            where balance>0
            group by currency order by currency
            """,asOf,asOf,asOf,until,user);
        return data(Map.of("asOf",asOf,"days",days,"items",rows,"outstandingByCurrency",balances));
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
    private Object activitySeries(LocalDate from,LocalDate to,String currency,UUID categoryId,boolean expenses){
        dates(from,to);
        String source=expenses
            ? "select expense_date as day,currency,category_id,amount from expenses where owner_user_id=? and status='completed' and archived_at is null"
            : "select income_date as day,currency,null::uuid as category_id,amount from income_entries where owner_user_id=? and archived_at is null";
        var rows=db.queryForList("""
            select day as date,currency,category_id as "categoryId",sum(amount)::text as amount,count(*) as count,
                grouping(day) as subtotal
            from (
            """+source+"""
            ) activity where day between ? and ? and (cast(? as text) is null or currency=?)
                and (cast(? as uuid) is null or category_id=?)
            group by grouping sets ((currency),(currency,day,category_id))
            order by currency,day,category_id
            """,owner(),from,to,currency,currency,categoryId,categoryId);
        var totals=new ArrayList<Map<String,Object>>();
        var series=new ArrayList<Map<String,Object>>();
        for(var row:rows){
            boolean subtotal=((Number)row.remove("subtotal")).intValue()==1;
            if(subtotal)row.remove("date");
            if(subtotal||!expenses)row.remove("categoryId");
            if(subtotal)totals.add(row);else series.add(row);
        }
        return data(Map.of("from",from,"to",to,"totals",totals,"series",series));
    }
    @GetMapping("/analytics/expenses")
    Object expenses(@RequestParam LocalDate from,@RequestParam LocalDate to,@RequestParam(required=false) String currency,
                    @RequestParam(required=false) UUID categoryId){
        return activitySeries(from,to,currency,categoryId,true);
    }
    @GetMapping("/analytics/income")
    Object income(@RequestParam LocalDate from,@RequestParam LocalDate to,@RequestParam(required=false) String currency){
        return activitySeries(from,to,currency,null,false);
    }
    @GetMapping("/analytics/category-breakdown")
    Object categoryBreakdown(@RequestParam LocalDate from,@RequestParam LocalDate to,@RequestParam(required=false) String currency){
        dates(from,to);
        var items=db.queryForList("""
            select e.category_id as "categoryId", c.name as "categoryName",e.currency,sum(e.amount)::text as amount,count(*) as count
            from expenses e left join categories c on c.id=e.category_id and (c.system or c.owner_user_id=e.owner_user_id)
            where e.owner_user_id=? and e.expense_date between ? and ? and e.archived_at is null and e.status='completed'
                and (cast(? as text) is null or e.currency=?)
            group by e.category_id,c.name,e.currency order by e.currency,c.name,e.category_id
            """,owner(),from,to,currency,currency);
        return data(Map.of("from",from,"to",to,"items",items));
    }
    @GetMapping("/analytics/monthly-trends")
    Object monthlyTrends(@RequestParam LocalDate from,@RequestParam LocalDate to,@RequestParam(required=false) List<String> metrics){
        dates(from,to);
        var allowed=Set.of("expenses","income","payments");
        if(metrics!=null&&(metrics.isEmpty()||!allowed.containsAll(metrics)))throw invalid("Unknown trend metric.");
        var selected=metrics==null?allowed:Set.copyOf(metrics);
        var items=db.queryForList("""
            select to_char(day,'YYYY-MM') as month,currency,
                coalesce(sum(amount) filter(where metric='expenses'),0)::text as "expenseAmount",
                coalesce(sum(amount) filter(where metric='income'),0)::text as "incomeAmount",
                coalesce(sum(amount) filter(where metric='payments'),0)::text as "paymentAmount"
            from (
                select expense_date as day,currency,amount,'expenses' as metric from expenses
                    where owner_user_id=? and ? and archived_at is null and status='completed' and expense_date between ? and ?
                union all select income_date,currency,amount,'income' from income_entries
                    where owner_user_id=? and ? and archived_at is null and income_date between ? and ?
                union all select payment_date,currency,amount,'payments' from payments
                    where owner_user_id=? and ? and payment_date between ? and ?
            ) activity group by month,currency order by month,currency
            """,owner(),selected.contains("expenses"),from,to,owner(),selected.contains("income"),from,to,
            owner(),selected.contains("payments"),from,to);
        return data(Map.of("from",from,"to",to,"items",items));
    }
    @GetMapping("/analytics/savings-summary") Object savings(@RequestParam LocalDate from,@RequestParam LocalDate to,@RequestParam(required=false) String currency){
        return data(totals(from,to,currency).stream().map(r->Map.of("from",from,"to",to,"currency",r.get("currency"),"incomeAmount",r.get("incomeAmount"),"expenseAmount",r.get("completedExpenseAmount"),"savingsAmount",new BigDecimal(r.get("incomeAmount").toString()).subtract(new BigDecimal(r.get("completedExpenseAmount").toString())).toPlainString())).toList());
    }
}
