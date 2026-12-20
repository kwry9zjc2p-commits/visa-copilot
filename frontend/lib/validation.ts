export const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export const PASSWORD_MIN_LENGTH = 15;
export const PASSWORD_MAX_LENGTH = 128;

/** Mirrors the backend's Unicode code-point length policy for early registration feedback. */
export function meetsPasswordPolicy(password: string): boolean {
  const codePoints = Array.from(password).length;
  return codePoints >= PASSWORD_MIN_LENGTH && codePoints <= PASSWORD_MAX_LENGTH;
}
