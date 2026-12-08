// VOLTEO: framework-agnostic validators for the Contact ("Klient") create
// form — no Vue imports so these stay unit-testable in isolation. Every
// validator returns a Polish error string, or `null` when the value is valid.
// Required-ness is NOT enforced here (the caller decides whether an empty
// value is acceptable) — an empty/blank value always validates as `null`.

const NAME_CHARS_RE = /^[\p{L} .'-]+$/u
const DIGIT_RE = /\d/
// Deliberately permissive (format sanity, not full RFC 5322) — matches the
// level of strictness used elsewhere in the app for email fields.
const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

function isBlank(v) {
  return v === null || v === undefined || String(v).trim() === ''
}

/**
 * Shared implementation behind validateFirstName/validateLastName.
 * @param {string} v
 * @param {{ noDigits: string, invalid: string }} messages
 */
function validatePersonName(v, messages) {
  if (isBlank(v)) return null
  const value = String(v)

  if (DIGIT_RE.test(value)) return messages.noDigits
  if (!NAME_CHARS_RE.test(value)) return messages.invalid

  return null
}

export function validateFirstName(v) {
  return validatePersonName(v, {
    noDigits: 'Imię nie może zawierać cyfr.',
    invalid: 'Imię zawiera niedozwolone znaki.',
  })
}

export function validateLastName(v) {
  return validatePersonName(v, {
    noDigits: 'Nazwisko nie może zawierać cyfr.',
    invalid: 'Nazwisko zawiera niedozwolone znaki.',
  })
}

/** Strip everything but digits — the canonical PESEL form used for checksum + duplicate-check payloads. */
export function normalizePesel(v) {
  return String(v ?? '').replace(/\s+/g, '')
}

/**
 * PESEL checksum — MUST match the backend implementation.
 * Weights = [1,3,7,9,1,3,7,9,1,3] applied to digits[0..9];
 * control = (10 - (total % 10)) % 10; valid iff control === digits[10].
 */
const PESEL_WEIGHTS = [1, 3, 7, 9, 1, 3, 7, 9, 1, 3]

// PESEL control-digit checksum — disabled 2026-07-19 per request (too strict for
// current data). Flip to true (and re-deploy) to re-enable. Must match the backend
// guard flag `pesel_checksum_enabled` in ops/crm-contact-validation.py.
const PESEL_CHECKSUM_ENABLED = false

export function validatePesel(v) {
  if (isBlank(v)) return null
  const value = normalizePesel(v)

  if (value.length !== 11 || !/^\d{11}$/.test(value)) {
    return 'Numer PESEL musi składać się z 11 cyfr.'
  }

  if (!PESEL_CHECKSUM_ENABLED) return null

  const digits = value.split('').map(Number)
  const total = PESEL_WEIGHTS.reduce((sum, w, i) => sum + digits[i] * w, 0)
  const control = (10 - (total % 10)) % 10

  if (control !== digits[10]) {
    return 'Nieprawidłowy numer PESEL (błędna suma kontrolna).'
  }

  return null
}

export function validateEmail(v) {
  if (isBlank(v)) return null
  if (!EMAIL_RE.test(String(v).trim())) return 'Nieprawidłowy adres e-mail.'
  return null
}

/** Phone in canonical form: 9 digits for Polish numbers (a leading "48" is stripped from 11 digits), "+" and digits for foreign numbers written with a "+" or "00" prefix (E.164, 8 to 15 digits with the country code). */
export function normalizePhone(v) {
  const raw = String(v ?? '').trim()
  const digitsOnly = raw.replace(/\D/g, '')
  if (/^(\+|00)/.test(raw)) {
    const national = raw.startsWith('+') ? digitsOnly : digitsOnly.slice(2)
    if (!national.startsWith('48')) return `+${national}`
    return national.length === 11 ? national.slice(2) : national
  }
  if (digitsOnly.length === 11 && digitsOnly.startsWith('48')) {
    return digitsOnly.slice(2)
  }
  return digitsOnly
}

export function validatePhone(v) {
  if (isBlank(v)) return null
  const value = normalizePhone(v)
  if (value.startsWith('+')) {
    const len = value.length - 1
    if (len >= 8 && len <= 15) return null
  } else if (value.length === 9) return null
  return 'Podaj 9 cyfr albo numer zagraniczny z prefiksem kraju, np. +49 ...'
}

/** Format a valid 9-digit phone number as "+48 XXX XXX XXX"; returns the input unchanged (stringified) when it isn't exactly 9 digits, so partial/invalid input is never mangled. */
export function formatPhone(v) {
  const d = normalizePhone(v)
  if (d.length !== 9) return v == null ? '' : String(v)
  return `+48 ${d.slice(0, 3)} ${d.slice(3, 6)} ${d.slice(6, 9)}`
}
