let access = ''
let renewal: Promise<boolean> | undefined
export class ApiError extends Error {
  readonly status:number
  readonly field?:string
  readonly code?:string
  constructor(message:string, status:number, field?:string, code?:string) {
    super(message)
    this.status=status
    this.field=field
    this.code=code
  }
}
export type Row = Record<string, any>

function csrf() {
  return document.cookie.split('; ').find(v => v.startsWith('ll_csrf='))?.slice(8) ?? ''
}
export async function renew(): Promise<boolean> {
  if (!csrf()) return false
  renewal ??= fetch('/api/v1/auth/refresh', {method:'POST',headers:{'X-CSRF-Token':csrf()}})
    .then(async r => {
      if (r.status === 401) return false
      if (!r.ok) throw new ApiError('Could not verify your session. Try again.', r.status)
      access = (await r.json()).data.accessToken
      return true
    }).finally(() => {renewal = undefined})
  return renewal
}
type NoContentEndpoint = '/auth/forgot-password' | '/auth/reset-password' | '/auth/logout' | '/auth/logout-all'

export function api(path:NoContentEndpoint, method:'POST', body?:unknown, key?:string, retry?:boolean):Promise<void>
export function api(path:string, method?:string, body?:unknown, key?:string, retry?:boolean):Promise<any>
export async function api(path:string, method='GET', body?:unknown, key?:string, retry=true): Promise<any> {
  const res = await fetch('/api/v1'+path, {
    method, headers:{'Content-Type':'application/json',...(access?{Authorization:'Bearer '+access}:{}),
      ...(key?{'Idempotency-Key':key}:{}),'X-CSRF-Token':csrf()},
    body:body===undefined?undefined:JSON.stringify(body)
  })
  if (res.status===401 && retry && (!path.startsWith('/auth/') || ['/auth/logout','/auth/logout-all','/auth/sessions'].includes(path.split('?')[0]) || path.startsWith('/auth/sessions/')) && await renew()) return api(path,method,body,key,false)
  const content=await res.text()
  const result=content.length ? JSON.parse(content) : undefined
  if (!res.ok) throw new ApiError(result?.error?.message || 'Request failed. Please try again.', res.status,result?.error?.details?.[0]?.field,result?.error?.code)
  if(path==='/auth/login') access=result.data.accessToken
  if(path==='/auth/logout'||path==='/auth/logout-all') access=''
  return result
}
export async function all(path:string): Promise<Row[]> {
  let page=0
  const items:Row[]=[]
  while(true){
    const result=await api(path+(path.includes('?')?'&':'?')+'size=100&page='+page)
    items.push(...result.data)
    if(++page>=result.pagination.totalPages)return items
  }
}
export async function signOut() {
  try {
    await api('/auth/logout','POST')
  } catch (error) {
    if (!(error instanceof ApiError) || error.status !== 401) throw error
  }
  access = ''
}

// Current Intl implementations format decimal strings exactly. The TypeScript declaration predates that signature.
export const money = (value:string,currency:string) =>
  new Intl.NumberFormat('en-IN',{style:'currency',currency,maximumFractionDigits:4}).format(value as unknown as number)
export const dateLabel=(day:string)=>new Intl.DateTimeFormat('en-IN',{day:'numeric',month:'short',year:'numeric',timeZone:'UTC'}).format(new Date(day+'T12:00:00Z'))
export const dayIn=(zone:string)=>new Intl.DateTimeFormat('sv-SE',{timeZone:zone,year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date())

