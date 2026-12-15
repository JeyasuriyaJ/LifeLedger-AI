import assert from 'node:assert/strict'
import {test} from 'node:test'
import {api, ApiError} from './src/api.ts'

globalThis.document = {cookie:''}

test('forgot password accepts an empty 202 response', async context => {
  context.mock.method(globalThis, 'fetch', async () => new Response(null,{status:202}))
  assert.equal(await api('/auth/forgot-password','POST',{email:'account@example.test'}),undefined)
})

test('reset password accepts an empty 204 response', async context => {
  context.mock.method(globalThis, 'fetch', async () => new Response(null,{status:204}))
  assert.equal(await api('/auth/reset-password','POST'),undefined)
})

test('successful JSON is returned', async context => {
  const payload = {data:{id:'account-id'}}
  context.mock.method(globalThis, 'fetch', async () => Response.json(payload))
  assert.deepEqual(await api('/users/me'),payload)
})

test('malformed JSON still rejects', async context => {
  context.mock.method(globalThis, 'fetch', async () => new Response('{"data":',{headers:{'Content-Type':'application/json'}}))
  await assert.rejects(api('/users/me'),SyntaxError)
})

test('JSON errors keep their status and message', async context => {
  context.mock.method(globalThis, 'fetch', async () => Response.json({error:{message:'Check your email address.'}},{status:422}))
  await assert.rejects(api('/auth/forgot-password','POST'),error =>
    error instanceof ApiError && error.status === 422 && error.message === 'Check your email address.')
})

test('an empty error response still rejects', async context => {
  context.mock.method(globalThis, 'fetch', async () => new Response(null,{status:503}))
  await assert.rejects(api('/auth/forgot-password','POST'),error =>
    error instanceof ApiError && error.status === 503)
})

test('network failure still rejects', async context => {
  const failure = new TypeError('Failed to fetch')
  context.mock.method(globalThis, 'fetch', async () => {throw failure})
  await assert.rejects(api('/auth/forgot-password','POST'),error => error === failure)
})
