import {useEffect,useState,useRef} from 'react'
import type {FormEvent} from 'react'
import {all,api,ApiError,money} from './api'
import type {Row} from './api'
import {buildDocumentDraft,invoicePurchases} from './documentDrafts'
import type {DocumentDraft} from './documentDrafts'
import {receiptAttachments} from './emailAttachments'

const sourcePaths:Record<string,string>={document:'documents',bill:'bills',expense:'expenses',obligation:'obligations',warranty:'warranties'}
const sourceKinds:Record<string,string>={bill:'Bill',obligation:'Payment due',expense:'Expense',warranty:'Warranty',document:'Document'}

function LedgerSource({source,close}:{source:Row,close:()=>void}){
  const date=source.dueDate??source.nextDueDate??source.expenseDate??source.endDate
  const kind=sourceKinds[source.sourceKind]??'Record'
  return <section className="ledger-source" aria-label="Source details">
    <small>{kind} · Current record</small>
    <h3>{source.provider??source.merchant??source.name??source.sourceLabel}</h3>
    {source.description&&<p>{source.description}</p>}
    {typeof source.coverage==='string'&&<p>{source.coverage}</p>}
    {source.status&&<p>{source.status.replaceAll('_',' ')}</p>}
    {source.currency&&source.outstandingAmount!=null&&<p><strong>{money(source.outstandingAmount,source.currency)} outstanding</strong></p>}
    {source.amountDue!=null&&source.currency&&<p>{money(source.paidAmount??'0',source.currency)} paid of {money(source.amountDue,source.currency)}</p>}
    {source.amount!=null&&source.currency&&<p>{source.sourceKind==='bill'?'Expected amount':'Amount'} · {money(source.amount,source.currency)}</p>}
    {date&&<p>{source.sourceKind==='expense'?'Purchased':source.sourceKind==='warranty'?'Coverage ends':'Due'} {new Date(date+'T00:00:00Z').toLocaleDateString('en-GB',{day:'numeric',month:'short',year:'numeric',timeZone:'UTC'})}</p>}
    <button onClick={close} className="secondary">Close source</button>
  </section>
}

function AssistantAnswer({message}:{message:Row}){
  const citation=message.citations?.[0]
  if(message.citations?.length===1&&citation.type==='obligation'){
    const prefix='Matching evidence from your records:\n'+citation.label+' — '+citation.label+' due '
    const fields=message.content.startsWith(prefix)&&message.content.slice(prefix.length).match(
      /^(\d{4}-\d{2}-\d{2}) outstanding balance ([A-Z]{3}) (\d+(?:\.\d+)?) ([a-z_]+)$/)
    if(fields){
      const [,date,currency,amount,status]=fields
      const deadline=new Date(date+'T00:00:00Z').toLocaleDateString('en-IN',{day:'numeric',month:'short',year:'numeric',timeZone:'UTC'})
      return <p><strong>{money(amount,currency)} outstanding</strong> for {citation.label}<br/>
        Due {deadline} · {status.replaceAll('_',' ')}</p>
    }
  }
  return <p className="document-output">{message.content}</p>
}

function useRequest(){
  const [busy,setBusy]=useState(false),[error,setError]=useState('')
  async function run(action:()=>Promise<void>){
    setBusy(true);setError('')
    try{await action()}catch(reason){setError((reason as Error).message)}
    finally{setBusy(false)}
  }
  return {busy,error,run,setError}
}

