import {useEffect,useRef,useState} from 'react'
import {SectionIcon} from './SectionIcon'
import {createRoot} from 'react-dom/client'
import {Account} from './Account'
import {Editor,EditorState} from './Editor'
import {all,api,Row,renew,dayIn,dateLabel,money,signOut} from './api'
import {forms,names,singular} from './forms'
import {PendingPayments} from './pendingPayments'
import {Settings} from './Settings'
import {PeriodReports} from './PeriodReports'
import {ActivityFilters} from './ActivityFilters'
import {DocumentsPanel,AssistantPanel} from './Evidence'
import {dashboardPeriodOptions,dashboardPeriodRange} from './dashboardPeriods'
import type {DashboardPeriod} from './dashboardPeriods'
import './style.css'

const archiveableSections=new Set(['bills','expenses','income','budgets','assets','insurance-policies','loans','notifications'])

const navigationGroups = [
  {label:'Workspace', items:['dashboard','documents','assistant']},
  {label:'Money', items:['obligations','bills','payments','expenses','budgets','income']},
  {label:'Household', items:['subscriptions','assets','maintenance','insurance-policies','loans']},
  {label:'Organization', items:['reminders','notifications','categories','payment-methods','preferences']},
]

const relatedResources:Record<string,{path:string,label:string}>={
  subscriptions:{path:'price-history',label:'Price history'},
  assets:{path:'warranties',label:'Warranties'},
  loans:{path:'installments',label:'Installments'}
}
const reminderSources:Record<string,string>={bills:'bill',budgets:'budget',subscriptions:'subscription',maintenance:'maintenance','insurance-policies':'insurance_policy'}

function SourceDocuments({ids,open}:{ids?:string[],open:(id:string)=>void}){
  return <>{ids?.map((id,index)=><button key={id} className="secondary" onClick={()=>open(id)}>
    {ids.length===1?'Open source document':'Open source document '+(index+1)}</button>)}</>
}

function RelatedRecords({section,parent,revision,edit,openDocument,maintenance=false}:{section:string,parent:Row,revision:number,edit:(editor:EditorState)=>void,openDocument:(id:string)=>void,maintenance?:boolean}){
  const resource=relatedResources[section]
  const path=maintenance?'/maintenance?assetId='+parent.id:'/'+section+'/'+parent.id+'/'+resource.path
  const [open,setOpen]=useState(false)
  const [rows,setRows]=useState<Row[]>()
  const [error,setError]=useState('')
  useEffect(()=>{
    if(!open)return
    let active=true
    setRows(undefined)
    setError('')
    all(path).then(items=>{
      if(active)setRows(items)
    }).catch(reason=>{if(active)setError(reason.message)})
    return ()=>{active=false}
  },[open,path,revision])
  return <details onToggle={event=>setOpen(event.currentTarget.open)}>
    <summary>{maintenance?'Maintenance history':resource.label}</summary>
    {section==='assets'&&!maintenance&&<button className="secondary" onClick={()=>edit({section:'warranties',assetId:parent.id})}>New warranty</button>}
    {section==='subscriptions'&&<button className="secondary" onClick={()=>edit({section:'subscription-price',row:parent})}>Change price</button>}
    {section==='loans'&&parent.status==='active'&&<button className="secondary" onClick={()=>edit({section:'new-installment',row:parent})}>Add installment</button>}
    {error?<p role="alert">{error}</p>:!rows?<p role="status">Loading…</p>:!rows.length?<p>No records yet.</p>:
      <ul>{rows.map(row=><li key={row.id}>
        {section==='subscriptions'&&<span>{money(row.amount,row.currency)} · From {dateLabel(row.effectiveFrom)}{row.effectiveTo&&' to before '+dateLabel(row.effectiveTo)}</span>}
        {maintenance&&<><span>{row.provider||'Service'} · {dateLabel(row.maintenanceDate)} · {row.status}</span>
          {row.cost&&row.currency&&<small>{money(row.cost,row.currency)}</small>}
          {row.notes&&<small>{row.notes}</small>}
          <button className="secondary" onClick={()=>edit({section:'maintenance',row})}>Edit maintenance</button></>}
        {section==='assets'&&!maintenance&&<><span>{row.provider} · Starts {dateLabel(row.startDate)}{row.endDate&&' · Ends '+dateLabel(row.endDate)}</span>
          <button className="secondary" onClick={()=>edit({section:'warranties',row})}>Edit warranty</button>
          <button className="secondary" onClick={()=>edit({section:'new-reminder',reminderSource:{sourceType:'warranty',sourceId:row.id}})}>Schedule reminder</button></>}
        {section==='loans'&&<div>Installment {row.sequenceNumber} · {dateLabel(row.dueDate)} · {row.obligation?.status??row.status}
          <small>{money(row.principalDue,row.currency)} principal · {money(row.interestDue,row.currency)} interest</small>
          {row.obligation&&<small>{money(row.obligation.outstandingAmount,row.currency)} outstanding</small>}
          <button className="secondary" onClick={()=>edit({section:'new-reminder',reminderSource:{sourceType:'loan_installment',sourceId:row.id}})}>Schedule reminder</button></div>}
        <SourceDocuments ids={row.documentIds} open={openDocument}/>
      </li>)}</ul>}
  </details>
}
type OutstandingBalance={
  currency:string,outstandingAmount:string,obligationCount:number,overdueAmount:string,
  overdueCount:number,upcomingCount:number
}
type Collection={rows:Row[],asOf?:string,balances?:OutstandingBalance[],days?:number,totalPages?:number}

