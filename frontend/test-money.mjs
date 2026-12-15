import assert from 'node:assert/strict'
import {money} from './src/api.ts'

for (const [value, currency, formatted] of [
  ['9007199254740992.01', 'INR', '\u20b99,00,71,99,25,47,40,992.01'],
  ['-0.0001', 'INR', '-\u20b90.0001'],
  ['0', 'INR', '\u20b90.00'],
  ['9999999999999999.9999', 'INR', '\u20b99,99,99,99,99,99,99,999.9999'],
  ['2', 'JPY', 'JP\u00a52'],
  ['2', 'KWD', 'KWD\u00a02.000'],
  ['1.23445', 'USD', '$1.2345'],
  ['1.23444', 'USD', '$1.2344'],
]) assert.equal(money(value, currency), formatted)

