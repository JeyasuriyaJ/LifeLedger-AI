export function localMinute(instant:number,timeZone:string){
  return new Intl.DateTimeFormat('sv-SE',{
    timeZone,year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'
  }).format(instant).replace(' ','T')
}

export function reminderInstant(input:string,timeZone:string){
  const wallTime=Date.parse(input+':00Z')
  if(!Number.isFinite(wallTime))throw new Error('Choose a valid date and time.')
  // Try the offsets on either side of a daylight-saving transition. A clock
  // reading can correspond to zero or two instants on the day of a change.
  const candidates=new Set<number>()
  for(const day of [-1,0,1]){
    const sample=wallTime+day*86400000
    const offset=Date.parse(localMinute(sample,timeZone)+':00Z')-sample
    const candidate=wallTime-offset
    if(localMinute(candidate,timeZone)===input)candidates.add(candidate)
  }
  if(!candidates.size)throw new Error('The clock skips this time in '+timeZone+'. Choose another time.')
  if(candidates.size>1)throw new Error('This time occurs twice in '+timeZone+'. Choose a time outside the clock change.')
  return new Date([...candidates][0]).toISOString()
}
