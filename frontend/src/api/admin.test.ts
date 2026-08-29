import { beforeEach, describe, expect, it, vi } from 'vitest'

const httpMock = vi.hoisted(() => ({
  get: vi.fn(),
  post: vi.fn(),
  patch: vi.fn(),
  delete: vi.fn(),
}))

vi.mock('./client', () => ({ http: httpMock }))

import { adminApi } from './admin'
import type { CatalogAlias, CourseBrief, Page, Textbook } from '@/types/api'

describe('管理端目录治理接口', () => {
  beforeEach(() => {
    Object.values(httpMock).forEach((mock) => mock.mockReset())
  })

  it('教材 PATCH 只发送管理员明确提供的字段', async () => {
    const textbook: Textbook = {
      id: 9,
      title: '修订标题',
      isbn: '9787040589818',
      author: '作者',
      publisher: '出版社',
      edition: '第八版',
    }
    httpMock.patch.mockResolvedValueOnce({ data: textbook })

    await adminApi.updateTextbook(9, { title: '修订标题' })

    expect(httpMock.patch).toHaveBeenCalledWith('/admin/textbooks/9', { title: '修订标题' })
  })

  it('可以加载当前值、分页查看别名并删除指定别名', async () => {
    const course: CourseBrief = { id: 3, course_code: 'MATH0001', name: '高等数学' }
    const aliases: Page<CatalogAlias> = {
      items: [{ id: 7, alias: '高数', source: 'manual' }],
      total: 1,
      limit: 50,
      offset: 0,
    }
    httpMock.get.mockResolvedValueOnce({ data: course }).mockResolvedValueOnce({ data: aliases })
    httpMock.delete.mockResolvedValueOnce({})

    expect(await adminApi.getCourse(3)).toEqual(course)
    expect(await adminApi.courseAliases(3)).toEqual(aliases)
    await adminApi.deleteCourseAlias(3, 7)

    expect(httpMock.get).toHaveBeenNthCalledWith(1, '/admin/courses/3')
    expect(httpMock.get).toHaveBeenNthCalledWith(2, '/admin/courses/3/aliases', {
      params: { limit: 50, offset: 0 },
    })
    expect(httpMock.delete).toHaveBeenCalledWith('/admin/courses/3/aliases/7')
  })
})
