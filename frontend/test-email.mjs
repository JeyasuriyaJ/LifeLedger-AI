import {test} from 'node:test'
import assert from 'node:assert/strict'
import {receiptAttachments} from './src/emailAttachments.ts'

function email(parts){
  const body=['MIME-Version: 1.0','Content-Type: multipart/mixed; boundary="fixture"','',
    '--fixture','Content-Type: text/plain','','Private body']
  for(const [name,type,data,disposition='attachment'] of parts){
    body.push('--fixture','Content-Type: '+type,
      'Content-Disposition: '+disposition+'; filename="'+name+'"',
      'Content-Transfer-Encoding: base64','',Buffer.from(data).toString('base64'))
  }
  return new File([[...body,'--fixture--',''].join('\r\n')],'private.eml')
}

test('email import keeps only supported, separate attachments with matching signatures',async()=>{
  const files=await receiptAttachments(email([
    ['../../order.pdf','application/pdf','%PDF-1.4 sample'],
    ['logo.jpg','image/jpeg',[255,216,255,1],'inline'],
    ['fake.pdf','application/pdf','<html>no</html>'],
    ['mismatch.png','image/png','%PDF-1.4 example'],
    ['photo.jpeg','application/octet-stream',[255,216,255,2]],
    ['file.png','image/png',[137,80,78,71,13,10,26,10,1]]
  ]))
  assert.deepEqual(files.map(f=>f.name),['order.pdf','photo.jpg','file.png'])
  assert.equal(await files[0].text(),'%PDF-1.4 sample')
})

test('empty, oversized, unsupported and attachment-free emails cannot be uploaded',async()=>{
  for(const file of [email([]),new File([],'empty.eml'),new File(['x'],'bad.msg'),
                     {name:'large.eml',size:21*1024*1024}]){
    await assert.rejects(receiptAttachments(file),/No PDF|Choose a saved/)
  }
})
