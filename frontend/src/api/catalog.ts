/** 公开目录接口：院系列表、课程检索、教材直搜。 */

import { http } from './client'
import type { College, Course, Page, TextbookSearchItem } from '@/types/api'

export const catalogApi = {
  async colleges(): Promise<College[]> {
    return (await http.get<Page<College>>('/colleges', { params: { limit: 50, offset: 0 } })).data.items
  },
  async searchCourses(q: string, limit = 20, offset = 0): Promise<Page<Course>> {
    return (await http.get<Page<Course>>('/courses', { params: { q, limit, offset } })).data
  },
  async searchTextbooks(q: string, limit = 20, offset = 0): Promise<Page<TextbookSearchItem>> {
    return (
      await http.get<Page<TextbookSearchItem>>('/search/textbooks', {
        params: { q, limit, offset },
      })
    ).data
  },
}
