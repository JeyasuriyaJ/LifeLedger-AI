import assert from 'node:assert/strict'
import {test} from 'node:test'
import {api, signOut} from './src/api.ts'

for (const scenario of [
  {name:'fresh', replies:[204], paths:['logout']},
  {name:'expired', replies:[401,200,204], paths:['logout','refresh','logout']},
  {name:'revoked', replies:[401,401], paths:['logout','refresh']},
  {name:'failed refresh', replies:[401,503], paths:['logout','refresh'], fails:true},
  {name:'second logout rejected', replies:[401,200,401], paths:['logout','refresh','logout']},
]) test(scenario.name, async context => {
  globalThis.document = {cookie:'ll_csrf=csrf'}
  const seen = []
  context.mock.method(globalThis, 'fetch', async (url, options) => {
    const path = url.split('/').at(-1)
    if (path === 'login') return Response.json({data:{accessToken:'original'}})
    assert.equal(options.headers['X-CSRF-Token'],'csrf')
    if (path === 'health') {
      assert.equal(options.headers.Authorization,scenario.fails?'Bearer original':undefined)
      return Response.json({})
    }
    seen.push(path)
    const status = scenario.replies[seen.length - 1]
    assert.ok(status, 'unexpected retry')
    if (path === 'logout') assert.equal(options.headers.Authorization,
      seen.length === 3 ? 'Bearer refreshed' : 'Bearer original')
    if (status === 204) return new Response(null,{status})
    return Response.json({data:{accessToken:'refreshed'}},{status})
  })
  await api('/auth/login','POST')
  if (scenario.fails) await assert.rejects(signOut(), /verify your session/)
  else await signOut()
  assert.deepEqual(seen,scenario.paths)
  await api('/health')
})

test('public authentication requests do not renew', async context => {
  globalThis.document = {cookie:'ll_csrf=csrf'}
  const mock = context.mock.method(globalThis, 'fetch', async url => {
    assert.equal(url,'/api/v1/auth/login')
    return Response.json({error:{message:'Invalid credentials'}},{status:401})
  })
  await assert.rejects(api('/auth/login','POST'), /Invalid credentials/)
  assert.equal(mock.mock.callCount(),1)
})
