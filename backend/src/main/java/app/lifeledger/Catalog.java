package app.lifeledger;

import java.util.*;
import java.time.*;
import java.math.BigDecimal;
import com.fasterxml.jackson.databind.JsonNode;
import static app.lifeledger.Api.*;

enum Catalog {
    CATEGORIES("categories","categories","name type","name active","name type system active"),
    METHODS("payment-methods","payment_methods","name","name active","name active"),
    BILLS("bills","bills","provider amount currency","provider accountLabel amount currency nextDueDate recurrence active","provider accountLabel amount currency nextDueDate recurrence active"),
    EXPENSES("expenses","expenses","amount currency expenseDate categoryId status","amount currency expenseDate categoryId status paymentMethodId merchant description tags location","amount currency expenseDate categoryId status paymentMethodId merchant description tags location"),
    INCOME("income","income_entries","amount currency incomeDate source","amount currency incomeDate source description","amount currency incomeDate source description"),
    BUDGETS("budgets","budgets","periodStart periodEnd amount currency","periodStart periodEnd categoryId amount currency","periodStart periodEnd categoryId amount currency"),
    SUBSCRIPTIONS("subscriptions","subscriptions","provider billingCycle currency nextRenewalDate amount","provider plan billingCycle currency nextRenewalDate status newPrice","provider plan billingCycle currency nextRenewalDate status"),
    ASSETS("assets","assets","name category","name category purchaseDate purchaseAmount purchaseCurrency identifier location","name category purchaseDate purchaseAmount purchaseCurrency identifier location"),
    WARRANTIES("warranties","warranties","assetId provider startDate","provider coverage startDate endDate","assetId provider coverage startDate endDate"),
    MAINTENANCE("maintenance","maintenance_records","maintenanceDate status","assetId maintenanceDate status cost currency provider notes","assetId maintenanceDate status cost currency provider notes"),
    INSURANCE("insurance-policies","insurance_policies","insurer category startDate status","insurer policyNumber category coverage insuredParties startDate endDate status premiumSchedule","insurer policyNumber category coverage insuredParties startDate endDate status premiumSchedule"),
    LOANS("loans","loans","lender principal currency startDate paymentFrequency","lender principal currency interestRate startDate endDate paymentFrequency status","lender principal currency interestRate startDate endDate paymentFrequency status"),
    OBLIGATIONS("obligations","obligations","","dueDate amountDue currency","dueDate amountDue currency status sourceType"),
    PAYMENTS("payments","payments","amount currency paymentDate","", "amount currency paymentDate paymentMethodId obligationId expenseId maintenanceId"),
    INSTALLMENTS("installments","loan_installments","","","loanId sequenceNumber dueDate principalDue interestDue currency status"),
    PRICES("price-history","subscription_prices","","","subscriptionId amount currency effectiveFrom effectiveTo"),
    DOCUMENTS("documents","documents","","","fileName mimeType sizeBytes contentHash status"),
    CONVERSATIONS("conversations","ai_conversations","","title","title");
    final String path,table;
    final List<String> required,editable,fields;
    Catalog(String path,String table,String req,String edit,String fields){this.path=path;this.table=table;this.required=words(req);this.editable=words(edit);this.fields=words(fields);}
    String[] sortableFields(){
        String fields=switch(this){
            case CATEGORIES -> "name type createdAt";
            case METHODS -> "name createdAt";
            case BILLS -> "provider nextDueDate amount createdAt";
            case EXPENSES -> "expenseDate amount merchant status createdAt";
            case INCOME -> "incomeDate amount source createdAt";
            case BUDGETS -> "periodStart periodEnd amount createdAt";
            case SUBSCRIPTIONS -> "provider nextRenewalDate status createdAt";
            case ASSETS -> "name category purchaseDate createdAt";
            case WARRANTIES -> "provider startDate endDate createdAt";
            case MAINTENANCE -> "maintenanceDate status cost createdAt";
            case INSURANCE -> "insurer startDate endDate status createdAt";
            case LOANS -> "lender startDate endDate principal createdAt";
            case OBLIGATIONS -> "dueDate amountDue status createdAt";
            case PAYMENTS -> "paymentDate amount createdAt";
            case INSTALLMENTS -> "sequenceNumber dueDate status";
            case PRICES -> "effectiveFrom amount createdAt";
            case DOCUMENTS -> "createdAt fileName status";
            case CONVERSATIONS -> "updatedAt createdAt";
        };
        return fields.split(" ");
    }
    static List<String> words(String s){return s.isBlank()?List.of():List.of(s.split(" "));}
    static Catalog path(String path){return Arrays.stream(values()).filter(c->c.path.equals(path)).findFirst().orElseThrow(Api::missing);}
    static String column(String field){
        if(field.equals("maintenanceId"))return "maintenance_record_id";
        return field.replaceAll("([A-Z])","_$1").toLowerCase(Locale.ROOT);
    }
    static boolean money(String field){return Set.of("amount","amountDue","purchaseAmount","principal","cost","principalDue","interestDue","interestRate").contains(field);}
    static String sqlValue(String key){return switch(key){
        case "recurrence","premiumSchedule","newPrice"->"cast(? as jsonb)";
        case "tags","insuredParties"->"array(select jsonb_array_elements_text(cast(? as jsonb)))";
        default->"?";
    };}
    Object value(String key,JsonNode v){
        if(v==null||v.isNull())return null;
        try{
            if(money(key)){
                if(!v.isTextual()||!v.asText().matches(key.equals("interestRate")?"[0-9]{1,3}(\\.[0-9]{1,6})?":"[0-9]{1,16}(\\.[0-9]{1,4})?"))throw invalid("Enter "+key+" as a decimal string.");
                BigDecimal amount=new BigDecimal(v.asText());
                if(amount.signum()<0||amount.signum()==0&&!key.equals("interestRate"))throw invalid("Amount must be positive.");return amount;
            }
            if(key.equals("currency")||key.equals("purchaseCurrency")){Currency.getInstance(v.asText());return v.asText();}
            if(key.endsWith("Id")){
                UUID id=UUID.fromString(v.asText());
                if(!id.toString().equalsIgnoreCase(v.asText()))throw invalidField(key,"Use a full UUID.");
                return id;
            }
            if(key.endsWith("Date")||Set.of("periodStart","periodEnd","effectiveFrom","effectiveTo").contains(key))return LocalDate.parse(v.asText());
            if(key.equals("active")){if(!v.isBoolean())throw invalid("Expected true or false.");return v.booleanValue();}
            if(Set.of("tags","insuredParties").contains(key)){
                if(!v.isArray()||v.size()>100)throw invalid("Expected a list of strings.");
                for(JsonNode item:v)if(!item.isTextual()||item.asText().length()>500)throw invalid("Invalid list entry.");
                return v.toString();
            }
            if(key.equals("recurrence")||key.equals("premiumSchedule")){Schedule.validate(v,key);return v.toString();}
            if(this==INSURANCE&&key.equals("coverage")){
                if(!v.isObject()||v.size()!=1||!v.path("description").isTextual()||
                   v.path("description").asText().isBlank()||v.path("description").asText().length()>4096)
                    throw invalid("Coverage requires a description of 1 to 4096 characters.");
                return v.toString();
            }
            if(!v.isTextual()||v.asText().isBlank()||v.asText().length()>4096)throw invalid("Invalid "+key+".");
            if(key.equals("status")){
                List<String> allowed=switch(this){
                    case EXPENSES->words("pending completed cancelled refunded");case SUBSCRIPTIONS->words("active paused trial cancelled");case MAINTENANCE->words("scheduled completed cancelled");case INSURANCE->words("active expired cancelled");default->List.of();
                };
                if(!allowed.isEmpty()&&!allowed.contains(v.asText()))throw invalid("Unknown status.");
            }
            if(key.equals("type")&&!v.asText().equals("expense"))throw invalid("Only expense categories are supported.");
            return v.asText();
        }catch(Failure e){
            if(e.status==422&&e.details.isEmpty())throw invalidField(key,e.getMessage());
            throw e;
        }catch(IllegalArgumentException|DateTimeException e){throw invalidField(key,"Invalid "+key+".");}
    }
    String bind(String field){return this==INSURANCE&&field.equals("coverage")?"cast(? as jsonb)":sqlValue(field);}
}
