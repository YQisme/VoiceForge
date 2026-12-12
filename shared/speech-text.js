export const maxSpeechLength = 200
export const maxMarkedSpeechLength = 4800

export function spokenTextLength(text) {
  return text.replace(/【([^【】:：]+)[:：][^【】]*】/g, (_, reading) => reading === '停顿' ? '' : reading).trim().length
}

export function hasPauseMarkup(text) {
  return /【停顿[:：]/.test(text)
}
