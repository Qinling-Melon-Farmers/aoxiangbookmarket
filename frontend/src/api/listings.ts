/** 出售信息接口：发布 / 列表 / 详情 / 修改 / 图片上传。 */

import { http } from './client'
import type { DeliveryMode, Listing, ListingCondition, ListingImage, ListingStatus, Page } from '@/types/api'

export interface ListingQuery {
  textbook_id?: number
  course_id?: number
  college_id?: number
  grade?: number
  min_price_fen?: number
  max_price_fen?: number
  sort?: 'newest' | 'price_asc' | 'price_desc'
  limit?: number
  offset?: number
}

/** 教材不在库时的内联创建字段（后端按标题去重）。 */
export interface TextbookInline {
  title: string
  isbn?: string | null
  author?: string | null
  publisher?: string | null
  edition?: string | null
}

export interface ListingCreatePayload {
  price_fen: number
  condition: ListingCondition
  delivery: DeliveryMode
  handoff_location: string
  description?: string | null
  course_id?: number | null
  textbook_id?: number
  textbook?: TextbookInline
}

export interface ListingUpdatePayload {
  price_fen?: number
  condition?: ListingCondition
  delivery?: DeliveryMode
  handoff_location?: string
  description?: string | null
  status?: ListingStatus
}

export const listingsApi = {
  async list(query: ListingQuery): Promise<Page<Listing>> {
    return (await http.get<Page<Listing>>('/listings', { params: query })).data
  },
  async mine(limit = 20, offset = 0): Promise<Page<Listing>> {
    return (await http.get<Page<Listing>>('/listings/mine', { params: { limit, offset } })).data
  },
  async detail(id: number): Promise<Listing> {
    return (await http.get<Listing>(`/listings/${id}`)).data
  },
  async create(payload: ListingCreatePayload): Promise<Listing> {
    return (await http.post<Listing>('/listings', payload)).data
  },
  async update(id: number, payload: ListingUpdatePayload): Promise<Listing> {
    return (await http.patch<Listing>(`/listings/${id}`, payload)).data
  },
  async uploadImage(id: number, file: File): Promise<ListingImage> {
    const form = new FormData()
    form.append('file', file)
    return (await http.post<ListingImage>(`/listings/${id}/images`, form)).data
  },
}
