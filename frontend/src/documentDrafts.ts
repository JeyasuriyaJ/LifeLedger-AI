type DraftSection='expenses'|'bills'
export type DocumentDraft={section:DraftSection,documentId:string,fileName:string,printedDate?:string,values:Record<string,string>}

function unique(values:string[]):string{
  const distinct=[...new Set(values)]
  return distinct.length===1?distinct[0]:''
}

function fields(lines:string[],labels:RegExp):string[]{
  return lines.flatMap(line=>{
    const found=line.match(labels)
    return found?[found[1].trim()]:[]
  })
}

function date(value:string):string{
  const parts=value.match(/^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$/)
  const numeric=value.match(/^(\d{1,2})[/-](\d{1,2})[/-](\d{4})$/)
  let result=''
  const named=value.match(/^(\d{1,2})[ -]([A-Za-z]+)[ ,\-]+(\d{4})$/)
  const monthFirst=value.match(/^([A-Za-z]+) (\d{1,2}),? (\d{4})$/)
  if(named||monthFirst){
    const day=named?.[1]??monthFirst![2]
    const monthName=(named?.[2]??monthFirst![1]).toLowerCase()
    const months=['january','february','march','april','may','june','july','august','september','october','november','december']
    const month=months.findIndex(name=>name===monthName||name.slice(0,3)===monthName)+1
    if(month)result=[(named??monthFirst)![3],String(month).padStart(2,'0'),day.padStart(2,'0')].join('-')
  }
  if(parts)result=[parts[1],parts[2].padStart(2,'0'),parts[3].padStart(2,'0')].join('-')
  if(numeric){
    const [,first,second,year]=numeric
    if(Number(first)>12)result=[year,second.padStart(2,'0'),first.padStart(2,'0')].join('-')
    else if(Number(second)>12||Number(first)===Number(second))result=[year,first.padStart(2,'0'),second.padStart(2,'0')].join('-')
  }
  const timestamp=Date.parse(result+'T00:00:00Z')
  return Number.isFinite(timestamp)&&new Date(timestamp).toISOString().slice(0,10)===result?result:''
}

export function possibleDates(value:string){
  const found=value.match(/^(\d{1,2})([-/.])(\d{1,2})\2(\d{4})$/)
  if(!found||date(value))return []
  const [,first,,second,year]=found
  const options=[date(year+'-'+second+'-'+first),date(year+'-'+first+'-'+second)]
  return options.every(Boolean)&&options[0]!==options[1]?options:[]
}

const currencies=new Set(Intl.supportedValuesOf('currency'))

function total(value:string,allowZero=false):{amount:string,currency:string}|undefined{
  const code=String.raw`(?:[A-Z]{3}|₹|Rs\.?|US\$|€|£)`
  const found=value.match(new RegExp('^(?:('+code+')\\s*)?([\\d,.]+)(?:\\s*('+code+'))?$','i'))
  if(!found)return
  const [,prefix,amount,suffix]=found
  const normalized=amount.replaceAll(',','')
  if(!/^(?:\d{1,16}|\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})*,\d{3})(?:\.\d{1,4})?$/.test(amount)||
    !/^\d{1,16}(?:\.\d{1,4})?$/.test(normalized)||(!allowZero&&!/[1-9]/.test(normalized)))return
  const symbols:Record<string,string>={'₹':'INR','RS':'INR','RS.':'INR','US$':'USD','€':'EUR','£':'GBP'}
  const candidates=[prefix,suffix].filter(Boolean).map(mark=>symbols[mark.toUpperCase()]??mark.toUpperCase())
  const currency=unique(candidates)
  if(candidates.length&&(!currency||!currencies.has(currency)))return
  return {amount:normalized,currency}
}

const billTotal=/^(?:(?:total |net )?amount (?:due|payable)|total due|balance due|net payable)\s*[: ]\s*(.+)$/i
const receiptTotal=/^(?:grand total|invoice total|invoice value|order total|amount paid|total(?: paid| amount| including tax| incl\. tax)?)\s*[: ]\s*(.+)$/i

