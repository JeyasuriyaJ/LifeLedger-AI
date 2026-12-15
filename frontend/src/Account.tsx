import {useState,FormEvent} from 'react'
import {api,ApiError,Row} from './api'
export function Account({onLogin}:{onLogin:(user:Row)=>void}){
  const token=location.hash.startsWith('#reset=')?location.hash.slice(7):''
  const [mode,setMode]=useState(token?'reset':'login'),[busy,setBusy]=useState(false),[notice,setNotice]=useState('')
  const [showPassword,setShowPassword]=useState(false)
  function changeMode(next:string){
    setMode(next)
    setNotice('')
    setShowPassword(false)
  }
  async function submit(event:FormEvent<HTMLFormElement>){
    event.preventDefault();setBusy(true);setNotice('')
    const values=Object.fromEntries(new FormData(event.currentTarget))
    try{
      if(mode==='forgot'){await api('/auth/forgot-password','POST',{email:values.email});setNotice('If delivery is configured and your account exists, check your inbox.');return}
      if(mode==='reset'){await api('/auth/reset-password','POST',{token,newPassword:values.password});history.replaceState(null,'',location.pathname);changeMode('login');setNotice('Password updated. Sign in with your new password.');return}
      if(mode==='register')await api('/auth/register','POST',values)
      onLogin((await api('/auth/login','POST',{email:values.email,password:values.password})).data.user)
     }catch(e){
      if(e instanceof ApiError&&e.status===401&&mode==='login'){
        setNotice('We couldn’t sign you in. Check your email and password, or create an account if this is your first visit.')
      }else if(e instanceof TypeError){
        setNotice('Unable to reach LifeLedger. Check your connection and try again.')
      }else setNotice((e as Error).message)
    }finally{setBusy(false)}
  }
  const titles:Record<string,string>={login:'Sign in',register:'Create account',forgot:'Request reset email',reset:'Save password'}
  return <main className="auth-page"><div className="brand"><i>ℓ</i> LifeLedger</div><div className="auth-layout"><section><h1>Your personal<br/>ledger.</h1><p>Track bills, record payments, and keep the documents behind them in one place.</p></section>
  <form key={mode} className="auth-card" onSubmit={submit}><h2>{titles[mode]}</h2>
  {mode==='forgot'&&<p className="muted">Enter your account email to request a password reset link.</p>}
  {mode==='register'&&<label>Your name<input name="displayName" autoComplete="name" required maxLength={100}/></label>}
  {mode!=='reset'&&<label>Email address<input name="email" type="email" autoComplete="email" required/></label>}
  {mode!=='forgot'&&<div className="auth-password"><label>Password<input name="password" type={showPassword?'text':'password'} minLength={mode==='login'?1:12} maxLength={128} autoComplete={mode==='login'?'current-password':'new-password'} required/>{mode!=='login'&&<small>At least 12 characters</small>}</label>
    <button type="button" className="link" aria-pressed={showPassword} onClick={()=>setShowPassword(value=>!value)}>{showPassword?'Hide password':'Show password'}</button></div>}
  {notice&&<p role="status" className="notice">{notice}</p>}<button disabled={busy}>{busy?'Please wait…':titles[mode]}</button>
  {mode==='login'?<div className="actions"><button type="button" className="link" onClick={()=>changeMode('register')}>Create account</button><button type="button" className="link" onClick={()=>changeMode('forgot')}>Forgot password?</button></div>:<button type="button" className="link" onClick={()=>changeMode('login')}>Back to sign in</button>}</form></div></main>
}
