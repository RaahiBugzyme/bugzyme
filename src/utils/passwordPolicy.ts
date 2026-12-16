export const PASSWORD_REQUIREMENTS = 'Use 8?128 characters, including uppercase and lowercase letters, a number, and a special symbol (e.g. !@#$%).'

export function isValidPassword(password: string): boolean {
  return password.length >= 8 && password.length <= 128
    && /[A-Z]/.test(password) && /[a-z]/.test(password)
    && /[0-9]/.test(password) && /[^A-Za-z0-9\s]/.test(password)
}
