import { describe, expect, it } from 'vitest'

import {
  catalogRelationLabel,
  DELIVERY_MODES,
  visibleListingContact,
} from './listingPresentation'
import type { Listing } from '@/types/api'

const seller = {
  id: 2,
  nickname: '同学',
  grade: 2023,
  contact: 'wx-example',
  college: null,
}

describe('商品交付与联系方式展示', () => {
  it('交付方式仅包含两种线下交接模式', () => {
    expect(DELIVERY_MODES).toEqual(['买家自取', '卖家送达'])
  })

  it('明确区分教务关联教材与用户补充教材', () => {
    expect(catalogRelationLabel(true)).toBe('教务关联教材')
    expect(catalogRelationLabel(false)).toBe('补充教材')
  })

  it('严格服从后端 contact_visible，不因字段存在而提前显示', () => {
    const hidden = { seller, contact_visible: false } satisfies Pick<Listing, 'seller' | 'contact_visible'>
    const visible = { seller, contact_visible: true } satisfies Pick<Listing, 'seller' | 'contact_visible'>
    expect(visibleListingContact(hidden)).toBeNull()
    expect(visibleListingContact(visible)).toBe('wx-example')
  })

  it('已解锁但未填写联系方式时给出站内留言提示', () => {
    expect(
      visibleListingContact({ seller: { ...seller, contact: null }, contact_visible: true }),
    ).toBe('对方未填写，请通过留言联系')
  })
})
