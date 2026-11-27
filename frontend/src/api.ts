let access = ''
let renewal: Promise<boolean> | undefined
export type Row = Record<string, any>

function csrf() {
  return document.cookie.split('; ').find(v => v.startsWith('ll_csrf='))?.slice(8) ?? ''
}
export async function renew(): Promise<boolean> {
  if (!csrf()) return false
  renewal ??= fetch('/api/v1/auth/refresh', {method:'POST',headers:{'X-CSRF-Token':csrf()}})
    .then(async r => {
      if (!r.ok) return false
      access = (await r.json()).data.accessToken
      return true
    }).finally(() => {renewal = undefined})
  return renewal
}
export async function api(path:string, method='GET', body?:unknown, key?:string, retry=true): Promise<any> {
  const res = await fetch('/api/v1'+path, {
    method, headers:{'Content-Type':'application/json',...(access?{Authorization:'Bearer '+access}:{}),
      ...(key?{'Idempotency-Key':key}:{}),'X-CSRF-Token':csrf()},
    body:body===undefined?undefined:JSON.stringify(body)
  })
  if (res.status===401 && retry && !path.startsWith('/auth/') && await renew()) return api(path,method,body,key,false)
  const result=res.status===204?{}:await res.json()
  if (!res.ok) throw new Error(result.error?.message || 'Request failed. Please try again.')
  if(path==='/auth/login') access=result.data.accessToken
  if(path==='/auth/logout') access=''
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
export const money=(value:string,currency:string)=>new Intl.NumberFormat('en-IN',{style:'currency',currency,maximumFractionDigits:4}).format(Number(value))
export const dateLabel=(day:string)=>new Intl.DateTimeFormat('en-IN',{day:'numeric',month:'short',year:'numeric',timeZone:'UTC'}).format(new Date(day+'T12:00:00Z'))
export const dayIn=(zone:string)=>new Intl.DateTimeFormat('sv-SE',{timeZone:zone,year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date())

