/** 只允许最后发起且仍对应当前上下文的请求写入状态。 */
export class RequestGate {
  private sequence = 0
  next(): number { this.sequence += 1; return this.sequence }
  cancel(): void { this.sequence += 1 }
  isCurrent(sequence: number): boolean { return sequence === this.sequence }
}
