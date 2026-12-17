import assert from 'node:assert/strict'
import {test} from 'node:test'
import {buildDocumentDraft,invoicePurchases,possibleDates} from './src/documentDrafts.ts'

const draft=(section,text)=>buildDocumentDraft(section,'receipt-id','sample.pdf',{text}).values

test('only ambiguous valid printed dates get two choices and neither is selected',()=>{
  assert.deepEqual(possibleDates('03-12-2026'),['2026-12-03','2026-03-12'])
  for(const value of ['05/05/2026','31/02/2026','2026-12-03','00/01/2026','23/05/2026','03/12-2026'])
    assert.deepEqual(possibleDates(value),[])
  const bill=buildDocumentDraft('bills','a','bill.pdf',{text:'Due date: 03/04/2026'})
  assert.equal(bill.printedDate,'03/04/2026')
  assert.equal(bill.values.nextDueDate,'')
})

test('dates with printed month names are unambiguous',()=>{
  for(const label of ['December 3, 2026','3 Dec 2026','03-Dec-2026'])
    assert.equal(draft('expenses','Invoice date: '+label).expenseDate,'2026-12-03')
  assert.equal(draft('expenses','Invoice date: 31 April 2026').expenseDate,'')
})

test('multi-item invoice uses printed line totals and reconciles the currency and grand total',()=>{
  const invoice='Seller: Market Square\nInvoice date: 2026-12-05\nDescription | Qty | Unit price | Line total\nSoap | 2 | 40 | 80.00\nTowel | 1 | 120 | 120.50\nGrand total: INR 200.50'
  const entries=invoicePurchases(invoice,'sample-id','household.pdf')
  assert.deepEqual(entries.map(e=>[e.values.description,e.values.amount,e.values.expenseDate,e.documentId]),
    [['Soap × 2','80.00','2026-12-05','sample-id'],['Towel','120.50','2026-12-05','sample-id']])
  for(const changed of [invoice.replace('200.50','210.50'),invoice.replace('80.00','USD 80.00'),
                        invoice.replace('Soap | 2','Soap | 0'),invoice.replace('Unit price | Line total','Unit price | Tax')]){
    assert.deepEqual(invoicePurchases(changed,'sample-id','household.pdf'),[])
  }
})

test('purchase suggestions retain an exact decimal and require review',()=>{
  assert.deepEqual(draft('expenses','Merchant: Quartz\nPurchase date: 2026-11-25\nItem: Washer\nGrand total: INR 1,23,456.25'),{
    merchant:'Quartz',expenseDate:'2026-11-25',description:'Washer',
    amount:'123456.25',currency:'INR',status:'pending'
  })
})

test('bill suggestions distinguish amount due from the statement total',()=>{
  assert.deepEqual(draft('bills','Biller: Quartz Power\nTotal: INR 500\nAmount due: Rs. 300\nDue date: 25/12/2026'),{
    provider:'Quartz Power',nextDueDate:'2026-12-25',amount:'300',currency:'INR',accountLabel:''
  })
})

test('wrapped totals distinguish the payable balance from a purchase total',()=>{
  for(const label of ['Total amount due','Net amount payable','Net payable','Amount payable']){
    const bill=draft('bills','Invoice value: INR 500\n'+label+':\n₹300.00')
    assert.equal(bill.amount,'300.00')
    assert.equal(bill.currency,'INR')
  }
  assert.equal(draft('bills','Net payable:\nINR 25\nAmount due: INR 50').amount,'')
  assert.equal(draft('bills','Amount due:\n0\nAmount payable: INR 50').amount,'')
  assert.equal(draft('bills','Amount due:\nAccount: 423').amount,'')
  for(const label of ['Invoice value','Grand total','Total including tax','Total incl. tax']){
    const text='Vendor: Willow\nItem\nQty\nTotal\nSoap\n2\n80\nOil\n1\n20\n'+label+'\nINR 100'
    assert.deepEqual(invoicePurchases(text,'id','sample.pdf').map(item=>item.values.amount),['80','20'])
    assert.deepEqual(invoicePurchases(text.replace('INR 100','INR 101'),'id','sample.pdf'),[])
  }
})

