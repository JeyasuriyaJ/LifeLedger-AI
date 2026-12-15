import type {Row} from './api'

type PendingPayment = {payload:Row, key:string}

export class PendingPayments {
  private readonly prefix:string

  constructor(userId:string) {
    this.prefix = 'lifeledger.pending-payment.v1:' + userId + ':'
  }

  get(target:string):PendingPayment | undefined {
    try {
      const saved = sessionStorage.getItem(this.prefix + target)
      return saved ? JSON.parse(saved) : undefined
    } catch {
      return undefined
    }
  }

  has(target:string) {
    return this.get(target) !== undefined
  }

  set(target:string, operation:PendingPayment) {
    try {
      sessionStorage.setItem(this.prefix + target, JSON.stringify(operation))
    } catch {
      throw new Error('Payment was not sent. Allow session storage before recording a payment.')
    }
  }

  delete(target:string) {
    sessionStorage.removeItem(this.prefix + target)
  }

  clear() {
    for (let index = sessionStorage.length - 1; index >= 0; index--) {
      const key = sessionStorage.key(index)
      if (key?.startsWith(this.prefix)) sessionStorage.removeItem(key)
    }
  }
}
