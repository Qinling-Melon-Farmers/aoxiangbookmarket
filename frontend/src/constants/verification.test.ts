import { existsSync, readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

import { STUDENT_CARD_PRIVACY_NOTICE } from './verification'

describe('一卡通固定隐私提示', () => {
  it('与批准文案逐字一致', () => {
    expect(STUDENT_CARD_PRIVACY_NOTICE).toBe(
      '请上传校园一卡通正面照片或电子一卡通截图即可，无需上传背面或其他证件。材料仅用于本次学生身份审核，加密临时保存，不会长期留存或用于其他用途：通过后立即删除，未通过 7 日后删除，待审核超过 30 日自动删除。',
    )
  })

  it.each(['RegisterView.vue', 'VerificationView.vue'])('%s 使用同一固定常量', (filename) => {
    const frontendRoot = existsSync(resolve(process.cwd(), 'src', 'views'))
      ? process.cwd()
      : resolve(process.cwd(), 'frontend')
    const source = readFileSync(resolve(frontendRoot, 'src', 'views', filename), 'utf8')
    expect(source).toContain(':title="STUDENT_CARD_PRIVACY_NOTICE"')
  })
})