test('drafts leave conflicts and ambiguous dates empty',()=>{
  const values=draft('bills','Due date: 04/05/2026\nAmount due: INR 300\nBalance due: INR 500')
  assert.equal(values.nextDueDate,'')
  assert.equal(values.amount,'')
  assert.equal(values.currency,'')
  assert.equal(draft('bills','Due date: 2026-02-31').nextDueDate,'')
  assert.equal(draft('expenses','Total: 300\nCurrency: ZZQ').currency,'')
})


test('vendor receipts work with stacked PDF cells, tabular exports and ambiguous dates',()=>{
  const rows=['Item description','Qty','Rate','Amount','Desk light','2','150.00','300.00','Mouse','1','450.50','450.50']
  const parse=text=>invoicePurchases(text,'vendor-id','receipt.pdf')
  const invoice=table=>'Supplier: Office Market\nInvoice date: 03/04/2026\n'+table+'\nInvoice total: INR 750.50'
  for(const separator of ['\n','\t',' | ','   ']){
    const table=[0,4,8].map(i=>rows.slice(i,i+4).join(separator)).join('\n')
    const entries=parse(invoice(table))
    assert.deepEqual(entries.map(({values:v})=>[v.merchant,v.description,v.amount,v.expenseDate]),
      [['Office Market','Desk light × 2','300.00',''],['Office Market','Mouse','450.50','']])
  }
  const text=invoice(rows.join('\n'))
  for(const changed of [text.replace('2\n150','150'),text.replace('300.00','USD 300'),text.replace('750.50','750.51'),
                         text.replace('Mouse','Mouse\ncontinued'),text+'\nVendor: Other shop']){
    assert.deepEqual(parse(changed),[])
  }
})

test('explicit wrapped descriptions and free shipping retain item prices',()=>{
  const invoice=['Vendor: Sample','Item | Qty | Amount','Cotton towel | 2 | 80',
    'Blue edition | |','Soap | 1 | 20','Shipping: INR 0.00','Coupon: -0','Grand total: INR 100'].join('\n')
  const parse=text=>invoicePurchases(text,'fixture','receipt.pdf')
  assert.deepEqual(parse(invoice).map(({values:v})=>[v.description,v.amount]),[['Cotton towel Blue edition × 2','80'],['Soap','20']])
  for(const changed of [invoice.replace('INR 0.00','USD 0'),invoice.replace('Blue edition | |','Blue edition | 1 |'),
    invoice.replace('INR 100','INR 0'),invoice.replace('1 | 20','1 | 0').replace('INR 100','INR 80')]){
    assert.deepEqual(parse(changed),[])
  }
})

test('order adjustments reconcile to a single reviewed expense without prorating',()=>{
  const invoice=['Vendor: Sample','Item | Qty | Amount','Soap | 2 | 80','Towel | 1 | 120.50',
    'Subtotal: 200.50','Shipping: INR 35','GST: 15.25','Coupon: -10','Grand total: INR 240.75'].join('\n')
  const parse=text=>invoicePurchases(text,'fixture','receipt.pdf')
  const result=parse(invoice)
  assert.equal(result.length,1)
  assert.equal(result[0].values.amount,'240.75')
  assert.equal(result[0].values.status,'pending')
  assert.deepEqual(result[0].breakdown.map(v=>v.amount),['80','120.50','35','15.25','-10'])
  for(const text of [invoice.replace('INR 35','USD 35'),invoice.replace('200.50','200.51'),
    invoice.replace('240.75','240.74'),invoice.replace('GST: 15.25','GST: -15.25'),
    invoice.replace('GST: 15.25','GST: 15.25\nTax: 15.25')])assert.deepEqual(parse(text),[])
})
