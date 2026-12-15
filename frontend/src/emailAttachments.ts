export async function receiptAttachments(email:File):Promise<File[]>{
  if(!/\.eml$/i.test(email.name)||!email.size||email.size>20*1024*1024)
    throw new Error('Choose a saved .eml message up to 20 MB.')
  const {default:PostalMime}=await import('postal-mime')
  const parsed=await PostalMime.parse(await email.arrayBuffer(),{
    maxNestingDepth:12,maxHeadersSize:256*1024,maxPartCount:100,
    attachmentEncoding:'arraybuffer'
  }).catch(()=>{throw new Error('Could not read this email. Try uploading the receipt separately.')})
  const receipts:File[]=[]
  for(const part of parsed.attachments){
    if(part.disposition==='inline'||!(part.content instanceof ArrayBuffer))continue
    const data=new Uint8Array(part.content)
    const starts=(...bytes:number[])=>bytes.every((byte,index)=>data[index]===byte)
    const type=starts(37,80,68,70,45)?'application/pdf':
      starts(255,216,255)?'image/jpeg':starts(137,80,78,71,13,10,26,10)?'image/png':''
    if(!type||![type,'application/octet-stream'].includes(part.mimeType))continue
    const extension=type==='application/pdf'?'pdf':type==='image/jpeg'?'jpg':'png'
    const raw=(part.filename??'').split(/[\\/]/).at(-1)??''
    const base=raw.replace(/\.[^.]*$/,'').replace(/[\p{C}<>:"|?*]/gu,'').trim().slice(0,180)
    receipts.push(new File([part.content],(base||'Receipt '+(receipts.length+1))+'.'+extension,{type}))
  }
  if(!receipts.length)throw new Error('No PDF, JPEG or PNG attachments found. Inline email images are skipped.')
  return receipts
}
