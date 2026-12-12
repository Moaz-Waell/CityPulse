import type { TFunction } from 'i18next'
import type { Message } from '../model/problems'

export const messageText = (t: TFunction, m: Message): string => ('key' in m ? t(m.key) : m.text)