export function DocumentsPanel({selected,onSelect,onDraft}:{selected:string,onSelect:(id:string)=>void,onDraft:(draft:DocumentDraft)=>void}){
  const [docs,setDocs]=useState<Row[]>([]),[doc,setDoc]=useState<Row>(),[extractions,setExtractions]=useState<Row[]>([])
  const [job,setJob]=useState<Row|null>(null)
  const [filters,setFilters]=useState('')
  const [existingUpload,setExistingUpload]=useState('')
  const [revision,refresh]=useState(0)
  const {busy,error,run,setError}=useRequest()
  useEffect(()=>{
    let active=true
    void run(async()=>{
      const [items,detail,reviews,processing]=await Promise.all([
        all('/documents'+(filters?'?'+filters:'')),selected?api('/documents/'+selected):null,selected?all('/documents/'+selected+'/extractions'):[],
        selected?api('/documents/'+selected+'/processing-status'):null
      ])
      if(active){setDocs(items);setDoc(detail?.data);setExtractions(reviews);setJob(processing?.data??null)}
    })
    return ()=>{active=false}
  },[selected,revision,filters])
  useEffect(()=>{
    if(!doc||doc.archivedAt||doc.id!==selected||!['uploaded','processing'].includes(doc.status))return
    const timer=setTimeout(()=>refresh(n=>n+1),4000)
    return ()=>clearTimeout(timer)
  },[doc,selected,revision])
  const [attachments,setAttachments]=useState<File[]>([])
  type ImportRow={name:string,status:string,id?:string}
  const [batch,setBatch]=useState<ImportRow[]>([])
  const [uploading,setUploading]=useState(false)
  const waitingForExtraction=docs.some(item=>!item.archivedAt&&['uploaded','processing'].includes(item.status))
  useEffect(()=>{
    if(!waitingForExtraction||uploading)return
    let active=true
    const timer=setTimeout(async()=>{
      try{
        const updated=await all('/documents'+(filters?'?'+filters:''))
        if(active)setDocs(updated)
      }catch{if(active)setError('Could not refresh the document list. Reopen Documents to retry.')}
    },5000)
    return ()=>{active=false;clearTimeout(timer)}
  },[docs,filters,waitingForExtraction,uploading])
  const activeUpload=useRef<AbortController|null>(null)
  useEffect(()=>()=>{activeUpload.current?.abort()},[])
  function upload(event:FormEvent<HTMLFormElement>){
    event.preventDefault()
    const form=event.currentTarget
    const files=new FormData(form).getAll('file').filter((file):file is File=>file instanceof File)
    submitFiles(files,()=>form.reset())
  }
  async function storeFile(file:File,library:Row[],signal:AbortSignal){
      signal.throwIfAborted()
      const mimeType=file.type
      if(!file.size)throw new Error('The file is empty.')
      if(!['application/pdf','image/jpeg','image/png'].includes(mimeType))throw new Error('Choose a PDF, JPEG, or PNG file.')
      // Look for same-sized files first so a large unsupported upload can
      // receive server-side size validation before it is read into memory.
      const matches=library.filter(item=>item.contentHash&&Number(item.sizeBytes)===file.size)
      const startUpload=()=>api('/documents/upload-session','POST',{fileName:file.name,mimeType,sizeBytes:file.size})
      const session=matches.length?undefined:await startUpload()
      const checksum=await crypto.subtle.digest('SHA-256',await file.arrayBuffer())
      signal.throwIfAborted()
      const contentHash=Array.from(new Uint8Array(checksum),byte=>byte.toString(16).padStart(2,'0')).join('')
      const original=matches.find(item=>item.contentHash===contentHash)
      if(original)return {id:original.id,existing:true}
      const {data}=session??await startUpload()
      const sent=await fetch(data.uploadUrl,{method:'PUT',headers:data.uploadHeaders,body:file})
      if(!sent.ok)throw new Error('Upload failed. Check storage settings and try again.')
      try{
        await api('/documents/'+data.documentId+'/complete','POST',{contentHash})
      }catch(reason){
        if(!(reason instanceof ApiError)||reason.status!==409)throw reason
        // The matching document might be archived or newly uploaded in another tab.
        const libraries=await Promise.all([all('/documents'),all('/documents?archived=true')])
        const existing=libraries.flat().find(item=>item.contentHash===contentHash)
        if(!existing)throw reason
        library.push(existing)
        return {id:existing.id,existing:true}
      }
      library.push({id:data.documentId,sizeBytes:file.size,contentHash})
      return {id:data.documentId,existing:false}
  }
  function submitFiles(files:File[],reset:()=>void){
    if(activeUpload.current||!files.length)return
    if(files.length>10){setError('Choose up to 10 documents at once.');return}
    const controller=new AbortController()
    activeUpload.current=controller
    setUploading(true)
    setExistingUpload('')
    const multiple=files.length>1
    const rows:ImportRow[]=files.map(file=>({name:file.name,status:'Waiting'}))
    setBatch(multiple?rows:[])
    void run(async()=>{
      try{
        const library=(await Promise.all([filters?all('/documents'):docs,all('/documents?archived=true')])).flat()
        for(const [i,file] of files.entries()){
          if(controller.signal.aborted)break
          if(multiple){rows[i]={name:file.name,status:'Uploading…'};setBatch([...rows])}
          try{
            const {id,existing}=await storeFile(file,library,controller.signal)
            if(multiple)rows[i]={name:file.name,id,status:existing?'Already in library':'Uploaded'}
            else if(!controller.signal.aborted){
              setUploaded(id);onSelect(id)
              if(existing)setExistingUpload(id)
            }
          }catch(reason){
            if(!multiple)throw reason
            rows[i]={name:file.name,status:(reason as Error).message}
          }
          if(multiple)setBatch([...rows])
        }
        reset()
        if(!controller.signal.aborted)refresh(n=>n+1)
      }catch(reason){
        setBatch([])
        throw reason
      }finally{
        activeUpload.current=null
        setUploading(false)
      }
    })
  }
  const current=doc?.id===selected?doc:undefined
  const pendingReview=docs.filter(item=>!item.archivedAt&&item.status==='needs_review')
  const nextReview=pendingReview.find(item=>item.id!==selected)
  function openForReview(id:string){
    setUploaded(id)
    onSelect(id)
    refresh(n=>n+1)
  }
  const confirmed=extractions[0]?.status==='confirmed'?extractions[0]:undefined
  const latest=extractions[0]
  const reviewed=latest?.corrections?.text??latest?.result?.text??''
  const purchases=current&&typeof reviewed==='string'?invoicePurchases(reviewed,current.id,current.fileName):[]
  const purchase=buildDocumentDraft('expenses',selected,current?.fileName??'',{text:reviewed})
  const bill=buildDocumentDraft('bills',selected,current?.fileName??'',{text:reviewed})
  const suggestsBill=Boolean(bill.values.nextDueDate||bill.values.provider||bill.values.amount)
  const suggestsPurchase=Boolean(purchase.values.merchant||purchase.values.description||purchase.values.amount)
  const detailHeading=useRef<HTMLHeadingElement>(null)
  const [uploaded,setUploaded]=useState('')
  useEffect(()=>{
    if(current&&current.id===uploaded){
      detailHeading.current?.focus()
      setUploaded('')
    }
  },[current,uploaded])
  const path='/documents/'+selected
  function review(event:FormEvent<HTMLFormElement>,item:Row){
    event.preventDefault()
    const submitter=(event.nativeEvent as SubmitEvent).submitter
    const reject=submitter?.getAttribute('value')==='reject'
    const fields=new FormData(event.currentTarget)
    const text=String(fields.get('reviewText')??'')
    const structured=String(fields.get('corrections')??'').trim()
    void run(async()=>{
      let corrections
      if(!reject&&fields.has('reviewText')&&text!==item.result.text){
        if(!text.trim())throw new Error('Enter the reviewed text or reject this extraction.')
        corrections={text}
      }else if(!reject&&structured){
        try{corrections=JSON.parse(structured)}catch{throw new Error('Corrections must be a JSON object.')}
        if(!corrections||typeof corrections!=='object'||Array.isArray(corrections))throw new Error('Corrections must be a JSON object.')
      }
      await api(path+'/extractions/'+item.id+'/'+(reject?'reject':'confirm'),'POST',reject?{}:{corrections})
      refresh(n=>n+1)
    })
  }
  return <>
    <form className="document-intake" onSubmit={upload}><label>PDF or image<small>Choose up to 10 receipts, invoices or statements. Review each before saving.</small><input aria-label="PDF or image" type="file" name="file" multiple disabled={uploading} required accept="application/pdf,image/jpeg,image/png"/></label>
      <div><button disabled={busy||uploading}>Upload document</button></div></form>
    {batch.length>0&&<section aria-label="Import results" className="import-results">
      <p role="status">{uploading?'Uploading documents… Stay on this page.':'Upload finished. Open each document to review its details.'}</p>
      {batch.map((item,i)=><div key={i}>
        <strong>{item.name}</strong><span>{item.status}</span>
        {item.id&&<button className="secondary" disabled={uploading||busy} onClick={()=>openForReview(item.id!)}>Review</button>}
      </div>)}
      {!uploading&&<button className="link" onClick={()=>setBatch([])}>Dismiss results</button>}
    </section>}
    <details className="activity-filters"><summary>Import from a saved email</summary>
      <p>Choose an .eml file up to 20 MB. Your browser reads it locally. Only the attachment you select is uploaded.</p>
      <label>Saved email<input type="file" accept=".eml,message/rfc822" disabled={busy} onChange={event=>{
        const file=event.target.files?.[0]
        event.target.value=''
        setAttachments([])
        if(file)void run(async()=>setAttachments(await receiptAttachments(file)))
      }}/></label>
      {attachments.length>0&&<div className="library-list">
        {attachments.map((file,i)=><button key={i} className="secondary" disabled={busy||uploading}
          onClick={()=>submitFiles([file],()=>setAttachments(list=>list.filter(item=>item!==file)))}>
          <span>Upload</span><strong>{file.name}</strong><small>{Math.ceil(file.size/1024)} KB</small>
          <b aria-hidden="true">›</b></button>)}
        <button className="link" disabled={busy} onClick={()=>setAttachments([])}>Clear attachments</button>
      </div>}
    </details>
    <details className="activity-filters"><summary>Find documents</summary>
      <form onSubmit={event=>{
        event.preventDefault()
        const params=new URLSearchParams()
        for(const [key,value] of new FormData(event.currentTarget))if(typeof value==='string'&&value.trim())params.set(key,value.trim())
        setFilters(params.toString());onSelect('')
      }} onReset={()=>{setFilters('');onSelect('')}}>
        <label>File name contains<input name="fileName"/></label>
        <label>Processing status<select name="status"><option value="">All statuses</option>
          {['pending_upload','uploaded','processing','needs_review','processed','failed'].map(status=><option key={status} value={status}>{status.replaceAll('_',' ')}</option>)}
        </select></label>
        <label>Uploaded from<input type="date" name="from"/></label><label>Uploaded through<input type="date" name="to"/></label>
        <label>Library<select name="archived"><option value="false">Active documents</option><option value="true">Archived documents</option></select></label>
        <div className="actions"><button>Find documents</button><button type="reset" className="secondary">Clear search</button></div>
      </form>
    </details>
    {filters&&!docs.length&&!busy&&<p className="empty">No matching documents.</p>}
    {!selected&&(pendingReview.length>0||waitingForExtraction)&&<aside className="review-queue" aria-label="Document review">
      <div><strong>{pendingReview.length} ready to review</strong>
        <small>{waitingForExtraction?'More documents are processing. This list updates automatically.':'Check extracted text before using it in Assistant.'}</small></div>
      {nextReview&&<button disabled={busy||uploading} onClick={()=>openForReview(nextReview.id)}>Start review</button>}
    </aside>}
    <label className="library-choice">Document<select aria-label="Document" value={selected} onChange={event=>onSelect(event.target.value)}>
      <option value="">Choose a document</option>
      {selected&&!docs.some(item=>item.id===selected)&&<option value={selected}>{current?.fileName??'Cited document'}</option>}
      {docs.map(item=><option key={item.id} value={item.id}>{item.fileName}</option>)}
    </select></label>
    {!selected&&docs.length>0&&<section className="library-list">
      <h2>{filters?'Matching documents':'Your documents'} ({docs.length})</h2>
      {docs.slice(0,8).map(item=><button key={item.id} className="secondary" onClick={()=>openForReview(item.id)}>
        <span>{/\.pdf$/i.test(item.fileName)?'PDF':'IMG'}</span>
        <strong>{item.fileName}</strong>
        <small>{item.archivedAt?'Archived':item.status?.replaceAll('_',' ')}</small>
        <b aria-hidden="true">›</b>
      </button>)}
      {docs.length>8&&<p>Showing 8 files. Use Find documents or the list above to open another file.</p>}
    </section>}
    {current&&existingUpload===current.id&&<p className="notice" role="status">This file is already in your library. Your existing document is open below.</p>}
    {current&&<section className="document-detail"><header><div><h2 ref={detailHeading} tabIndex={-1}>{current.fileName}</h2>
      {current.archivedAt?<p>Archived document</p>:<p className="muted">{confirmed?'Ready to use in Assistant':latest?.status==='needs_review'?'Check the text before using it in Assistant':current.status.replaceAll('_',' ')}</p>}</div>
      <div className="actions">
        {!['pending_upload','cancelled'].includes(current.status)&&<button disabled={busy} onClick={()=>void run(async()=>{
          const {data}=await api(path+'/download')
          window.location.assign(data.downloadUrl)
        })} className="secondary">Download</button>}
        {!current.archivedAt&&['uploaded','failed'].includes(current.status)&&<button disabled={busy} onClick={()=>void run(async()=>{await api(path+'/process','POST',{});refresh(n=>n+1)})}>Process document</button>}
      </div></header>
      {!current.archivedAt&&<details key={current.id}><summary>Archive document</summary>
        <p>The original and its existing citations stay available in your archive.</p>
        <button disabled={busy} className="secondary" onClick={()=>void run(async()=>{
          await api(path+'/archive','POST',{});onSelect('');refresh(value=>value+1)
        })}>Confirm archive</button>
      </details>}
      {job&&job.status!=='complete'&&<p role="status">{job.status==='failed'
        ?(job.errorCode==='UNREADABLE_DOCUMENT'?'Extraction failed. Upload a readable copy.':'Extraction failed. You can try processing again.')
        :job.retryAt?'Processing will retry at '+new Date(job.retryAt).toLocaleTimeString()
        :job.status==='complete'?'Extraction complete.':'Queued for extraction.'} Attempts: {job.attempts}</p>}
      {!current.archivedAt&&(confirmed||latest?.status==='needs_review')&&purchases.length>0&&<section className="invoice-review">
        <h3>Purchases and fees found</h3>
        <p className="muted">{!confirmed?'These suggestions come from the original text. Confirm your edits below to update them.':purchases[0]?.breakdown?'Review the full invoice as one expense. The total includes the adjustments below.':'Review each expense separately. Only entries you save go into your ledger.'}</p>
        {purchases.map((draft,index)=><article key={index}>
          <div><strong>{draft.values.description}</strong>
            {draft.breakdown&&<dl className="receipt-lines">{draft.breakdown.map((item,i)=>
              <div key={i}><dt>{item.label}</dt><dd>{money(item.amount,draft.values.currency)}</dd></div>)}</dl>}
            <small>{[draft.values.merchant,draft.printedDate&&'Invoice date '+draft.printedDate].filter(Boolean).join(' · ')}</small>
            {draft.warranty&&<small className="coverage-note">{draft.warranty}</small>}</div>
          <b>{money(draft.values.amount,draft.values.currency)}</b>
          {confirmed&&<button className="secondary" onClick={()=>onDraft(draft)}>Review expense</button>}
        </article>)}
      </section>}
      {!current.archivedAt&&confirmed&&<div className="draft-choices">
        {!purchases.length&&suggestsPurchase&&<button onClick={()=>onDraft(purchase)}>Draft purchase</button>}
        {suggestsBill&&<button onClick={()=>onDraft(bill)}>Draft bill</button>}
        <details><summary>{purchases.length||suggestsPurchase||suggestsBill?'Other ways to use this document':'Create a record from this document'}</summary>
          <div className="actions">
            {(purchases.length>0||!suggestsPurchase)&&<button className="secondary" onClick={()=>onDraft(purchase)}>Draft purchase</button>}
            {!suggestsBill&&<button className="secondary" onClick={()=>onDraft(bill)}>Draft bill</button>}
          </div>
          <small>Use a purchase for something you bought. Use a bill for an amount you owe.</small>
        </details>
      </div>}
      {nextReview&&latest&&['confirmed','rejected'].includes(latest.status)&&
        <aside className="review-queue" aria-label="Document review">
          <div><strong>{pendingReview.length} more to review</strong><small>Next file · {nextReview.fileName}</small></div>
          <button disabled={busy||uploading} onClick={()=>openForReview(nextReview.id)}>Review next</button>
        </aside>}
      {extractions.map(item=><section className="extraction-review" key={item.id}><h3>Extraction · {item.status.replaceAll('_',' ')}</h3>
        {item.error&&<p>{String(item.error)}</p>}
        {typeof item.confidence?.meanWordScore==='number'&&<p className="muted">OCR word confidence: {item.confidence.meanWordScore}/100 across {item.confidence.scoredWords} recognized words.</p>}
        {(item.status!=='needs_review'||current.archivedAt)&&<details><summary>View extracted text</summary>
          <pre className="document-output">{item.corrections?.text??item.result?.text??'Open the original file to review this document.'}</pre></details>}
        {!current.archivedAt&&item.status==='needs_review'&&<form onSubmit={event=>review(event,item)}>
          {typeof item.result?.text==='string'?<label>Review extracted text<textarea name="reviewText" rows={7} maxLength={64000} defaultValue={item.result.text}/></label>:<><pre className="document-output">{JSON.stringify(item.result,null,2)}</pre><label>Corrections as JSON (optional)<textarea name="corrections" rows={4} maxLength={64000}/></label></>}
          <div className="actions"><button disabled={busy}>Confirm extraction</button>
            <button disabled={busy} className="secondary" value="reject" formNoValidate>Reject extraction</button></div>
        </form>}
      </section>)}
    </section>}
    {busy&&<p role="status">Working…</p>}{error&&<p role="alert" className="notice">{error}</p>}
  </>
}

