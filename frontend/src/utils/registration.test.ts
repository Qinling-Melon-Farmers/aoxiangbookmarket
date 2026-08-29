import { describe, expect, it } from 'vitest'

import { registrationCampusEmail, registrationDestination } from './registration'

describe('注册双路径', () => {
  it('邮箱路径提交规范化邮箱并进入验证码步骤', () => {
    expect(registrationCampusEmail('email', '  user@mail.nwpu.edu.cn ')).toBe(
      'user@mail.nwpu.edu.cn',
    )
    expect(registrationDestination('email')).toBe('email')
  })

  it('一卡通路径不提交邮箱并进入材料上传页', () => {
    expect(registrationCampusEmail('campus_card', 'should-not-send@example.com')).toBeNull()
    expect(registrationDestination('campus_card')).toBe('verification')
  })
})
