import {localMinute,reminderInstant} from './reminderTime'
import {FormEvent,useState,useEffect,useRef} from 'react'
import {all,api,ApiError,Row,dayIn,money} from './api'
import {Field,forms,singular} from './forms'
import type {PendingPayments} from './pendingPayments'
import type {DocumentDraft} from './documentDrafts'
import {possibleDates} from './documentDrafts'

export type EditorState={section:string,row?:Row,target?:Row,targetKey?:string,assetId?:string,draft?:DocumentDraft,action?:'archive'|'cancel-reminder',reminderSource?:{sourceType:string,sourceId:string}}
export function Editor({editor,user,currency,pendingPayments,onSave,onClose}:{editor:EditorState,user:Row,currency:string,pendingPayments:PendingPayments,onSave:(created?:Row)=>void,onClose:()=>void}){
  const {section,row,target,targetKey,draft,action}=editor
  const [frequency,setFrequency]=useState(row?.premiumSchedule?.frequency??'None')
  const operationId=target && targetKey ? targetKey+":"+target.id : ""
  const [pending,setPending]=useState(()=>pendingPayments.get(operationId))
  const fields:Field[]=action?[]:target?[{name:'amount',label:'Payment amount',type:'money'},{name:'paymentDate',label:'Payment date',type:'date'},{name:'paymentMethodId',label:'Payment method',type:'method',optional:true}]:
    section==='new-installment'?[{name:'dueDate',label:'Due date',type:'date'},{name:'principalDue',label:'Principal due',type:'money'},{name:'interestDue',label:'Interest due',type:'money'}]:
    section==='subscription-price'?[{name:'amount',label:'New amount',type:'money'},{name:'currency',label:'Currency',type:'currency'},{name:'effectiveFrom',label:'Effective from',type:'date'}]:
    section==='subscription-cancel'?[{name:'effectiveDate',label:'Cancellation date',type:'date'}]:
    section==='new-reminder'?[{name:'scheduledAt',label:'Scheduled time ('+user.timezone+')',type:'datetime-local'},{name:'channel',label:'Delivery channel',options:['in_app','email']}]:
    section==='reminders'?[{name:'scheduledAt',label:'Scheduled time ('+user.timezone+')',type:'datetime-local'}]:forms[section]
  const [refs,setRefs]=useState<Record<string,Row[]>>({}),[error,setError]=useState(''),[busy,setBusy]=useState(false)
  const dialog=useRef<HTMLDialogElement>(null)
  const [invalidField,setInvalidField]=useState<string>()
  const [duplicate,setDuplicate]=useState('')
  useEffect(()=>{
    const input=invalidField&&dialog.current?.querySelector('form')?.elements.namedItem(invalidField)
    if(input instanceof HTMLElement)input.focus()
  },[invalidField])
  useEffect(()=>{
    dialog.current?.showModal()
    const resources={category:'/categories',method:'/payment-methods',asset:'/assets'}
    const choices=fields.map(async field=>{
      const type=field.type
      if(type!=='category'&&type!=='method'&&type!=='asset')return
      const current=row?.[field.name]
      const path=resources[type]+(type==='asset'||current?'':'?active=true')
      const records=await all(path)
      return [type,records.filter(record=>record.active!==false||record.id===current)] as const
    })
    Promise.all(choices).then(entries=>setRefs(Object.fromEntries(entries.filter(entry=>entry!==undefined)))).catch(e=>setError(e.message))
  },[])
  const canLinkDocuments=!action&&!target&&['bills','expenses','maintenance','warranties'].includes(section)
  const initialLinks:string[]=draft?[draft.documentId]:row?.documentIds??[]
  const [selectedLinks,setLinks]=useState<string[]>(initialLinks)
  const [showLinks,setShowLinks]=useState(false)
  const [documents,setDocuments]=useState<Row[]>()
  useEffect(()=>{
    if(!showLinks||documents)return
    let active=true
    all('/documents').then(items=>{if(active)setDocuments(items.filter(item=>item.contentHash))})
      .catch(reason=>{if(active)setError(reason.message)})
    return ()=>{active=false}
  },[showLinks,documents])
  async function submit(event:FormEvent<HTMLFormElement>){
    event.preventDefault();setBusy(true);setError('');setInvalidField(undefined)
    const values:Row=Object.fromEntries(new FormData(event.currentTarget));for(const k of Object.keys(values))if(values[k]==='')delete values[k]
    try{
      if(target&&targetKey){
        const operation=pendingPayments.get(operationId) ?? {
          payload:{...values,[targetKey]:target.id,currency:target.currency},
          key:crypto.randomUUID()
        }
        pendingPayments.set(operationId,operation)
        try {
          await api('/payments','POST',operation.payload,operation.key)
          pendingPayments.delete(operationId)
        } catch (error) {
          if (error instanceof ApiError && [400,404,409,422].includes(error.status)) {
            pendingPayments.delete(operationId)
            setPending(undefined)
          } else {
            setPending(operation)
          }
          throw error
        }
      }else{
        if(action&&row){
          const record='/'+section+'/'+row.id
          if(action==='cancel-reminder')await api(record,'DELETE')
          else await api(record+'/archive','POST')
          onSave()
          return
        }
        if(section==='bills'){
          if(!row){
            const {frequency,nextDueDate}=values
            values.recurrence=frequency==='Once'?null:{frequency,interval:1,timeZone:user.timezone,
              ...(['monthly','yearly'].includes(frequency)?{dayOfMonth:Number(nextDueDate.slice(8,10))}:{}),
              ...(frequency==='yearly'?{monthOfYear:Number(nextDueDate.slice(5,7))}:{})}
          }
          delete values.frequency
        }
        if(canLinkDocuments&&(draft||selectedLinks.length!==initialLinks.length||selectedLinks.some(id=>!initialLinks.includes(id)))){
          values.documentIds=selectedLinks
        }
        for(const field of fields.filter(field=>field.type==='lines')){
          const edited=String(values[field.name]??'')
          if(edited===(row?.[field.name]??[]).join('\n'))delete values[field.name]
          else values[field.name]=edited.split(/\r?\n/).map(line=>line.trim()).filter(Boolean)
        }
        if(section==='insurance-policies'){
          const {coverageDescription,premiumFrequency,premiumAmount,premiumCurrency,premiumDueDate}=values
          if(coverageDescription)values.coverage={description:coverageDescription}
          else if(row?.coverage)values.coverage=null
          if(premiumFrequency!=='None'){
            if(!premiumAmount||!premiumCurrency||!premiumDueDate)throw new Error('Enter an amount, currency, and due date for the premium.')
            const existing=row?.premiumSchedule
            const interval=premiumFrequency==='custom'?Number(values.premiumDays):existing?.frequency===premiumFrequency?existing.interval:1
            if(!Number.isInteger(interval)||interval<1||interval>1000)throw new Error('Enter a whole number of days from 1 to 1,000.')
            const unchanged=existing?.interval===interval&&existing?.frequency===premiumFrequency&&existing.amount===premiumAmount&&existing.currency===premiumCurrency&&existing.nextDueDate===premiumDueDate
            if(!unchanged)values.premiumSchedule={frequency:premiumFrequency,amount:premiumAmount,currency:premiumCurrency,nextDueDate:premiumDueDate,interval,timeZone:existing?.timeZone??user.timezone}
          }else if(row?.premiumSchedule)values.premiumSchedule=null
          for(const key of ['premiumDays','coverageDescription','premiumFrequency','premiumAmount','premiumCurrency','premiumDueDate'])delete values[key]
        }
        if(section==='categories'&&!row)values.type='expense'
        let path='/'+section+(row?'/'+row.id:'')
        if(section==='warranties'){if(!row)path='/assets/'+editor.assetId+'/warranties';delete values.assetId}
        if(section==='new-installment'){
          await api('/loans/'+row?.id+'/installments','POST',values)
          onSave()
          return
        }
        if(section==='subscription-price'){
          await api('/subscriptions/'+row?.id,'PATCH',{newPrice:values})
          onSave()
          return
        }
        if(section==='subscription-cancel'){
          await api('/subscriptions/'+row?.id+'/cancel','POST',values)
          onSave()
          return
        }
        if(values.scheduledAt)values.scheduledAt=reminderInstant(values.scheduledAt,user.timezone)
        if(section==='new-reminder'){
          await api('/reminders','POST',{...editor.reminderSource,...values})
          onSave()
          return
        }
        if(row){
          if(section==='categories'||section==='payment-methods')values.active=values.active==='Active'
          for(const field of fields){
            const key=field.name
            if(field.type!=='lines'&&editorFields.some(visible=>visible.name===key)&&field.optional&&values[key]===undefined&&row[key]!=null)values[key]=null
            if(JSON.stringify(values[key])===JSON.stringify(row[key]))delete values[key]
          }
        }
        if(draft&&section==='expenses'&&selectedLinks.includes(draft.documentId)){
          const signature=JSON.stringify(values)
          if(duplicate!==signature){
            path+='?checkInvoice=true'
            const day=encodeURIComponent(values.expenseDate)
            const expenses=await all('/expenses?from='+day+'&to='+day)
            const decimal=(amount:string)=>amount.replace(/^0+(?=\d)/,'').replace(/(\.\d*?)0+$/,'$1').replace(/\.$/,'')
            if(expenses.some(item=>item.documentIds?.includes(draft.documentId)&&item.currency===values.currency&&
              decimal(item.amount)===decimal(values.amount))){
              setDuplicate(signature)
              setError('An expense with this invoice, date and amount already exists. Save again only if this is a separate purchase.')
              return
            }
          }
        }
        const response=await api(path,row?'PATCH':'POST',values).catch(reason=>{
          if(reason instanceof ApiError&&reason.code==='DUPLICATE_INVOICE_EXPENSE')setDuplicate(JSON.stringify(values))
          throw reason
        })
        onSave(response.data)
        return
      }
      onSave()
    }catch(e){setError((e as Error).message);if(e instanceof ApiError)setInvalidField(e.field)}finally{setBusy(false)}
  }
  const visibleFields:Field[]=fields.flatMap(f=>{
    if(f.name!=='premiumFrequency')return [f]
    const choices=user.supportsCustomPremiumDays||row?.premiumSchedule?.frequency==='custom'?[...f.options!,'custom']:f.options
    const days:Field={name:'premiumDays',label:'Repeat every (days)'}
    return frequency==='custom'?[{...f,options:choices},days]:[{...f,options:choices}]
  })
  const editorFields=visibleFields.filter(f=>!(row&&section==='subscriptions'&&['amount','currency'].includes(f.name))&&!(section==='warranties'&&f.name==='assetId')&&!(row&&section==='bills'&&f.name==='frequency')&&!(row&&section==='expenses'&&f.name==='status'&&row.status!=='pending')&&(f.name!=='active'||Boolean(row)))
  const today=dayIn(user.timezone),nextMonth=new Date(today.slice(0,7)+'-01T12:00:00Z');nextMonth.setUTCMonth(nextMonth.getUTCMonth()+1)
  const title=action==='archive'?'Archive '+singular[section]:action==='cancel-reminder'?'Cancel reminder':draft?(section==='bills'?'Review bill draft':'Review purchase draft'):target?'Record payment':section==='new-installment'?'Add installment':section==='subscription-price'?'Change subscription price':
    section==='subscription-cancel'?'Cancel subscription':section==='new-reminder'?'Schedule reminder':(row?'Edit ':'New ')+singular[section]
  return <dialog className={editorFields.length>4?'wide-editor':''} aria-labelledby="editor-title" ref={dialog} onCancel={event=>{if(busy)event.preventDefault();else onClose()}}><form onSubmit={submit} onChange={()=>{if(duplicate){setDuplicate('');setError('')}}}><header><h2 id="editor-title">{title}</h2><button type="button" aria-label="Close" className="icon" disabled={busy} onClick={onClose}>×</button></header>
    {target&&<p className="notice">{target.outstandingAmount?'Outstanding '+money(target.outstandingAmount,target.currency):'Payment in '+target.currency}</p>}
    {draft&&<div className="draft-context"><strong>{draft.values.description||draft.values.provider||draft.fileName}</strong>
      <small>{draft.section==='expenses'?'Pending expenses stay out of spending totals until you mark them completed.':'Check the amount due and payment deadline before saving.'}</small>
      {draft.printedDate&&!draft.values.expenseDate&&!draft.values.nextDueDate&&<>
        <small>{draft.section==='bills'?'Due date':'Invoice date'} as printed: {draft.printedDate}. Check the original before choosing a date.</small>
        <div className="actions">{possibleDates(draft.printedDate).map(day=>
          <button key={day} type="button" className="secondary" disabled={busy} onClick={event=>{
            const field=event.currentTarget.form?.elements.namedItem(draft.section==='bills'?'nextDueDate':'expenseDate')
            if(field instanceof HTMLInputElement){
              field.value=day
              setDuplicate('')
              setError('')
              field.focus()
            }
          }}>{new Date(day+'T00:00:00Z').toLocaleDateString('en-GB',{day:'numeric',month:'long',year:'numeric',timeZone:'UTC'})}</button>)}</div>
      </>}</div>}
    {action&&<p>{action==='archive'?'This record will move to the archive. Its history will still be available.':'This reminder will stop sending notifications.'}</p>}
    {pending&&<p role="status">Retry the original payment to confirm its outcome.</p>}
    <fieldset key={pending?.key??"new"} disabled={Boolean(pending)||busy} className="editor-fields">
    {editorFields.map(f=>{
      const premiumKeys:Record<string,string>={premiumFrequency:'frequency',premiumAmount:'amount',premiumCurrency:'currency',premiumDueDate:'nextDueDate'}
      const initial=f.name==='effectiveDate'&&row?.cancelOn?row.cancelOn:f.name==='coverageDescription'?row?.coverage?.description??'':premiumKeys[f.name]?row?.premiumSchedule?.[premiumKeys[f.name]]??'':f.name==='active'?(row?.active===false?'Inactive':'Active'):pending?.payload[f.name]??draft?.values[f.name]??(section==='subscription-price'&&f.name==='amount'?row?.currentPrice?.amount:row?.[f.name])??(f.name==='frequency'?row?.recurrence?.frequency??'Once':f.name==='periodStart'?today.slice(0,7)+'-01':f.name==='periodEnd'?nextMonth.toISOString().slice(0,10):f.type==='date'&&!f.optional?today:f.type==='currency'&&!f.optional?currency:'')
      const options=row&&section==='expenses'&&f.name==='status'?['pending','completed','cancelled']:f.options
      return <label key={f.name} className={f.type==='lines'||f.name==='description'?'full-field':''}><span>{f.label}{f.optional&&<small>optional</small>}</span>
      {f.type==='datetime-local'?<input type="datetime-local" name={f.name} required defaultValue={initial?localMinute(Date.parse(initial),user.timezone):''}/>:
       f.name==='premiumDays'?<input type="number" required min={1} max={1000} step={1} name={f.name} defaultValue={row?.premiumSchedule?.frequency==='custom'?row.premiumSchedule.interval:''}/>:
       options?<select onChange={f.name==='premiumFrequency'?e=>setFrequency(e.target.value):undefined} name={f.name} defaultValue={initial||options[0]}>{options.map(v=><option key={v} value={v}>{v==='custom'?'Custom (days)':v==='in_app'?'In app':v==='email'?'Email':v}</option>)}</select>:
       f.type==='category'||f.type==='asset'||f.type==='method'?<select key={refs[f.type]?'loaded':'initial'} name={f.name} required={!f.optional} defaultValue={initial}><option value="">{f.type==='method'&&!refs.method?'Loading payment methods...':f.optional?'None':'Choose one'}</option>{initial&&!refs[f.type]?.some(record=>record.id===initial)&&<option value={initial}>Previously selected {f.label.toLowerCase()}</option>}{(refs[f.type]??[]).map(r=><option key={r.id} value={r.id}>{r.name}{r.active===false?' (inactive)':''}</option>)}</select>:
       f.type==='lines'?<textarea name={f.name} rows={3} defaultValue={(row?.[f.name]??[]).join('\n')}/>:<input name={f.name} type={f.type==='date'?'date':'text'} inputMode={f.type==='money'?'decimal':undefined} required={!f.optional} pattern={f.type==='money'?'[0-9]+(\\.[0-9]{1,4})?':f.type==='currency'?'[A-Z]{3}':undefined} maxLength={f.type==='currency'?3:undefined} defaultValue={initial}/>}</label>
    })}
    {canLinkDocuments&&<details onToggle={event=>setShowLinks(event.currentTarget.open)}>
      <summary>Linked documents ({selectedLinks.length})</summary>
      {documents===undefined?<p role="status">Loading documents…</p>:<>
        {!documents.length&&!selectedLinks.length&&<p>No uploaded documents yet.</p>}
        {selectedLinks.filter(id=>!documents.some(doc=>doc.id===id)).map(id=><label key={id}><span>
          <input type="checkbox" className="settings-checkbox" checked onChange={()=>setLinks(ids=>ids.filter(value=>value!==id))}/> Previously linked document</span></label>)}
        {documents.map(doc=><label key={doc.id}><span><input type="checkbox" className="settings-checkbox"
          checked={selectedLinks.includes(doc.id)} onChange={()=>setLinks(ids=>ids.includes(doc.id)?ids.filter(value=>value!==doc.id):[...ids,doc.id])}/> {doc.fileName}</span></label>)}
      </>}
    </details>}
    </fieldset>
    {error&&<p role="alert" className="notice">{error}</p>}<footer><button type="button" className="secondary" disabled={busy} onClick={onClose}>{section==='subscription-cancel'?'Close':'Cancel'}</button><button disabled={busy}>{busy?'Saving…':duplicate?'Save separate expense':action==='cancel-reminder'?'Confirm cancellation':action==='archive'?'Confirm archive':target?(pending?'Retry payment':'Record payment'):section==='subscription-cancel'?'Confirm cancellation':'Save'}</button></footer></form></dialog>
}
