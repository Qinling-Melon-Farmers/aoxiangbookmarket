/** 与 backend/app/schemas 下公开契约同步的前端类型。 */

export interface Page<T> { items: T[]; total: number; limit: number; offset: number }
export interface College { id: number; code: string; name: string; campus: string | null }
export type UserStatus = '待验证' | '正常' | '封禁'
export type VerificationMethod = 'email' | 'campus_card'
export interface SellerBrief { id: number; nickname: string; grade: number; contact: string | null; college: College | null }
export interface User {
  id: number; student_id: string; nickname: string; student_type: '本科'; grade: number
  campus_email: string | null; verification_method: VerificationMethod; contact: string | null
  role: 'student' | 'admin'; status: UserStatus; created_at: string; college: College | null
}
export interface Textbook { id: number; title: string; isbn: string | null; author: string | null; publisher: string | null; edition: string | null }
export interface TextbookSearchItem extends Textbook { on_sale_count: number }
export interface CourseBrief { id: number; course_code: string; name: string }
export interface CatalogAlias { id: number; alias: string; source: string }
export interface Course extends CourseBrief { latest_term: string | null; available_terms: string[]; textbooks: Textbook[] }
export interface TeachingUnit { source_code: string; name: string }
export interface CourseOffering { id: number; lesson_code: string; term: string; credit: number | null; teaching_unit: TeachingUnit | null; textbooks: Textbook[] }
export interface ListingImage { id: number; path: string; sort: number }
export type ListingCondition = '全新' | '九成新' | '八成新及以下'
export type DeliveryMode = '买家自取' | '卖家送达'
export type ListingStatus = '在售' | '已预留' | '已售' | '已下架'
export interface Listing {
  id: number; price_fen: number; condition: ListingCondition; delivery: DeliveryMode
  handoff_location: string; description: string | null; status: ListingStatus; views: number
  created_at: string; textbook: Textbook; course: CourseBrief | null; college: College | null
  seller: SellerBrief; images: ListingImage[]; contact_visible: boolean; catalog_relation: boolean
}
export interface Message { id: number; listing_id: number; from_user_id: number; to_user_id: number; content: string; is_read: boolean; created_at: string }
export interface Conversation { listing_id: number; listing_title: string | null; peer: SellerBrief; last_message: string; last_time: string; unread: number }
export interface BusinessSession { session_scope: 'business'; access_token: string; refresh_token: string; token_type: 'bearer'; user: User }
export interface VerificationSession { session_scope: 'verification'; verification_token: string; token_type: 'bearer'; user: User }
export type LoginOut = BusinessSession | VerificationSession
export interface RegisterOut extends VerificationSession { dev_code: string | null; sent_by_mail: boolean }
export interface SendCodeOut { sent: boolean; dev_code: string | null }
export type VerificationStatus = '待审核' | '通过' | '拒绝' | '已过期'
export interface VerificationRequest { id: number; method: 'campus_card'; status: VerificationStatus; review_reason: string | null; reviewed_at: string | null; expires_at: string; created_at: string; material_count: number }
export interface VerificationMaterial { id: number; media_type: string; size: number; sha256: string; created_at: string }
export interface VerificationRequestAdmin extends VerificationRequest { user: User; reviewer_id: number | null; materials: VerificationMaterial[] }
