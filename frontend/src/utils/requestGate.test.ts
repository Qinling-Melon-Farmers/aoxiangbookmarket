import { describe, expect, it } from 'vitest'
import { RequestGate } from './requestGate'

describe('轮询请求竞态保护', () => {
  it('只接受最后一次请求', () => {
    const gate = new RequestGate()
    const oldRequest = gate.next()
    const latestRequest = gate.next()
    expect(gate.isCurrent(oldRequest)).toBe(false)
    expect(gate.isCurrent(latestRequest)).toBe(true)
  })
  it('切换会话后废弃在途请求', () => {
    const gate = new RequestGate()
    const request = gate.next()
    gate.cancel()
    expect(gate.isCurrent(request)).toBe(false)
  })
})
