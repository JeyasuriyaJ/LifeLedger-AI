import {useEffect,useState} from 'react'
import type {FormEvent} from 'react'
import {all,api} from './api'
import type {Row} from './api'

type Channels={inApp:boolean,email:boolean}
type Preferences={channels:Channels,byReminderType:Record<string,Channels>}
const types:Record<string,string>={bill:'Bills',subscription:'Subscriptions',insurancePremium:'Insurance premiums',loanInstallment:'Loan installments',warranty:'Warranties',maintenance:'Maintenance',budget:'Budgets'}

function ActiveSessions({timezone,logout}:{timezone:string,logout:()=>void}){
  const [revision,refresh]=useState(0)
  const [sessions,setSessions]=useState<Row[]>()
  const [error,setError]=useState('')
  const [busy,setBusy]=useState(false)
  useEffect(()=>{
    let active=true
    all('/auth/sessions').then(rows=>{
      if(active)setSessions(rows.filter(row=>!row.revokedAt&&Date.parse(row.expiresAt)>Date.now()))
    }).catch(reason=>{if(active)setError(reason.message)})
    return ()=>{active=false}
  },[revision])
  async function revoke(id?:string){
    setBusy(true);setError('')
    try{
      if(id){await api('/auth/sessions/'+id,'DELETE');refresh(value=>value+1)}
      else {await api('/auth/logout-all','POST');logout()}
    }catch(reason){setError((reason as Error).message)}
    finally{setBusy(false)}
  }
  const date=new Intl.DateTimeFormat('en-IN',{timeZone:timezone,dateStyle:'medium',timeStyle:'medium'})
  return <section aria-labelledby="active-sessions"><h2 id="active-sessions">Active sessions</h2>
    {error&&<p className="notice" role="alert">{error}</p>}
    {!sessions&&!error?<p role="status">Loading sessions…</p>:<ul className="records">{sessions?.map(row=><li key={row.id}>
      <div><strong>{row.current?'This session':'Other session'}</strong><small>Started {date.format(new Date(row.createdAt))}</small></div>
      <small>Expires {date.format(new Date(row.expiresAt))}</small>
      {!row.current&&<button className="secondary" disabled={busy} onClick={()=>void revoke(row.id)}>Revoke session</button>}
    </li>)}</ul>}
    <button className="secondary" disabled={busy} onClick={()=>void revoke()}>Sign out of all sessions</button>
  </section>
}

export function Settings({user,onProfile,logout}:{user:Row,onProfile:(profile:Row)=>void,logout:()=>void}){
  const [preferences,setPreferences]=useState<Preferences>()
  const [notice,setNotice]=useState('')
  const [error,setError]=useState('')
  const [busy,setBusy]=useState(false)
  useEffect(()=>{
    let active=true
    api('/notification-preferences').then(response=>{if(active)setPreferences(response.data)})
      .catch(reason=>{if(active)setError(reason.message)})
    return ()=>{active=false}
  },[])
  async function save(event:FormEvent<HTMLFormElement>,path:string,body:(fields:FormData)=>object,done:(data:Row)=>void){
    event.preventDefault()
    const fields=new FormData(event.currentTarget)
    setBusy(true)
    setNotice('')
    setError('')
    try{
      done((await api(path,'PATCH',body(fields))).data)
      setNotice('Settings saved.')
    }catch(reason){setError((reason as Error).message)}
    finally{setBusy(false)}
  }
  function checkboxes(key:string,label:string,values:Channels){
    return <fieldset key={key}><legend>{label}</legend>
      <label><span><input className="settings-checkbox" type="checkbox" name={key+'-inApp'} defaultChecked={values.inApp}/> In app</span></label>
      <label><span><input className="settings-checkbox" type="checkbox" name={key+'-email'} defaultChecked={values.email}/> Email</span></label>
    </fieldset>
  }
  return <>
    <form onSubmit={event=>save(event,'/users/me',fields=>({displayName:fields.get('displayName')}),onProfile)}>
      <h2>Profile</h2><label>Display name<input name="displayName" required maxLength={100} defaultValue={user.displayName}/></label>
      <label>Email address<input readOnly value={user.email}/></label>
      <div><button disabled={busy}>Save profile</button></div>
    </form>
    <form onSubmit={event=>save(event,'/users/me/preferences',fields=>({timezone:fields.get('timezone')}),data=>onProfile({...user,...data}))}>
      <h2>Time zone</h2><label>IANA time zone<input name="timezone" required defaultValue={user.timezone} placeholder="Asia/Kolkata"/></label>
      <div><button disabled={busy}>Save time zone</button></div>
    </form>
    {preferences&&<form onSubmit={event=>save(event,'/notification-preferences',fields=>{
      const channels=(key:string)=>({inApp:fields.has(key+'-inApp'),email:fields.has(key+'-email')})
      return {channels:channels('all'),byReminderType:Object.fromEntries(Object.keys(types).map(key=>[key,channels(key)]))}
    },data=>setPreferences(data as Preferences))}>
      <h2>Notification preferences</h2>
      {checkboxes('all','Delivery channels',preferences.channels)}
      {Object.entries(types).map(([key,label])=>checkboxes(key,label,preferences.byReminderType[key]))}
      <div><button disabled={busy}>Save notification preferences</button></div>
    </form>}
    <ActiveSessions timezone={user.timezone??'Asia/Kolkata'} logout={logout}/>
    {notice&&<p role="status">{notice}</p>}{error&&<p role="alert" className="notice">{error}</p>}
  </>
}
