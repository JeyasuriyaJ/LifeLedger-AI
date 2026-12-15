import {useEffect,useState} from 'react'
import {all} from './api'
import type {Row} from './api'

export function ActivityFilters({section,apply}:{section:'expenses'|'income',apply:(query:string)=>void}){
  const [open,setOpen]=useState(false)
  const [refs,setRefs]=useState<{categories:Row[],methods:Row[]}>({categories:[],methods:[]})
  const [error,setError]=useState('')
  const expenses=section==='expenses'
  useEffect(()=>{
    if(!open||!expenses)return
    let active=true
    Promise.all([all('/categories'),all('/payment-methods')]).then(([categories,methods])=>{
      if(active){setRefs({categories,methods});setError('')}
    }).catch(reason=>{if(active)setError(reason.message)})
    return ()=>{active=false}
  },[open,expenses])
  return <details className="activity-filters" onToggle={event=>setOpen(event.currentTarget.open)}>
    <summary>Filter and sort</summary>
    <form onReset={()=>apply('')} onSubmit={event=>{
      event.preventDefault()
      const query=new URLSearchParams()
      for(const [key,value] of new FormData(event.currentTarget))if(typeof value==='string'&&value.trim())query.set(key,value.trim())
      apply(query.toString())
    }}>
      <label>From date<input type="date" name="from"/></label><label>Through date<input type="date" name="to"/></label>
      <label>{expenses?'Merchant':'Income source'}<input name={expenses?'merchant':'source'}/></label>
      {expenses&&<>
        <label>Category<select name="categoryId"><option value="">All categories</option>{refs.categories.map(row=><option key={row.id} value={row.id}>{row.name}</option>)}</select></label>
        <label>Payment method<select name="paymentMethodId"><option value="">All methods</option>{refs.methods.map(row=><option key={row.id} value={row.id}>{row.name}</option>)}</select></label>
        <label>Status<select name="status"><option value="">All statuses</option>{['pending','completed','cancelled','refunded'].map(status=><option key={status}>{status}</option>)}</select></label>
      </>}
      <label>Sort by<select name="sort"><option value="">Recently added</option>
        <option value={(expenses?'expenseDate':'incomeDate')+',desc'}>Newest activity</option>
        <option value={(expenses?'expenseDate':'incomeDate')+',asc'}>Oldest activity</option>
        <option value="amount,desc">Highest amount</option><option value="amount,asc">Lowest amount</option>
      </select></label>
      <div className="actions"><button>Apply filters</button><button className="secondary" type="reset">Clear filters</button></div>
      {error&&<p role="alert" className="notice">{error}</p>}
    </form>
  </details>
}
