/** 待验证账号只能停留在登录页、认证页或本人资料页。 */
export function pendingAccountRedirect(
  isPending: boolean,
  targetName: unknown,
): { name: 'verification' } | null {
  if (
    !isPending ||
    targetName === 'verification' ||
    targetName === 'profile' ||
    targetName === 'login'
  ) {
    return null
  }
  return { name: 'verification' }
}
