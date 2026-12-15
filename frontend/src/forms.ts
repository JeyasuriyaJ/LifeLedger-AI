export type Field = {name:string,label:string,type?:string,options?:string[],optional?:boolean,default?:string}
const f=(name:string,label:string,type='text',optional=false):Field=>({name,label,type,optional})
const opt=(name:string,label:string,options:string[]):Field=>({name,label,options})
const amount=f('amount','Amount','money'), currency=f('currency','Currency','currency')
export const forms:Record<string,Field[]>={
  bills:[f('provider','Bill provider'),f('accountLabel','Account label','text',true),amount,currency,f('nextDueDate','Due date','date'),opt('frequency','Repeat',['Once','weekly','monthly','yearly'])],
  expenses:[f('merchant','Merchant','text',true),amount,currency,f('expenseDate','Expense date','date'),f('categoryId','Category','category'),f('paymentMethodId','Payment method','method',true),opt('status','Status',['completed','pending','cancelled','refunded']),f('description','Description','text',true),f('tags','Tags (one per line)','lines',true),f('location','Location','text',true)],
  income:[f('source','Income source'),amount,currency,f('incomeDate','Income date','date'),f('description','Description','text',true)],
  budgets:[amount,currency,f('categoryId','Category','category',true),f('periodStart','Period start','date'),f('periodEnd','End date (exclusive)','date')],
  subscriptions:[f('provider','Provider'),f('plan','Plan','text',true),amount,currency,opt('billingCycle','Billing cycle',['monthly','yearly','weekly']),f('nextRenewalDate','Next renewal','date')],
  assets:[f('name','Asset name'),f('category','Category'),f('purchaseDate','Purchase date','date',true),f('purchaseAmount','Purchase amount','money',true),f('purchaseCurrency','Purchase currency','currency',true),f('identifier','Serial or asset number','text',true),f('location','Location','text',true)],
  maintenance:[f('assetId','Asset','asset',true),f('maintenanceDate','Service date','date'),opt('status','Status',['scheduled','completed','cancelled']),f('provider','Service provider','text',true),f('cost','Cost','money',true),f('currency','Currency','currency',true),f('notes','Notes','text',true)],
  warranties:[f('assetId','Asset','asset'),f('provider','Warranty provider'),f('startDate','Coverage starts','date'),f('endDate','Coverage ends','date',true),f('coverage','Coverage details','text',true)],
  'insurance-policies':[f('insurer','Insurer'),f('category','Policy category'),f('policyNumber','Policy number','text',true),f('insuredParties','Insured people (one per line)','lines',true),f('startDate','Start date','date'),f('endDate','End date','date',true),opt('status','Status',['active','expired','cancelled']),f('coverageDescription','Coverage description','text',true),opt('premiumFrequency','Premium frequency',['None','monthly','yearly','weekly']),f('premiumAmount','Premium amount','money',true),f('premiumCurrency','Premium currency','currency',true),f('premiumDueDate','Next premium date','date',true)],
  loans:[f('lender','Lender'),f('principal','Principal','money'),currency,f('interestRate','Interest rate (%)','text',true),f('startDate','Start date','date'),f('endDate','End date','date',true),opt('paymentFrequency','Payment frequency',['monthly','weekly','yearly'])],
  categories:[f('name','Category name'),opt('active','Availability',['Active','Inactive'])],
  'payment-methods':[f('name','Payment method name'),opt('active','Availability',['Active','Inactive'])]
}
export const names:Record<string,string>={dashboard:'Overview',bills:'Bills',obligations:'Obligations',payments:'Payments',expenses:'Expenses',income:'Income',budgets:'Budgets',subscriptions:'Subscriptions',assets:'Assets',warranties:'Warranties',maintenance:'Maintenance','insurance-policies':'Insurance',loans:'Loans',documents:'Documents',assistant:'Assistant',reminders:'Reminders',categories:'Categories','payment-methods':'Payment methods',preferences:'Preferences'}
export const singular:Record<string,string>={bills:'bill',expenses:'expense',income:'income entry',budgets:'budget',subscriptions:'subscription',assets:'asset',warranties:'warranty',maintenance:'maintenance record','insurance-policies':'policy',loans:'loan',categories:'category','payment-methods':'payment method'}
singular.reminders='reminder'
singular.notifications='notification'
names.notifications='Notifications'

