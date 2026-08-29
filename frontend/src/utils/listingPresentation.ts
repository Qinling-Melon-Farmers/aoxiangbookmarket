import type { DeliveryMode, Listing } from '@/types/api'

export const DELIVERY_MODES = ['买家自取', '卖家送达'] as const satisfies readonly DeliveryMode[]

export function catalogRelationLabel(catalogRelation: boolean): string {
  return catalogRelation ? '教务关联教材' : '补充教材'
}

/** 隐藏时返回 null；已解锁但卖家未填写时返回明确提示。 */
export function visibleListingContact(
  listing: Pick<Listing, 'contact_visible' | 'seller'>,
): string | null {
  if (!listing.contact_visible) return null
  return listing.seller.contact || '对方未填写，请通过留言联系'
}