async function collection(section:string,archived=false,horizon=30,filters='',page=0):Promise<Collection>{
  if(section==='dashboard'||section==='obligations'){
    const [obligations,bills,methods,subscriptions,policies]=await Promise.all([
      section==='dashboard'?api('/dashboard/upcoming-obligations?days='+horizon).then(result=>result.data):all('/obligations').then(items=>({items})),
      all('/bills'),all('/payment-methods'),all('/subscriptions'),all('/insurance-policies')
    ])
    const labels=new Map(bills.map(b=>[b.id,b.provider]))
    for(const item of subscriptions)labels.set(item.id,item.provider)
    for(const item of policies)labels.set(item.id,item.insurer)
    const methodNames=new Map(methods.map(method=>[method.id,method.name]))
    return {asOf:obligations.asOf,days:obligations.days,balances:obligations.outstandingByCurrency,
      rows:(obligations.items as Row[]).map(r=>({...r,label:labels.get(r.sourceId)??r.sourceType.replaceAll('_',' '),
      payments:r.payments.map((payment:Row)=>({...payment,methodName:methodNames.get(payment.paymentMethodId)}))
      }))
    }
  }
  if(section==='expenses'||section==='income'){
    const params=new URLSearchParams(filters)
    params.set('archived',String(archived));params.set('page',String(page));params.set('size','20')
    const result=await api('/'+section+'?'+params)
    return {rows:result.data,totalPages:result.pagination.totalPages}
  }
  const rows=await all('/'+section+(archived?'?archived=true':''))
  if(section==='budgets'&&!archived)return {rows:await Promise.all(rows.map(async r=>({...r,...(await api('/budgets/'+r.id+'/performance')).data})))}
  return {rows}
}

function OutstandingBalances({balances,days}:{balances:OutstandingBalance[],days:number}){
  return <section className="overview-balance" aria-labelledby="outstanding-balances">
    <h2 id="outstanding-balances">Outstanding balances</h2>
    {balances.length===0?<p className="empty">No outstanding balances.</p>:<ul className="records">
      {balances.map(balance=><li key={balance.currency}>
        <div><strong>{balance.currency}</strong><div>{money(balance.outstandingAmount,balance.currency)}</div></div>
        <div>{balance.obligationCount} outstanding
          <div>{balance.overdueCount} overdue · {money(balance.overdueAmount,balance.currency)}</div>
          <div>{balance.upcomingCount} due in the next {days} days</div>
        </div>
      </li>)}
    </ul>}
  </section>
}

function BudgetUtilization({budget}:{budget:Row}){
  const remaining=budget.remainingAmount as string
  const exceeded=remaining.startsWith('-')
  const fullyUsed=/^0(?:\.0+)?$/.test(remaining)
  const status=exceeded?'Over budget':fullyUsed?'Budget fully utilized':'Under budget'
  return <div className="budget-utilization">
    <div>{money(budget.spentAmount,budget.currency)} spent</div>
    <div>{money(exceeded?remaining.slice(1):remaining,budget.currency)} {exceeded?'over budget':'remaining'}</div>
    <strong>{status}</strong>
    <meter aria-label="Budget utilization" min={0} max={100}
      value={Math.min(100,Number(budget.utilizationPercent))} aria-valuetext={budget.utilizationPercent+'% used'} className={exceeded?'over-budget':undefined}/>
    <div>{budget.utilizationPercent}% used</div>
  </div>
}

