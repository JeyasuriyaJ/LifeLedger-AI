import assert from 'node:assert/strict'
import {test} from 'node:test'
import {localMinute,reminderInstant} from './src/reminderTime.ts'

test('a reminder follows the account time zone across midnight',()=>{
  const utc=reminderInstant('2026-12-25T00:15','Asia/Kolkata')
  assert.equal(utc,'2026-12-24T18:45:00.000Z')
  assert.equal(localMinute(Date.parse(utc),'Asia/Kolkata'),'2026-12-25T00:15')
})

test('clock changes cannot silently move a reminder',()=>{
  assert.throws(()=>reminderInstant('2026-03-08T02:30','America/New_York'),/skips/)
  assert.throws(()=>reminderInstant('2026-11-01T01:30','America/New_York'),/twice/)
  assert.equal(reminderInstant('2026-11-01T02:30','America/New_York'),'2026-11-01T07:30:00.000Z')
})