function joinTotalLines(lines:string[]){
  const output:string[]=[]
  for(let i=0;i<lines.length;i++){
    const label=lines[i].replace(/\s*:$/,'')
    // A bare "Total" can be a column heading in a vertical table.
    if(/^((?:total |net )?amount (?:due|payable)|total due|balance due|net payable|grand total|invoice total|invoice value|order total|amount paid|total paid|total amount|total including tax|total incl\. tax)$/i.test(label)
      &&total(lines[i+1]??'',true)){
      output.push(label+': '+lines[++i])
    }else output.push(lines[i])
  }
  return output
}

export function buildDocumentDraft(section:DraftSection,documentId:string,fileName:string,evidence:unknown):DocumentDraft{
  const text=evidence&&typeof evidence==='object'&&'text' in evidence&&typeof evidence.text==='string'?evidence.text:''
  const lines=text.split(/\r?\n/).map(line=>line.trim()).filter(Boolean)
  const bill=section==='bills'
  const totals=fields(joinTotalLines(lines),bill?billTotal:receiptTotal)
  const parsed=totals.map(value=>total(value))
  const amount=parsed.every(Boolean)?unique(parsed.map(value=>value?.amount??'')):''
  const stated=fields(lines,/^currency\s*:\s*([a-z]{3})$/i).map(code=>code.toUpperCase())
  const currencyCandidates=[...parsed.map(value=>value?.currency??'').filter(Boolean),...stated]
  const currency=amount&&currencyCandidates.every(code=>currencies.has(code))?unique(currencyCandidates):''
  const name=unique(fields(lines,bill?/^(?:provider|biller|utility)\s*:\s*(.{1,150})$/i:/^(?:merchant|seller|store|sold by|vendor|supplier)\s*:\s*(.{1,150})$/i))
  const dates=fields(lines,bill?/^(?:due date|payment due(?: date)?|pay by)\s*[: ]\s*(.+)$/i:/^(?:purchase date|receipt date|invoice date|date)\s*[: ]\s*(.+)$/i)
  const parsedDates=dates.map(date)
  const eventDate=parsedDates.every(Boolean)?unique(parsedDates):''
  const values:Record<string,string>=bill?{provider:name,amount,currency,nextDueDate:eventDate,accountLabel:unique(fields(lines,/^(?:account label|account name)\s*:\s*(.{1,150})$/i))}:
    {merchant:name,amount,currency,expenseDate:eventDate,status:'pending',description:unique(fields(lines,/^(?:item|product|description)\s*:\s*(.{1,150})$/i))}
  const printedDate=unique(dates)
  return possibleDates(printedDate).length?{section,documentId,fileName,values,printedDate}:{section,documentId,fileName,values}
}

export type InvoiceEntry=DocumentDraft & {warranty?:string,breakdown?:{label:string,amount:string}[]}

const adjustmentLine=/^(shipping(?: charges)?|delivery(?: charges)?|tax|gst|cgst|sgst|igst|discount|coupon|subtotal)\s*:\s*(.+)$/i

function amountUnits(value:string){
  const [whole,fraction='']=value.split('.')
  return BigInt(whole+fraction.padEnd(4,'0'))
}

// Some PDF text layers emit each cell as a separate line. Only combine a
// complete table with an explicit quantity and final amount column.
function normalizeReceiptRows(lines:string[]){
  const result:string[]=[]
  for(let i=0;i<lines.length;i++){
    if(!/^(item|product|description|item description|product name)$/i.test(lines[i])||
       !/^(qty|quantity)$/i.test(lines[i+1]??'')){
      result.push(lines[i])
      continue
    }
    const width=/^(unit price|rate)$/i.test(lines[i+2]??'')?4:3
    if(!/^(line total|item total|total price|amount|total)$/i.test(lines[i+width-1]??''))return []
    result.push(lines.slice(i,i+width).join(' | '))
    i+=width
    while(i<lines.length&&!adjustmentLine.test(lines[i])&&!receiptTotal.test(lines[i])){
      const cells=lines.slice(i,i+width)
      if(cells.length!==width||cells.some(cell=>cell.includes('|')))return []
      result.push(cells.join(' | '))
      i+=width
    }
    i--
  }
  return result
}