function DashboardActivity({timezone,revision}:{timezone:string,revision:number}){
  const [period,setPeriod]=useState<DashboardPeriod>('month-to-date')
  const [result,setResult]=useState<{from:string,to:string,totals:Row[]}>()
  const [error,setError]=useState('')
  useEffect(()=>{
    let active=true
    const {from,to}=dashboardPeriodRange(period,dayIn(timezone))
    setResult(undefined)
    setError('')
    api(`/dashboard/summary?from=${from}&to=${to}`).then(response=>{
      if(active)setResult(response.data)
    }).catch(reason=>{
      if(active)setError((reason as Error).message)
    })
    return ()=>{active=false}
  },[period,timezone,revision])
  const totals=(result?.totals??[]).filter(row=>!/^0(?:\.0+)?$/.test(String(row.completedExpenseAmount)))
  const income=(result?.totals??[]).filter(row=>Number(row.incomeAmount)>0)
  return <section className="dashboard-spending" aria-labelledby="spending-heading">
    <header><h2 id="spending-heading">Spending</h2><label className="spending-period">Reporting period
      <select value={period} onChange={event=>setPeriod(event.target.value as DashboardPeriod)}>
        {dashboardPeriodOptions.map(option=><option key={option.value} value={option.value}>{option.label}</option>)}
      </select>
    </label></header>
    {error?<p className="notice" role="alert">{error}</p>:!result?<p role="status">Loading period totals…</p>:<>
      <p className="muted">{dateLabel(result.from)} – {dateLabel(result.to)}</p>
      {totals.length?<ul className="spending-totals" aria-label="Completed spending by currency">
        {totals.map(row=><li key={row.currency}><strong>{row.currency}</strong><span>{money(row.completedExpenseAmount,row.currency)}</span></li>)}
      </ul>:<p className="empty">No completed expenses in this period.</p>}
      <section aria-labelledby="income-heading"><h2 id="income-heading">Income</h2>
        {income.length?<ul className="spending-totals" aria-label="Income by currency">
          {income.map(row=><li key={row.currency}><strong>{row.currency}</strong><span>{money(row.incomeAmount,row.currency)}</span></li>)}
        </ul>:<p className="empty">No income in this period.</p>}
      </section>
    </>}
    <PeriodReports {...dashboardPeriodRange(period,dayIn(timezone))} revision={revision}/>
    <OverviewBudgets period={period} timezone={timezone} revision={revision}/>
  </section>
}

function OverviewBudgets({period,timezone,revision}:{period:DashboardPeriod,timezone:string,revision:number}){
  const {from,to}=dashboardPeriodRange(period,dayIn(timezone))
  const requestKey=`${from}:${to}:${revision}`
  const [result,setResult]=useState<{key:string,budgets:Row[],error?:string}>()
  useEffect(()=>{
    let active=true
    api(`/analytics/budget-performance?from=${from}&to=${to}`).then(response=>{
      if(active)setResult({key:requestKey,budgets:response.data.budgets})
    }).catch(error=>{
      if(active)setResult({key:requestKey,budgets:[],error:error.message})
    })
    return ()=>{active=false}
  },[from,to,requestKey])
  const current=result?.key===requestKey?result:undefined
  return <section aria-labelledby="overview-budgets">
    <h2 id="overview-budgets">Budgets</h2>
    {current?.error?<p role="alert" className="notice">{current.error}</p>:!current?<p role="status">Loading budgets…</p>:
      !current.budgets.length?<p className="empty">No budgets overlap this period.</p>:
      <><p className="muted">Totals cover each budget’s full date range.</p>
        <ul className="spending-totals">{current.budgets.map(budget=><li key={budget.budgetId}>
          <strong>{money(budget.budgetAmount,budget.currency)} · {budget.currency}</strong>
          <small>{dateLabel(budget.from)} to before {dateLabel(budget.to)}</small>
          <BudgetUtilization budget={budget}/>
        </li>)}</ul></>}
  </section>
}

