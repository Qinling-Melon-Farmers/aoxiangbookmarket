/**
 * 管理端私有图片只在当前查看请求仍有效时创建对象 URL，并集中回收。
 * 先取得全部 Blob 再创建 URL，避免部分请求失败时留下无法追踪的 URL。
 */
export class PrivateImageUrlLoader {
  private generation = 0
  private activeUrls: string[] = []

  constructor(
    private readonly createUrl: (blob: Blob) => string = URL.createObjectURL,
    private readonly revokeUrl: (url: string) => void = URL.revokeObjectURL,
  ) {}

  async load(fetchers: readonly (() => Promise<Blob>)[]): Promise<string[] | null> {
    const generation = ++this.generation
    this.revokeActive()
    const blobs = await Promise.all(fetchers.map((fetchBlob) => fetchBlob()))
    if (generation !== this.generation) return null

    const urls: string[] = []
    try {
      for (const blob of blobs) urls.push(this.createUrl(blob))
    } catch (error) {
      urls.forEach((url) => this.revokeUrl(url))
      throw error
    }
    if (generation !== this.generation) {
      urls.forEach((url) => this.revokeUrl(url))
      return null
    }
    this.activeUrls = urls
    return [...urls]
  }

  cancel(): void {
    this.generation += 1
    this.revokeActive()
  }

  private revokeActive(): void {
    this.activeUrls.forEach((url) => this.revokeUrl(url))
    this.activeUrls = []
  }
}
