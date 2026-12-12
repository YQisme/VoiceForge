export const maxReferenceBytes = 10 * 1024 * 1024

export async function readReference(file) {
  const wav = /\.mp3$/i.test(file.name) ? await decodeMp3(file) : file
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(reader.result.split(',')[1])
    reader.onerror = () => reject(new Error('无法读取参考音频，请重新选择文件。'))
    reader.readAsDataURL(wav)
  })
}

async function decodeMp3(file) {
  const sampleRate = 24_000
  let audio
  try {
    const context = new OfflineAudioContext(1, 1, sampleRate)
    audio = await context.decodeAudioData(await file.arrayBuffer())
  } catch {
    throw new Error('无法解码这段 MP3，请确认文件可以正常播放。')
  }
  // XTTS only uses the first 30 seconds. Keep long MP3s within the upload size limit.
  const frames = Math.min(audio.length, sampleRate * 30)
  const channels = Array.from({ length: audio.numberOfChannels }, (_, index) => audio.getChannelData(index))
  const dataBytes = frames * 2
  const wav = new DataView(new ArrayBuffer(44 + dataBytes))
  wav.setUint32(0, 0x52494646) // RIFF
  wav.setUint32(4, 36 + dataBytes, true)
  wav.setUint32(8, 0x57415645) // WAVE
  wav.setUint32(12, 0x666d7420) // fmt
  wav.setUint32(16, 16, true)
  wav.setUint16(20, 1, true)
  wav.setUint16(22, 1, true)
  wav.setUint32(24, sampleRate, true)
  wav.setUint32(28, sampleRate * 2, true)
  wav.setUint16(32, 2, true)
  wav.setUint16(34, 16, true)
  wav.setUint32(36, 0x64617461) // data
  wav.setUint32(40, dataBytes, true)
  for (let frame = 0; frame < frames; frame++) {
    let sample = 0
    for (const channel of channels) sample += channel[frame]
    const mono = Math.max(-1, Math.min(1, sample / channels.length))
    wav.setInt16(44 + frame * 2, Math.round(mono * 32767), true)
  }
  return new Blob([wav.buffer], { type: 'audio/wav' })
}
