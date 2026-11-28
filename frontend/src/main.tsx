import {useEffect,useState} from 'react'
import {createRoot} from 'react-dom/client'
import {Account} from './Account'
import {Editor,EditorState} from './Editor'
import {all,api,Row,renew,dateLabel,money} from './api'
import {forms,names,singular} from './forms'
import './style.css'

const sections=['obligations','bills','payments','expenses','budgets','income','categories','payment-methods']
async function collection(section:string):Promise<Row[]>{
  const rows=await all('/'+section)
  if(section==='obligations'){
    const bills=new Map((await all('/bills')).map(b=>[b.id,b.provider]))
    return rows.map(r=>({...r,label:bills.get(r.sourceId)??r.sourceType}))
  }
  if(section==='budgets')return Promise.all(rows.map(async r=>({...r,...(await api('/budgets/'+r.id+'/performance')).data})))
  return rows
}

function Ledger({user,logout}:{user:Row,logout:()=>void}){
  const [section,setSection]=useState('obligations'),[rows,setRows]=useState<Row[]>([]),[revision,refresh]=useState(0)
  const [error,setError]=useState(''),[loading,setLoading]=useState(true),[editor,edit]=useState<EditorState|null>(null)
  useEffect(()=>{
    let active=true
    setLoading(true);setError('')
    collection(section).then(result=>{if(active)setRows(result)}).catch(e=>{if(active)setError(e.message)})
      .finally(()=>{if(active)setLoading(false)})
    return ()=>{active=false}
  },[section,revision])
  function navigate(next:string){
    if(next===section)return
    setRows([])
    setLoading(true)
    setError('')
    setSection(next)
  }
  function saved(){edit(null);refresh(n=>n+1)}
  async function signOut(){try{await api('/auth/logout','POST');logout()}catch(e){setError((e as Error).message)}}
  return <main className="shell"><header><div className="brand"><i>ℓ</i> LifeLedger</div><div>{user.displayName} <button className="link" onClick={signOut}>Sign out</button></div></header>
    <nav aria-label="Ledger sections">{sections.map(k=><button key={k} aria-current={k===section?'page':undefined} onClick={()=>navigate(k)}>{names[k]}</button>)}</nav>
    <section className="ledger"><header><h1>{names[section]}</h1><div className="actions"><button className="secondary" onClick={()=>refresh(n=>n+1)}>Refresh</button>{forms[section]&&<button onClick={()=>edit({section})}>New {singular[section]}</button>}</div></header>
    {error?<p className="notice" role="alert">{error}</p>:loading?<p role="status">Loading…</p>:rows.length===0?<p className="empty">No {names[section].toLowerCase()} yet.{section==='obligations'?' Create a bill with a due date, then refresh this list.':''}</p>:
    <ul className="records">{rows.map(r=>{
      const title=r.label??r.provider??r.merchant??r.source??r.name??singular[section]??'Payment'
      const date=r.dueDate??r.paymentDate??r.nextDueDate??r.expenseDate??r.incomeDate??r.periodStart
      const targetKey=section==='obligations'&&!['cancelled','paid'].includes(r.status)?'obligationId':section==='expenses'&&r.status==='completed'?'expenseId':''
      return <li key={r.id}><div><strong>{title}</strong>{date&&<div className="muted">{dateLabel(date)}</div>}</div>
      <div>{section==='obligations'?<><b>{money(r.outstandingAmount,r.currency)} outstanding</b><div className="muted">{money(r.paidAmount,r.currency)} paid of {money(r.amountDue,r.currency)}</div></>:r.amount&&<b>{money(r.amount,r.currency)}</b>}
      {section==='budgets'&&<div>{money(r.spentAmount,r.currency)} spent · {money(r.remainingAmount,r.currency)} remaining · {r.utilizationPercent}% used</div>}
      {r.status&&<small>{r.status.replaceAll('_',' ')}</small>}</div>
      {targetKey&&<button className="secondary" onClick={()=>edit({section,target:r,targetKey})}>Record payment</button>}
      {section==='obligations'&&r.payments.length>0&&<details><summary>Payment history ({r.payments.length})</summary>{r.payments.map((p:Row)=><p key={p.id}>{dateLabel(p.paymentDate)} · {money(p.amount,p.currency)}</p>)}</details>}</li>
    })}</ul>}</section>
    {editor&&<Editor editor={editor} user={user} currency="INR" onSave={saved} onClose={()=>edit(null)}/>}</main>
}
function App(){
  const [user,setUser]=useState<Row|null>(null),[ready,setReady]=useState(false)
  useEffect(()=>{renew().then(async ok=>{if(ok)setUser((await api('/users/me')).data)}).catch(()=>{}).finally(()=>setReady(true))},[])
  if(!ready)return <p role="status">Opening LifeLedger…</p>
  return user?<Ledger user={user} logout={()=>setUser(null)}/>:<Account onLogin={setUser}/>
}
createRoot(document.getElementById('root')!).render(<App/>)