export function AssistantPanel({onDocument}:{onDocument:(id:string)=>void}){
  const [conversations,setConversations]=useState<Row[]>([]),[selected,select]=useState(''),[messages,setMessages]=useState<Row[]>([])
  const [source,setSource]=useState<Row>(),[question,setQuestion]=useState('')
  const {busy,error,run}=useRequest()
  const base='/ai/conversations'
  const [archived,showArchived]=useState(false)
  const [title,setTitle]=useState('')
  const newThread=useRef('')
  const transcript=useRef<HTMLDivElement>(null)
  const composer=useRef<HTMLTextAreaElement>(null)
  useEffect(()=>{
    const log=transcript.current
    if(log)log.scrollTop=log.scrollHeight
  },[messages])
  async function createConversation(){
    const {data}=await api(base,'POST',title.trim()?{title:title.trim()}:{})
    newThread.current=data.id
    setTitle('')
    setConversations(items=>[data,...items])
    select(data.id)
    return data.id
  }
  useEffect(()=>{
    let active=true
    void run(async()=>{
      const rows=await all(base+'?archived='+archived+'&sort=updatedAt,desc')
      if(active)setConversations(rows)
    })
    return ()=>{active=false}
  },[archived])
  function switchLibrary(){
    select('');setQuestion('');setConversations([]);showArchived(value=>!value)
  }
  useEffect(()=>{
    let active=true
    setMessages([]);setSource(undefined)
    if(selected&&newThread.current===selected){
      newThread.current=''
      return
    }
    if(selected)void run(async()=>{const items=await all(base+'/'+selected+'/messages');if(active)setMessages(items)})
    return ()=>{active=false}
  },[selected])
  function ask(event:FormEvent<HTMLFormElement>){
    event.preventDefault()
    const related=(event.nativeEvent as SubmitEvent).submitter?.getAttribute('value')==='related'
    const content=(related?'Find related: ':'')+question.trim()
    if(archived||!question.trim()||busy||content.length>2000)return
    void run(async()=>{
      const conversation=selected||await createConversation()
      const {data}=await api(base+'/'+conversation+'/messages','POST',{content})
      setMessages(previous=>[...previous,{id:'question:'+data.id,role:'user',content},{id:data.id,role:'assistant',content:data.answer,citations:data.citations}])
      setQuestion('')
    })
  }
  function citation(item:Row){
    if(item.type==='document'){onDocument(item.id);return}
    const path=sourcePaths[item.type]
    if(path)void run(async()=>{
      setSource(undefined)
      const {data}=await api('/'+path+'/'+item.id)
      setSource({...data,sourceKind:item.type,sourceLabel:item.label})
    })
  }
  return <div className="assistant-workspace">
    <aside className="assistant-sidebar">
    <button className="secondary" disabled={busy} onClick={switchLibrary}>{archived?'Back to active conversations':'View archived conversations'}</button>
    {!archived&&<><label>New conversation title <small>optional</small><input maxLength={180} value={title} onChange={event=>setTitle(event.target.value)}/></label>
    <div className="actions"><button disabled={busy} onClick={()=>void run(async()=>{
      await createConversation()
      setQuestion('')
    })}>New conversation</button></div></>}
    <label>Conversation<select aria-label="Conversation" disabled={busy} value={selected} onChange={event=>{select(event.target.value);setQuestion('')}}>
      <option value="">Choose a conversation</option>
      {conversations.map(item=><option value={item.id} key={item.id}>{item.title||'Conversation'}</option>)}
    </select></label>
    {selected&&!archived&&<button className="secondary" disabled={busy} onClick={()=>void run(async()=>{
      await api(base+'/'+selected+'/archive','POST',{})
      setConversations(items=>items.filter(item=>item.id!==selected));select('');setQuestion('')
    })}>Archive conversation</button>}
    </aside>
    <div className="assistant-main">
    <div ref={transcript} className="assistant-transcript" role="log" aria-label="Conversation messages">
    {!messages.length&&!busy&&<div className="assistant-empty"><h2>Ask about your ledger</h2>
      <p>{archived?'Choose a conversation to read its messages.':'Search your bills, expenses and confirmed documents. Open a citation to check the source.'}</p>
      {!archived&&<div className="prompt-list">{['What is my electricity balance?','Show my warranty details'].map(prompt=>
        <button className="secondary" key={prompt} onClick={()=>{setQuestion(prompt);composer.current?.focus()}}>{prompt}</button>)}</div>}</div>}
    {messages.map(message=><article className={message.role==='user'?'message message-user':'message'} key={message.id}><h3>{message.role==='user'?'You':'LifeLedger'}</h3>
      <AssistantAnswer message={message}/>
      {message.citations?.map((item:Row)=><div key={item.type+':'+item.id}>
          <button className="link" disabled={busy} onClick={()=>citation(item)}>{item.type!=='document'&&sourceKinds[item.type]+' · '}{item.label}</button>
          {item.excerpt&&<details><summary>Cited passage</summary><blockquote className="document-output">{item.excerpt}</blockquote></details>}
        </div>)}
    </article>)}
    </div>
    {source&&<LedgerSource source={source} close={()=>setSource(undefined)}/>}
    {!archived&&<form className="assistant-composer" onSubmit={ask}><label>Question<textarea ref={composer} placeholder="Ask about a purchase, bill or warranty…" readOnly={busy} required rows={2} maxLength={2000} value={question} onChange={event=>setQuestion(event.target.value)}/></label>
      <div className="search-actions"><button disabled={busy||!question.trim()}>Ask assistant</button>
        <button className="secondary" value="related" disabled={busy||!question.trim()||question.trim().length>1986}>Find related records</button></div></form>}
    {busy&&<p role="status">Working…</p>}{error&&<p role="alert" className="notice">{error}</p>}
    </div>
  </div>
}