function tablePurchases(lines:string[],documentId:string,fileName:string):InvoiceEntry[]{
  const receipt=buildDocumentDraft('expenses',documentId,fileName,{text:lines.join('\n')})
  const {merchant,currency,amount}=receipt.values
  if(!merchant||!currency||!amount)return []
  const entries:InvoiceEntry[]=[]
  const adjustments:{label:string,amount:string}[]=[]
  let subtotal:bigint|undefined
  let columnCount=0,descriptionColumn=-1,totalColumn=-1,quantityColumn=-1
  let previous:InvoiceEntry|undefined
  for(const line of normalizeReceiptRows(joinTotalLines(lines))){
    const adjustment=line.match(adjustmentLine)
    if(adjustment){
      if(!entries.length)return []
      totalColumn=-1
      const [,label,raw]=adjustment
      const discount=/^(discount|coupon)$/i.test(label)
      const value=total(discount?raw.replace(/^[-−]\s*/,''):raw,true)
      if(!value||value.currency&&value.currency!==currency)return []
      if(amountUnits(value.amount)===0n&&!/^subtotal$/i.test(label))continue
      if(/^subtotal$/i.test(label)){
        if(subtotal!==undefined)return []
        subtotal=amountUnits(value.amount)
      }else{
        adjustments.push({label,amount:(discount?'-':'')+value.amount})
      }
      continue
    }
    const cells=line.split(/\s*\|\s*|\t+| {2,}/).map(value=>value.trim())
    const descriptionHeader=cells.findIndex(value=>/^(description|item|product)( name| description)?$/i.test(value))
    if(descriptionHeader>=0){
      previous=undefined
      if(adjustments.length||subtotal!==undefined)return []
      descriptionColumn=descriptionHeader
      const totals=cells.map((value,i)=>/^(line total|item total|total price|total|amount)$/i.test(value)?i:-1).filter(i=>i>=0)
      if(totals.length!==1)return []
      totalColumn=totals[0]
      quantityColumn=cells.findIndex(value=>/^(qty|quantity)$/i.test(value))
      columnCount=cells.length
      continue
    }
    if(totalColumn<0)continue
    if(receiptTotal.test(line)){totalColumn=-1;continue}
    if(cells.length!==columnCount)return []
    const description=cells[descriptionColumn]
    // Only join an explicit description-only continuation in a pipe table.
    if(previous&&line.includes('|')&&description&&cells.every((cell,i)=>i===descriptionColumn||!cell)){
      const joined=previous.values.description.replace(/( × \d+)?$/,(_:string,qty:string)=>' '+description+(qty??''))
      if(joined.length>150)return []
      previous.values.description=joined
      continue
    }
    const price=total(cells[totalColumn])
    const quantity=quantityColumn<0?'1':cells[quantityColumn]
    if(!price||price.currency&&price.currency!==currency||!description||!/^\d+$/.test(quantity)||BigInt(quantity)<1n)return []
    entries.push({...receipt,values:{...receipt.values,amount:price.amount,description:quantity==='1'?description:description+' × '+quantity}})
    previous=entries[entries.length-1]
  }
  const sum=entries.reduce((acc,entry)=>acc+amountUnits(entry.values.amount),0n)
  if(subtotal!==undefined&&subtotal!==sum)return []
  if(adjustments.length){
    if(sum+adjustments.reduce((acc,item)=>acc+amountUnits(item.amount),0n)!==amountUnits(amount))return []
    const breakdown=entries.map(({values})=>({label:values.description,amount:values.amount}))
    return [{...receipt,breakdown:[...breakdown,...adjustments],values:{...receipt.values,
      description:breakdown.map(item=>item.label).join(', ').slice(0,150)}}]
  }
  return entries.length>1&&sum===amountUnits(amount)?entries:[]
}