function OverviewCommitments({revision,timezone}:{revision:number,timezone:string}){
  const [result,setResult]=useState<{revision:number,commitments:Row[],reminders:Row[],error?:string}>()
  useEffect(()=>{
    let active=true
    const now=new Date()
    const until=new Date(now.getTime()+30*86400000)
    const dates=new URLSearchParams({status:'scheduled',scheduledFrom:now.toISOString(),scheduledTo:until.toISOString()})
    Promise.all([all('/subscriptions'),all('/loans'),all('/reminders?'+dates)]).then(([subscriptions,loans,reminders])=>{
      if(!active)return
      setResult({revision,commitments:[
        ...subscriptions.filter(row=>row.status==='active').map(row=>({...row,kind:'Subscription'})),
        ...loans.filter(row=>row.status==='active').map(row=>({...row,kind:'Loan'})),
      ],reminders:reminders.filter(row=>row.enabled&&['warranty','insurance_policy','maintenance'].includes(row.sourceType))})
    }).catch(error=>{
      if(active)setResult({revision,commitments:[],reminders:[],error:error.message})
    })
    return ()=>{active=false}
  },[revision])
  const current=result?.revision===revision?result:undefined
  const reminderNames:Record<string,string>={warranty:'Warranty',insurance_policy:'Insurance',maintenance:'Maintenance'}
  const reminderDate=new Intl.DateTimeFormat('en-IN',{timeZone:timezone,dateStyle:'medium',timeStyle:'short'})
  return <section aria-labelledby="overview-commitments">
    <h2 id="overview-commitments">Recurring commitments</h2>
    {current?.error?<p className="notice" role="alert">{current.error}</p>:!current?<p role="status">Loading commitments and reminders…</p>:<>
      {current.commitments.length?<ul className="records">{current.commitments.map(item=><li key={item.kind+':'+item.id}>
        <div><strong>{item.provider??item.lender}</strong><small>{item.kind} · {item.billingCycle??item.paymentFrequency}</small></div>
        <div>{item.kind==='Subscription'?<>{item.currentPrice&&money(item.currentPrice.amount,item.currentPrice.currency)}
          {(!item.cancelOn||item.nextRenewalDate<item.cancelOn)&&<small>Renews {dateLabel(item.nextRenewalDate)}</small>}
          {item.cancelOn&&<small>Ends {dateLabel(item.cancelOn)}</small>}</>:
          <>{money(item.principal,item.currency)}<small>Original principal</small></>}</div>
      </li>)}</ul>:<p className="empty">No active subscriptions or loans.</p>}
      <section aria-labelledby="overview-reminders">
        <h2 id="overview-reminders">Reminders in the next 30 days</h2>
        {current.reminders.length?<ul className="records">{current.reminders.map(item=><li key={item.id}>
          <div><strong>{reminderNames[item.sourceType]}</strong><small>{item.channel==='email'?'Email':'In app'}</small></div>
          <div>{reminderDate.format(new Date(item.scheduledAt))}</div>
        </li>)}</ul>:<p className="empty">No warranty, insurance, or maintenance reminders scheduled.</p>}
      </section>
    </>}
  </section>
}

function RecentDocuments({revision,open}:{revision:number,open:(id:string)=>void}){
  const [result,setResult]=useState<{revision:number,items:Row[],error?:string}>()
  useEffect(()=>{
    let active=true
    api('/documents?size=5&sort=createdAt,desc').then(response=>{
      if(active)setResult({revision,items:response.data})
    }).catch(reason=>{
      if(active)setResult({revision,items:[],error:reason.message})
    })
    return ()=>{active=false}
  },[revision])
  const current=result?.revision===revision?result:undefined
  return <section aria-labelledby="recent-documents"><h2 id="recent-documents">Recent documents</h2>
    {current?.error?<p role="alert" className="notice">{current.error}</p>:!current?<p role="status">Loading documents…</p>:
      current.items.length?<ul className="records">{current.items.map(item=><li key={item.id}>
        <button className="link" onClick={()=>open(item.id)}>{item.fileName}</button>
        <small>{item.status.replaceAll('_',' ')}</small>
      </li>)}</ul>:<p className="empty">No documents yet.</p>}
  </section>
}

function RecentActivity({revision}:{revision:number}){
  const [result,setResult]=useState<{revision:number,items:Row[],error?:string}>()
  useEffect(()=>{
    let active=true
    api('/dashboard/recent-transactions?limit=10').then(response=>{
      if(active)setResult({revision,items:response.data.items})
    }).catch(error=>{
      if(active)setResult({revision,items:[],error:error.message})
    })
    return ()=>{active=false}
  },[revision])
  const current=result?.revision===revision?result:undefined
  return <section aria-labelledby="recent-activity">
    <h2 id="recent-activity">Recent activity</h2>
    {current?.error?<p role="alert" className="notice">{current.error}</p>:!current?<p role="status">Loading activity…</p>:
      !current.items.length?<p className="empty">No transactions yet.</p>:
      <ul className="records">{current.items.map(item=><li key={item.type+':'+item.id}>
        <div><strong>{item.description}</strong><div className="muted">{dateLabel(item.date)}</div></div>
        <div>{money(item.amount,item.currency)} <small>{item.type} · {item.status}</small></div>
      </li>)}</ul>}
  </section>
}

function EmptyLedger({section,archived,filtered,navigate,edit}:{section:string,archived:boolean,filtered:boolean,navigate:(section:string)=>void,edit:(editor:EditorState)=>void}){
  if(filtered)return <p className="empty">No matching {names[section].toLowerCase()}. Change or clear the filters to see more records.</p>
  if(archived)return <p className="empty">No archived {names[section].toLowerCase()} yet.</p>
  if(section==='obligations')return <div className="start-ledger">
    <h2>What would you like to track?</h2>
    <p>When you add a bill with a due date, its balance and payment history appear here.</p>
    <div className="start-options">
      <button onClick={()=>navigate('documents')}><strong>Upload a receipt</strong><span>Review a purchase from a PDF or photo.</span></button>
      <button className="secondary" onClick={()=>edit({section:'bills'})}><strong>Add a bill</strong><span>Track an amount due and record payments.</span></button>
      <button className="secondary" onClick={()=>navigate('expenses')}><strong>Track spending</strong><span>Enter purchases and choose categories.</span></button>
    </div>
  </div>
  const help:Record<string,[string,string,string]>={
    payments:['Record a payment against an outstanding bill, completed expense or maintenance cost.','obligations','View obligations'],
    reminders:['Open a bill, warranty or other record to schedule a reminder.','bills','View bills'],
    notifications:['Reminders delivered in the app appear here.','reminders','View reminders'],
    expenses:['You can also start with a receipt or invoice.','documents','Upload a receipt'],
    budgets:['Budgets use completed expenses in the same currency and date range.','expenses','View expenses'],
    maintenance:['Link service visits to an asset to keep its repair history together.','assets','View assets']
  }
  const hint=help[section]
  return <div className="empty"><p>No {names[section].toLowerCase()} yet.</p>
    {hint&&<><p>{hint[0]}</p><button className="link" onClick={()=>navigate(hint[1])}>{hint[2]}</button></>}
  </div>
}

