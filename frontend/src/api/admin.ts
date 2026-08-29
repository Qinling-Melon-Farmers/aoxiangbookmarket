/** 管理端治理接口；页面在后端对应能力可用时调用。 */
import { http } from './client'
import type {
  CatalogAlias,
  CourseBrief,
  Listing,
  ListingStatus,
  Page,
  Textbook,
} from '@/types/api'

export const adminApi = {
  async updateListingStatus(id: number, status: ListingStatus): Promise<Listing> {
    return (await http.patch<Listing>(`/admin/listings/${id}/status`, { status })).data
  },
  async updateCourse(id: number, data: { name: string }): Promise<CourseBrief> {
    return (await http.patch<CourseBrief>(`/admin/courses/${id}`, data)).data
  },
  async getCourse(id: number): Promise<CourseBrief> {
    return (await http.get<CourseBrief>(`/admin/courses/${id}`)).data
  },
  async courseAliases(id: number, limit = 50, offset = 0): Promise<Page<CatalogAlias>> {
    return (
      await http.get<Page<CatalogAlias>>(`/admin/courses/${id}/aliases`, {
        params: { limit, offset },
      })
    ).data
  },
  async addCourseAlias(id: number, alias: string): Promise<CatalogAlias> {
    return (await http.post<CatalogAlias>(`/admin/courses/${id}/aliases`, { alias })).data
  },
  async deleteCourseAlias(courseId: number, aliasId: number): Promise<void> {
    await http.delete(`/admin/courses/${courseId}/aliases/${aliasId}`)
  },
  async getTextbook(id: number): Promise<Textbook> {
    return (await http.get<Textbook>(`/admin/textbooks/${id}`)).data
  },
  async textbookAliases(id: number, limit = 50, offset = 0): Promise<Page<CatalogAlias>> {
    return (
      await http.get<Page<CatalogAlias>>(`/admin/textbooks/${id}/aliases`, {
        params: { limit, offset },
      })
    ).data
  },
  async updateTextbook(
    id: number,
    data: Partial<Pick<Textbook, 'title' | 'isbn' | 'author' | 'publisher' | 'edition'>>,
  ): Promise<Textbook> {
    return (await http.patch<Textbook>(`/admin/textbooks/${id}`, data)).data
  },
  async addTextbookAlias(id: number, alias: string): Promise<CatalogAlias> {
    return (await http.post<CatalogAlias>(`/admin/textbooks/${id}/aliases`, { alias })).data
  },
  async deleteTextbookAlias(textbookId: number, aliasId: number): Promise<void> {
    await http.delete(`/admin/textbooks/${textbookId}/aliases/${aliasId}`)
  },
}
