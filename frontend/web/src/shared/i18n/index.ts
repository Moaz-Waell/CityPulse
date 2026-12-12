import i18n from 'i18next'
import { initReactI18next } from 'react-i18next'
import ar from './ar.json'
import en from './en.json'

/** English first; Arabic carries the same keys (checked by i18n.test.ts). */
export const SUPPORTED_LANGUAGES = ['en', 'ar'] as const
export type Language = (typeof SUPPORTED_LANGUAGES)[number]

/** `localStorage` key of the console language (P6-02 R7, architecture §21.3). */
export const LANGUAGE_STORAGE_KEY = 'cp.lang'

export const resources = {
  en: { translation: en },
  ar: { translation: ar },
} as const

export function isLanguage(value: unknown): value is Language {
  return typeof value === 'string' && (SUPPORTED_LANGUAGES as readonly string[]).includes(value)
}

/** The saved console language, or English. Storage may be blocked (private mode): never throws. */
export function initialLanguage(): Language {
  try {
    const saved = window.localStorage.getItem(LANGUAGE_STORAGE_KEY)
    return isLanguage(saved) ? saved : 'en'
  } catch {
    return 'en'
  }
}

function applyDocumentLanguage(lang: Language): void {
  document.documentElement.lang = lang
  document.documentElement.dir = lang === 'ar' ? 'rtl' : 'ltr'
}

const startLanguage = initialLanguage()

void i18n.use(initReactI18next).init({
  resources,
  lng: startLanguage,
  fallbackLng: 'en',
  interpolation: { escapeValue: false },
  initAsync: false,
  returnNull: false,
})

// Start-up: the whole console (every route, the login page included) opens in the saved language.
applyDocumentLanguage(startLanguage)

/** Sets the i18n language and the document direction (RTL for Arabic), and remembers the choice. */
export function setLanguage(lang: Language): void {
  void i18n.changeLanguage(lang)
  applyDocumentLanguage(lang)
  try {
    window.localStorage.setItem(LANGUAGE_STORAGE_KEY, lang)
  } catch {
    // Blocked storage: the switch still works for this tab.
  }
}

export default i18n