function DueSummary({items,today}:{items:Row[],today:string}){
  const balances=new Map<string,bigint>()
  for(const item of items){
    const [whole,fraction='']=item.outstandingAmount.split('.')
    balances.set(item.currency,(balances.get(item.currency)??0n)+BigInt(whole+fraction.padEnd(4,'0')))
  }
  const late=items.filter(item=>item.dueDate<today)
  return <div className="due-summary">
    <div><span>Left to pay</span>
      {[...balances].map(([currency,value])=><strong key={currency}>{money(String(value/10000n)+'.'+String(value%10000n).padStart(4,'0'),currency)}</strong>)}
      <span>{items.length} open {items.length===1?'payment':'payments'}</span></div>
    <div><span>Overdue</span><strong>{late.length}</strong>
      <span>{late.length?'Oldest due '+dateLabel(late[0].dueDate):'All caught up'}</span></div>
    <div><span>Next due</span><strong>{items[late.length]?dateLabel(items[late.length].dueDate):'—'}</strong>
      <span>{items[late.length]?.label}</span></div>
  </div>
}

function Ledger({user,logout,onProfile}:{user:Row,logout:()=>void,onProfile:(profile:Row)=>void}){
  const [section,setSection]=useState('obligations'),[revision,refresh]=useState(0)
  const [archived,viewArchive]=useState(false)
  const [horizon,setHorizon]=useState(30)
  const [filters,setFilters]=useState(''),[page,setPage]=useState(0)
  const [result,setResult]=useState<{section:string,archived:boolean,error:string} & Collection>()
  const [sessionError,setSessionError]=useState(''),[editor,edit]=useState<EditorState|null>(null)
  const generatedSources=useRef(new Map<string,number>()).current
  useEffect(()=>{
    if(['preferences','documents','assistant'].includes(section))return
    let active=true
    let timer:ReturnType<typeof setTimeout>
    async function load(){
      try {
        const data=await collection(section,archived,horizon,filters,page)
        if(!active)return
        if(data.totalPages!==undefined&&page>=Math.max(1,data.totalPages)){setPage(Math.max(0,data.totalPages-1));return}
        setResult({section,archived,...data,error:''})
        if(section==='obligations'||section==='dashboard'){
          for(const row of data.rows)generatedSources.delete(row.sourceId)
          for(const [id,until] of generatedSources)if(until<=Date.now())generatedSources.delete(id)
          if(generatedSources.size)timer=setTimeout(load,1000)
        }
      } catch(error) {
        if(active)setResult({section,archived,rows:[],error:(error as Error).message})
      }
    }
    void load()
    return ()=>{active=false;clearTimeout(timer)}
  },[section,revision,archived,generatedSources,horizon,filters,page])
  const current=result?.section===section&&result.archived===archived?result:undefined
  const rows=current?.rows??[]
  const today=current?.asOf??dayIn(user.timezone)
  const settled=(item:Row)=>['paid','cancelled'].includes(item.status)
  const openItems=section==='obligations'?rows.filter(item=>!settled(item)).sort((a,b)=>a.dueDate.localeCompare(b.dueDate)):[]
  const [dueFilter,setDueFilter]=useState('all')
  const [dueQuery,setDueQuery]=useState('')
  const matchesDue=(item:Row)=>String(item.label??item.sourceType?.replaceAll('_',' ')??'').toLowerCase().includes(dueQuery.trim().toLowerCase())
  const groups=section==='dashboard'?[
    {title:'Overdue obligations',items:rows.filter(r=>r.dueDate<today)},
    {title:'Upcoming deadlines',items:rows.filter(r=>r.dueDate>=today)}
  ]:section==='obligations'?[
    {title:'Payments due',items:openItems.filter(item=>dueFilter!=='closed'&&(dueFilter!=='late'||item.dueDate<today)&&matchesDue(item))},
    {title:'Paid and cancelled',items:['all','closed'].includes(dueFilter)?rows.filter(settled).filter(matchesDue).reverse():[]}
  ].filter(group=>group.items.length):[{title:'',items:rows}]
  const [selectedDocument,selectDocument]=useState('')
  const [savedDraft,setSavedDraft]=useState<{id:string,label:string}>()
  const obligations=section==='dashboard'||section==='obligations'
  const error=current?.error
  function navigate(next:string){
    if(next===section)return
    setSection(next)
    setDueQuery('')
    setDueFilter('all')
    setSavedDraft(undefined)
    window.scrollTo(0,0)
    setFilters('');setPage(0)
    viewArchive(false)
    refresh(n=>n+1)
  }
  function openDocument(id:string){
    selectDocument(id)
    navigate('documents')
  }
  async function updateReminder(row:Row){
    setSessionError('')
    try{
      await api('/reminders/'+row.id,'PATCH',{enabled:!row.enabled})
      refresh(n=>n+1)
    }catch(error){setSessionError((error as Error).message)}
  }
  async function markNotification(id?:string){
    setSessionError('')
    try {
      if(id)await api('/notifications/'+id+'/read','PATCH')
      else await api('/notifications/read-all','POST')
      refresh(n=>n+1)
    }catch(error){setSessionError((error as Error).message)}
  }
  function saved(created?:Row){
    if(created?.id&&editor?.section==='bills'&&section==='obligations')navigate('bills')
    if(created?.id&&editor?.draft){
      navigate(editor.section)
      const label=editor.section==='bills'?'Bill saved':created.status==='pending'?'Pending expense saved':'Expense saved'
      setSavedDraft({id:editor.draft.documentId,label})
    }
    if(created?.id&&editor&&['bills','subscriptions','insurance-policies'].includes(editor.section)&&!editor.target&&!editor.row){
      generatedSources.set(created.id,Date.now()+30_000)
    }
    edit(null)
    refresh(n=>n+1)
  }
  const [pendingPayments]=useState(()=>new PendingPayments(user.id))
  async function leave(){
    try {
      await signOut()
    } catch(error) {
      setSessionError((error as Error).message)
      return
    }
    try {
      pendingPayments.clear()
    } finally {
      logout()
    }
  }
  return <main className="shell"><header><div className="brand"><i>ℓ</i> LifeLedger</div><div className="account-tools"><span>{user.displayName}</span> <button className="link" onClick={leave}>Sign out</button></div></header>
    <nav aria-label="Ledger sections">
      <label className="mobile-navigation">Go to section
        <select value={section} onChange={event=>navigate(event.target.value)}>
          {navigationGroups.map(group=><optgroup key={group.label} label={group.label}>
            {group.items.map(key=><option key={key} value={key}>{names[key]}</option>)}
          </optgroup>)}
        </select>
      </label>
      {navigationGroups.map(group=><div key={group.label} className="nav-group" role="group" aria-label={group.label}>
        <p aria-hidden="true">{group.label}</p>
        {group.items.map(key=><button key={key} aria-current={key===section?'page':undefined} onClick={()=>navigate(key)}><SectionIcon name={key}/>{names[key]}</button>)}
      </div>)}
    </nav>
    {sessionError&&<p className="notice" role="alert">{sessionError}</p>}
    <section className="ledger" aria-label={names[section]}><header><h1>{names[section]}</h1><div className="actions">{section==='dashboard'&&<><label className="horizon-control">Upcoming deadlines<select aria-label="Upcoming deadlines" value={horizon} onChange={event=>setHorizon(Number(event.target.value))}>{[7,30,90].map(days=><option key={days} value={days}>Next {days} days</option>)}</select></label><button onClick={()=>navigate('documents')}>Add from document</button></>}{!['preferences','documents','assistant'].includes(section)&&<button className="secondary" onClick={()=>refresh(n=>n+1)}>Refresh</button>}{archiveableSections.has(section)&&<button className="secondary" aria-pressed={archived} onClick={()=>{setPage(0);viewArchive(value=>!value)}}>{archived?'Back to active records':'View archive'}</button>}{!archived&&forms[section]&&<button onClick={()=>edit({section})}>New {singular[section]}</button>}</div></header>
    {section==='dashboard'&&current&&!error&&<OutstandingBalances balances={current.balances??[]} days={current.days??30}/>}
    {openItems.length>0&&<DueSummary items={openItems} today={today}/>}
    {section==='obligations'&&rows.length>0&&<>
      <div className="due-tools">
        <input type="search" aria-label="Search obligations" placeholder="Search by name" value={dueQuery} onChange={e=>setDueQuery(e.target.value)}/>
        <select aria-label="Filter obligations" value={dueFilter} onChange={e=>setDueFilter(e.target.value)}>
          <option value="all">All statuses</option><option value="open">Unpaid balance</option>
          <option value="late">Overdue</option><option value="closed">Paid and cancelled</option>
        </select>
      </div>
      {!groups.length&&<p role="status">No matching obligations. <button className="link" onClick={()=>{setDueQuery('');setDueFilter('all')}}>Clear filters</button></p>}
    </>}
    {savedDraft&&<div className="saved-record" role="status"><strong>{savedDraft.label}</strong>
      <button className="link" onClick={()=>openDocument(savedDraft.id)}>Return to invoice</button>
      <button className="icon" aria-label="Dismiss confirmation" onClick={()=>setSavedDraft(undefined)}>×</button></div>}
    {(section==='expenses'||section==='income')&&<ActivityFilters key={section} section={section} apply={value=>{setFilters(value);setPage(0)}}/>}
    {section==='preferences'?<Settings user={user} onProfile={onProfile} logout={logout}/>:section==='documents'?<DocumentsPanel selected={selectedDocument} onSelect={selectDocument} onDraft={draft=>edit({section:draft.section,draft})}/>:section==='assistant'?<AssistantPanel onDocument={openDocument}/>:error?<p className="notice" role="alert">{error}</p>:!current?<p role="status">Loading…</p>:rows.length===0&&section!=='dashboard'?<EmptyLedger section={section} archived={archived} filtered={Boolean(filters)} navigate={navigate} edit={edit}/>:
    <>{groups.map(({title,items})=><div key={title}>{title&&<h2>{title}</h2>}{title&&!items.length&&<p className="empty">None</p>}<ul className="records">{items.map(r=>{
      const title=section==='notifications'?'Reminder notification':r.target?.label??r.label??r.provider??r.merchant??r.source??r.name??r.insurer??r.lender??r.sourceType?.replaceAll('_',' ')??singular[section]??'Payment'
      const date=r.dueDate??r.paymentDate??r.nextDueDate??r.expenseDate??r.incomeDate??r.periodStart??r.purchaseDate??r.nextRenewalDate??r.maintenanceDate??r.startDate
      const targetKey=archived?'':obligations&&(!['cancelled','paid'].includes(r.status)||pendingPayments.has('obligationId:'+r.id))?'obligationId':section==='expenses'&&r.status==='completed'?'expenseId':section==='maintenance'&&r.cost&&r.currency?'maintenanceId':''
      return <li key={r.id} className={obligations?'due-row':''}><div><strong>{title}</strong>
        {section==='subscriptions'&&r.cancelOn?<div className="muted">
          {r.status!=='cancelled'&&r.nextRenewalDate<r.cancelOn&&<div>Renews {dateLabel(r.nextRenewalDate)}</div>}
          {r.status==='cancelled'?'Cancelled on':'Cancellation scheduled for'} {dateLabel(r.cancelOn)}
        </div>:date&&<div className="muted">{dateLabel(date)}</div>}</div>
      <div>{obligations?<><b>{money(r.outstandingAmount,r.currency)} outstanding</b><div className="muted">{money(r.paidAmount,r.currency)} paid of {money(r.amountDue,r.currency)}</div></>:r.amount&&<b>{money(r.amount,r.currency)}</b>}
      {!archived&&section==='budgets'&&<BudgetUtilization budget={r}/>}
      {r.status&&<small className="record-status" data-state={obligations&&!settled(r)&&date<today?'overdue':r.status}>
        {obligations&&!settled(r)&&date<today&&r.status!=='overdue'?'Overdue · ':''}{r.status.replaceAll('_',' ')}</small>}</div>
      {section==='notifications'&&<div><time dateTime={r.createdAt}>{new Date(r.createdAt).toLocaleString('en-IN',{timeZone:user.timezone})}</time>
        <small>{r.channel==='email'?'Email':'In app'} · {r.readAt?'Read':'Unread'}</small>
        {!archived&&!r.readAt&&<button className="secondary" onClick={()=>void markNotification(r.id)}>Mark as read</button>}</div>}
      {section==='reminders'&&<div>{new Intl.DateTimeFormat('en-IN',{timeZone:user.timezone,dateStyle:'medium',timeStyle:'short'}).format(new Date(r.scheduledAt))}
        <small>{r.channel==='email'?'Email':'In app'}{!r.enabled&&' · Disabled'}</small></div>}
      {section==='reminders'&&r.status==='scheduled'&&<div className="actions">
        <button className="secondary" onClick={()=>edit({section,row:r})}>Reschedule reminder</button>
        <button className="secondary" onClick={()=>void updateReminder(r)}>{r.enabled?'Disable reminder':'Enable reminder'}</button>
        <button className="secondary" onClick={()=>edit({section,row:r,action:'cancel-reminder'})}>Cancel reminder</button>
      </div>}
      {!archived&&reminderSources[section]&&<button className="secondary" onClick={()=>edit({section:'new-reminder',reminderSource:{sourceType:reminderSources[section],sourceId:r.id}})}>Schedule reminder</button>}
      {section==='subscriptions'&&r.currentPrice&&<div>{money(r.currentPrice.amount,r.currentPrice.currency)}<small>{r.billingCycle}</small></div>}
      {section==='insurance-policies'&&r.premiumSchedule&&<div>{money(r.premiumSchedule.amount,r.premiumSchedule.currency)}<small>Next premium {dateLabel(r.premiumSchedule.nextDueDate)}{r.premiumSchedule.frequency==='custom'&&(' · Every '+r.premiumSchedule.interval+(r.premiumSchedule.interval===1?' day':' days'))}</small></div>}
      {section==='loans'&&<div>{money(r.principal,r.currency)}<small>Original principal</small></div>}
      {section==='maintenance'&&r.cost&&r.currency&&<div>{money(r.cost,r.currency)}</div>}
      {!archived&&forms[section]&&!r.system&&<button className="secondary" onClick={()=>edit({section,row:r})}>Edit {singular[section]}</button>}
      {!archived&&archiveableSections.has(section)&&<button className="secondary" onClick={()=>edit({section,row:r,action:'archive'})}>Archive {singular[section]}</button>}
      {r.active===false&&<small>Inactive</small>}
      <SourceDocuments ids={r.documentIds} open={openDocument}/>
      {section==='subscriptions'&&r.status!=='cancelled'&&<button className="secondary" onClick={()=>edit({section:'subscription-cancel',row:r})}>{r.cancelOn?'Change cancellation date':'Cancel subscription'}</button>}
      {section==='assets'&&<div>{r.category}{r.location&&<small>{r.location}</small>}
        {r.purchaseAmount&&r.purchaseCurrency&&<small>{money(r.purchaseAmount,r.purchaseCurrency)}</small>}</div>}
      {targetKey&&<button className="secondary" onClick={()=>edit({section,target:r,targetKey})}>Record payment</button>}
      {!archived&&relatedResources[section]&&<RelatedRecords section={section} parent={r} revision={revision} edit={edit} openDocument={openDocument}/>}
      {!archived&&section==='assets'&&<RelatedRecords section={section} parent={r} revision={revision} edit={edit} maintenance openDocument={openDocument}/>}
      {obligations&&r.payments.length>0&&<details><summary>Payment history ({r.payments.length})</summary>{r.payments.map((p:Row)=><p key={p.id}>{dateLabel(p.paymentDate)} · {money(p.amount,p.currency)}{p.methodName&&' · '+p.methodName}</p>)}</details>}</li>
    })}</ul></div>)}{!archived&&section==='notifications'&&rows.some(row=>!row.readAt&&row.channel==='in_app')&&<button className="secondary" onClick={()=>void markNotification()}>Mark all in-app notifications as read</button>}{section==='dashboard'&&<><DashboardActivity timezone={user.timezone??'Asia/Kolkata'} revision={revision}/><OverviewCommitments timezone={user.timezone??'Asia/Kolkata'} revision={revision}/><RecentActivity revision={revision}/><RecentDocuments revision={revision} open={openDocument}/></>}</>}
    {current?.totalPages!==undefined&&current.totalPages>1&&<footer aria-label="Activity pages"><button className="secondary" disabled={page===0} onClick={()=>setPage(page-1)}>Previous page</button><span>Page {page+1} of {current.totalPages}</span><button className="secondary" disabled={page+1>=current.totalPages} onClick={()=>setPage(page+1)}>Next page</button></footer>}</section>
    {editor&&<Editor editor={editor} user={user} pendingPayments={pendingPayments} currency="INR" onSave={saved} onClose={()=>edit(null)}/>}</main>
}
function App(){
  const [user,setUser]=useState<Row|null>(null)
  const [checking,setChecking]=useState(!location.hash.startsWith('#reset='))
  const [sessionError,setSessionError]=useState(false)
  async function restoreSession(){
    setChecking(true)
    setSessionError(false)
    try{
      if(await renew())setUser((await api('/users/me')).data)
    }catch{
      setSessionError(true)
    }finally{
      setChecking(false)
    }
  }
  useEffect(()=>{if(!location.hash.startsWith('#reset='))void restoreSession()},[])
  if(checking)return <main className="auth-page"><p role="status">Opening LifeLedger…</p></main>
  if(sessionError)return <main className="auth-page"><section className="auth-card session-card">
    <h1>Unable to reconnect</h1><p role="alert">LifeLedger could not verify your session. Check your connection and try again.</p>
    <button onClick={()=>void restoreSession()}>Retry connection</button>
    <button className="secondary" onClick={()=>setSessionError(false)}>Go to sign in</button>
  </section></main>
  return user?<Ledger key={user.id} user={user} logout={()=>setUser(null)} onProfile={setUser}/>:<Account onLogin={setUser}/>
}
createRoot(document.getElementById('root')!).render(<App/>)

