/** 与后端 Pydantic Schema 一一对应的类型定义（见 backend/app/schemas/）。 */

export interface College {
  id: number
  code: string
  name: string
  campus: string | null
}

/** 卖家简况。contact 仅登录后由后端返回，游客恒为 null。 */
export interface SellerBrief {
  id: number
  real_name: string
  grade: number
  contact: string | null
  college: College | null
}

export interface User {
  id: number
  student_id: string
  real_name: string
  student_type: string
  grade: number
  email: string
  contact: string | null
  role: string
  status: string
  created_at: string
  college: College | null
}

/** 统一分页信封（backend/app/schemas/common.py Page[T]）。 */
export interface Page<T> {
  items: T[]
  total: number
  limit: number
  offset: number
}

export interface Textbook {
  id: number
  title: string
  isbn: string | null
  author: string | null
  publisher: string | null
  edition: string | null
}

/** 教材搜索结果项：附在售数量。 */
export interface TextbookSearchItem extends Textbook {
  on_sale_count: number
}

export interface CourseBrief {
  id: number
  course_code: string
  name: string
  term: string | null
}

export interface Course {
  id: number
  course_code: string
  name: string
  term: string | null
  college: College | null
  textbooks: Textbook[]
}

export interface ListingImage {
  id: number
  path: string
  sort: number
}

export type ListingStatus = '在售' | '已预留' | '已售' | '已下架'

export interface Listing {
  id: number
  price_fen: number
  condition: string
  delivery: string
  pickup_location: string
  description: string | null
  status: string
  views: number
  created_at: string
  textbook: Textbook
  course: CourseBrief | null
  college: College | null
  seller: SellerBrief
  images: ListingImage[]
}

export interface Message {
  id: number
  listing_id: number
  from_user_id: number
  to_user_id: number
  content: string
  is_read: boolean
  created_at: string
}

export interface Thread {
  listing_id: number
  peer: SellerBrief
  messages: Message[]
}

export interface Conversation {
  listing_id: number
  listing_title: string | null
  peer: SellerBrief
  last_message: string
  last_time: string
  unread: number
}

export interface TokenOut {
  access_token: string
  refresh_token: string
  token_type: string
  user: User
}

export interface RegisterOut {
  user: User
  /** 仅开发环境回显（dev_echo 通道），生产恒为 null。 */
  dev_code: string | null
  sent_by_mail: boolean
}

export interface SendCodeOut {
  sent: boolean
  dev_code: string | null
}
