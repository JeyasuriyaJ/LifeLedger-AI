import assert from 'node:assert/strict'
import {test} from 'node:test'
import {dashboardPeriodRange} from './src/dashboardPeriods.ts'

test('month to date uses the account-local calendar month through today',()=>{
  assert.deepEqual(dashboardPeriodRange('month-to-date','2026-11-28'),{from:'2026-11-01',to:'2026-11-28'})
})

test('last month crosses a year boundary',()=>{
  assert.deepEqual(dashboardPeriodRange('last-month','2026-01-10'),{from:'2025-12-01',to:'2025-12-31'})
})

test('last month includes leap day',()=>{
  assert.deepEqual(dashboardPeriodRange('last-month','2024-03-01'),{from:'2024-02-01',to:'2024-02-29'})
})

test('year to date starts on the calendar year boundary',()=>{
  assert.deepEqual(dashboardPeriodRange('year-to-date','2026-01-01'),{from:'2026-01-01',to:'2026-01-01'})
})
