import { describe, expect, it, vi } from 'vitest'

import { PrivateImageUrlLoader } from './privateImageUrls'

function deferred<T>(): {
  promise: Promise<T>
  resolve: (value: T) => void
  reject: (reason: unknown) => void
} {
  let resolve!: (value: T) => void
  let reject!: (reason: unknown) => void
  const promise = new Promise<T>((resolvePromise, rejectPromise) => {
    resolve = resolvePromise
    reject = rejectPromise
  })
  return { promise, resolve, reject }
}

describe('私有审核图片对象 URL 生命周期', () => {
  it('较早材料请求后完成时不会覆盖当前申请，也不会创建对象 URL', async () => {
    const first = deferred<Blob>()
    const second = deferred<Blob>()
    const createUrl = vi.fn((blob: Blob) => `blob:${blob.size}`)
    const revokeUrl = vi.fn()
    const loader = new PrivateImageUrlLoader(createUrl, revokeUrl)

    const staleResult = loader.load([() => first.promise])
    const currentResult = loader.load([() => second.promise])
    second.resolve(new Blob(['current']))
    await expect(currentResult).resolves.toEqual(['blob:7'])
    first.resolve(new Blob(['stale']))
    await expect(staleResult).resolves.toBeNull()

    expect(createUrl).toHaveBeenCalledTimes(1)
    loader.cancel()
    expect(revokeUrl).toHaveBeenCalledWith('blob:7')
  })

  it('关闭查看器会使未完成请求失效，已展示 URL 会立即回收', async () => {
    const pending = deferred<Blob>()
    const revokeUrl = vi.fn()
    const loader = new PrivateImageUrlLoader(() => 'blob:material', revokeUrl)

    const result = loader.load([() => pending.promise])
    loader.cancel()
    pending.resolve(new Blob(['late']))
    await expect(result).resolves.toBeNull()

    const visible = await loader.load([async () => new Blob(['visible'])])
    expect(visible).toEqual(['blob:material'])
    loader.cancel()
    expect(revokeUrl).toHaveBeenCalledTimes(1)
  })

  it('任一材料下载失败时不会创建部分对象 URL', async () => {
    const createUrl = vi.fn(() => 'blob:unused')
    const loader = new PrivateImageUrlLoader(createUrl, vi.fn())

    await expect(
      loader.load([
        async () => new Blob(['ok']),
        async () => {
          throw new Error('download failed')
        },
      ]),
    ).rejects.toThrow('download failed')
    expect(createUrl).not.toHaveBeenCalled()
  })
})