// Scope each amount to its own seller or delivery section. An order can
// include several invoices, and totaling them would imply a payment.
export function invoicePurchases(text:string,documentId:string,fileName:string){
  const entries:InvoiceEntry[]=[]
  const lines=text.split(/\r?\n/).map(line=>line.trim()).filter(Boolean)
  let printedDate:string|undefined
  for(let i=0;i<lines.length;i++){
    const line=lines[i]
    const before=line.match(/(\d{2}-\d{2}-\d{4})\s+Invoice Date:?$/i)
    if(before)printedDate=before[1]
    if(/^Invoice Date:$/i.test(line))printedDate=lines[i+1]?.match(/^(\d{2}-\d{2}-\d{4})\b/)?.[1]
    const seller=line.match(/^Sold By:\s*(.+)/i)
    const separate=/^Sold By$/i.test(line)
    const delivery=/^Delivery Charges\s+\d+$/i.test(line)
    if(!seller&&!separate&&!delivery)continue
    const invoiceDate=printedDate
    printedDate=undefined
    const merchant=(seller?.[1]??(separate?lines[i+1]:'')??'').replace(/[\s,]+$/,'')
    const block:string[]=[]
    for(const next of lines.slice(i+1,i+101)){
      if(/^Sold By\b|Invoice Date/i.test(next))break
      block.push(next)
      if(/^Grand Total\s|^All values are in\b/i.test(next)||delivery&&/^Total /i.test(next))break
    }
    let description=''
    let price:ReturnType<typeof total>
    let warranty:string|undefined
    if(delivery){
      const amounts=block.at(-1)?.match(/^Total\s+1(?:\.0+)?\s+₹([\d,.]+).*₹([\d,.]+)$/i)
      if(!amounts||amounts[1]!==amounts[2])continue
      description='Delivery charges'
      price=total('₹'+amounts[2])
    }else if(separate){
      const start=block.indexOf('Total')+1
      const end=block.findIndex(value=>/^\||^IMEI\/SrNo:/i.test(value))
      if(!start||end<=start||end-start>5||!block.includes('TOTAL QTY: 1'))continue
      description=block.slice(start,end).join(' ')
      const amount=block.at(-2)?.match(/^TOTAL PRICE:\s*([\d,.]+)$/i)?.[1]
      const currency=block.at(-1)?.match(/^All values are in ([A-Z]{3})$/i)?.[1]
      if(amount&&currency)price=total(currency+' '+amount)
    }else{
      if(!block.some(value=>/^Total(?: items:\s*1$|\s+1\s+\d)/i.test(value)))continue
      const amount=block.at(-1)?.match(/^Grand Total\s+(.+)$/i)?.[1]
      if(amount)price=total(amount)
      const content=block.join('\n')
      const product=content.match(/^HSN\/SAC:\s*\d{4,8}[ \t]*([a-z][^\n]*(?:\n[^\n:]+){0,5})\nWarranty:/im)
      description=product?.[1].replace(/\s+/g,' ')??content.match(/^SAC:\s*\d{4,8}[ \t]+([^\n]+)/im)?.[1]??''
      warranty=content.match(/^Warranty:[ \t]*(.+)$/im)?.[1].replace(/\s*-\s*$/,'')
    }
    if(!price?.currency||!description||!delivery&&!merchant)continue
    entries.push({section:'expenses',documentId,fileName,warranty,printedDate:invoiceDate,
      values:{merchant,description,...price,expenseDate:invoiceDate?date(invoiceDate):'',status:'pending'}})
  }
  return entries.length?entries:tablePurchases(lines,documentId,fileName)
}
