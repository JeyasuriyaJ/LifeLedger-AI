import {useEffect,useState} from 'react'
import {api,money} from './api'
import type {Row} from './api'

export function PeriodReports({from,to,revision}:{from:string,to:string,revision:number}){
  const key=from+':'+to+':'+revision
  const [result,setResult]=useState<{key:string,categories:Row[],months:Row[],error?:string}>()
  useEffect(()=>{
    let active=true
    const range='?'+new URLSearchParams({from,to})
    Promise.all([api('/analytics/category-breakdown'+range),api('/analytics/monthly-trends'+range)])
      .then(([categories,months])=>{
        if(active)setResult({key,categories:categories.data.items,months:months.data.items})
      }).catch(reason=>{
        if(active)setResult({key,categories:[],months:[],error:reason.message})
      })
    return ()=>{active=false}
  },[key,from,to])
  if(result?.key!==key)return <p role="status">Loading reports…</p>
  if(result.error)return <p role="alert" className="notice">{result.error}</p>
  const currencies=Array.from(new Set<string>(result.categories.map(row=>row.currency)))
  return <>
    <section aria-labelledby="category-report">
      <h2 id="category-report">Spending by category</h2>
      {currencies.length===0&&<p className="empty">No completed expenses in this period.</p>}
      {currencies.map(currency=>{
        const rows=result.categories.filter(row=>row.currency===currency).sort((a,b)=>Number(b.amount)-Number(a.amount))
        return <div className="category-report" key={currency}><h3>{currency}</h3>
          {rows.map(row=><div key={row.categoryId}>
            <span>{row.categoryName}</span><strong>{money(row.amount,currency)}</strong>
            <meter aria-label={row.categoryName+' spending in '+currency} min={0} max={Number(rows[0].amount)||1} value={Number(row.amount)}/>
          </div>)}
        </div>
      })}
    </section>
    <section aria-labelledby="monthly-report"><h2 id="monthly-report">Monthly activity</h2>
      {result.months.length===0?<p className="empty">No activity in this period.</p>:
        <div className="report-scroll"><table aria-label="Monthly activity by currency"><thead><tr>
          <th>Month</th><th>Currency</th><th>Spending</th><th>Income</th><th>Payments</th>
        </tr></thead><tbody>{result.months.map(row=><tr key={row.month+row.currency}>
          <th scope="row">{row.month}</th><td>{row.currency}</td><td>{money(row.expenseAmount,row.currency)}</td>
          <td>{money(row.incomeAmount,row.currency)}</td><td>{money(row.paymentAmount,row.currency)}</td>
        </tr>)}</tbody></table></div>}
    </section>
  </>
}
