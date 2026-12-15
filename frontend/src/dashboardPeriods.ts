export type DashboardPeriod='month-to-date'|'last-month'|'year-to-date'

export const dashboardPeriodOptions=[
  {value:'month-to-date',label:'This month to date'},
  {value:'last-month',label:'Last month'},
  {value:'year-to-date',label:'Year to date'},
] as const

function iso(year:number,month:number,day:number){
  return new Date(Date.UTC(year,month-1,day)).toISOString().slice(0,10)
}

export function dashboardPeriodRange(period:DashboardPeriod,today:string){
  const [year,month,day]=today.split('-').map(Number)
  if(!year||!month||!day)throw new Error('Choose a valid reporting date.')
  if(period==='month-to-date')return {from:iso(year,month,1),to:today}
  if(period==='year-to-date')return {from:iso(year,1,1),to:today}
  if(period==='last-month'){
    const previous=new Date(Date.UTC(year,month-2,1))
    const previousYear=previous.getUTCFullYear(),previousMonth=previous.getUTCMonth()+1
    const lastDay=new Date(Date.UTC(previousYear,previousMonth,0)).getUTCDate()
    return {from:iso(previousYear,previousMonth,1),to:iso(previousYear,previousMonth,lastDay)}
  }
  throw new Error('Choose a valid reporting period.')
}
