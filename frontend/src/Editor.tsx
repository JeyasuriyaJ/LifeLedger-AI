import {FormEvent,useState,useEffect,useRef} from 'react'
import {all,api,Row,dayIn,money} from './api'
import {Field,forms,singular} from './forms'

export type EditorState={section:string,row?:Row,target?:Row,targetKey?:string}
export function Editor({editor,user,currency,onSave,onClose}:{editor:EditorState,user:Row,currency:string,onSave:()=>void,onClose:()=>void}){
  const {section,row,target,targetKey}=editor
  const fields:Field[]=target?[{name:'amount',label:'Payment amount',type:'money'},{name:'paymentDate',label:'Payment date',type:'date'}]:forms[section]
  const [refs,setRefs]=useState<Record<string,Row[]>>({}),[error,setError]=useState(''),[busy,setBusy]=useState(false)
  const paymentKey=useRef({payload:'',key:crypto.randomUUID()}),dialog=useRef<HTMLDialogElement>(null)
  useEffect(()=>{dialog.current?.showModal();const paths=fields.map(f=>f.type).filter(k=>k==='category'||k==='asset');Promise.all(paths.map(async k=>[k,await all(k==='category'?'/categories?active=true':'/assets')])).then(v=>setRefs(Object.fromEntries(v))).catch(e=>setError(e.message))},[])
  async function submit(event:FormEvent<HTMLFormElement>){
    event.preventDefault();setBusy(true);setError('')
    const values:Row=Object.fromEntries(new FormData(event.currentTarget));for(const k of Object.keys(values))if(values[k]==='')delete values[k]
    try{
      if(target&&targetKey){
        const payload={...values,[targetKey]:target.id,currency:target.currency};const serialized=JSON.stringify(payload)
        if(paymentKey.current.payload!==serialized)paymentKey.current={payload:serialized,key:crypto.randomUUID()}
        await api('/payments','POST',payload,paymentKey.current.key)
      }else{
        if(section==='bills'){values.recurrence=values.frequency==='Once'?null:{frequency:values.frequency,interval:1,timeZone:user.timezone};delete values.frequency}
        if(section==='categories'&&!row)values.type='expense'
        let path='/'+section+(row?'/'+row.id:'')
        if(section==='warranties'){if(!row)path='/assets/'+values.assetId+'/warranties';delete values.assetId}
        if(row){for(const k of Object.keys(values))if(JSON.stringify(values[k])===JSON.stringify(row[k]))delete values[k]}
        await api(path,row?'PATCH':'POST',values)
      }
      onSave()
    }catch(e){setError((e as Error).message)}finally{setBusy(false)}
  }
  const today=dayIn(user.timezone),nextMonth=new Date(today.slice(0,7)+'-01T12:00:00Z');nextMonth.setUTCMonth(nextMonth.getUTCMonth()+1)
  return <dialog ref={dialog} onCancel={onClose}><form onSubmit={submit}><header><h2>{target?'Record payment':(row?'Edit ':'New ')+singular[section]}</h2><button type="button" aria-label="Close" className="icon" onClick={onClose}>×</button></header>
    {target&&<p className="notice">{target.outstandingAmount?'Outstanding '+money(target.outstandingAmount,target.currency):'Payment in '+target.currency}</p>}
    {fields.filter(f=>!(row&&section==='subscriptions'&&['amount','currency'].includes(f.name))).map(f=>{
      const initial=row?.[f.name]??(f.name==='frequency'?row?.recurrence?.frequency??'Once':f.name==='periodStart'?today.slice(0,7)+'-01':f.name==='periodEnd'?nextMonth.toISOString().slice(0,10):f.type==='date'&&!f.optional?today:f.type==='currency'&&!f.optional?currency:'')
      return <label key={f.name}>{f.label}{f.optional&&<small>optional</small>}
      {f.options?<select name={f.name} defaultValue={initial||f.options[0]}>{f.options.map(v=><option key={v}>{v}</option>)}</select>:
       f.type==='category'||f.type==='asset'?<select name={f.name} required={!f.optional} defaultValue={initial}><option value="">{f.optional?'None':'Choose one'}</option>{(refs[f.type]??[]).map(r=><option key={r.id} value={r.id}>{r.name}</option>)}</select>:
       <input name={f.name} type={f.type==='date'?'date':'text'} inputMode={f.type==='money'?'decimal':undefined} required={!f.optional} pattern={f.type==='money'?'[0-9]+(\\.[0-9]{1,4})?':f.type==='currency'?'[A-Z]{3}':undefined} maxLength={f.type==='currency'?3:undefined} defaultValue={initial}/>}</label>
    })}
    {error&&<p role="alert" className="notice">{error}</p>}<footer><button type="button" className="secondary" onClick={onClose}>Cancel</button><button disabled={busy}>{busy?'Saving…':target?'Record payment':'Save'}</button></footer></form></dialog>
}
