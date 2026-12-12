import { execFile } from 'node:child_process'
import { existsSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

const maxBytes = 10 * 1024 * 1024
const portableFfmpeg = fileURLToPath(new URL('../.run/ffmpeg.exe', import.meta.url))
const formats = {
  wav: { codec: 'pcm_s16le', type: 'audio/wav' },
  mp3: { codec: 'libmp3lame', type: 'audio/mpeg' },
}

export async function exportAudio(req, res) {
  if (req.method !== 'POST') return res.writeHead(405).end()
  const query = new URL(req.url, 'http://localhost').searchParams
  const speed = Number(query.get('speed'))
  const format = query.get('format')
  if (!Object.hasOwn(formats, format) || !Number.isFinite(speed) || speed < 0.5 || speed > 2) {
    return res.writeHead(400).end()
  }
  if (Number(req.headers['content-length']) > maxBytes) return res.writeHead(413).end()

  try {
    const chunks = []
    let size = 0
    for await (const chunk of req.iterator({ destroyOnReturn: false })) {
      size += chunk.length
      if (size > maxBytes) return res.writeHead(413).end()
      chunks.push(chunk)
    }
    const wav = Buffer.concat(chunks)
    // The clone worker writes a 44-byte header followed by mono 24 kHz PCM.
    if (wav.length <= 44 || wav.toString('ascii', 0, 4) !== 'RIFF' ||
        wav.toString('ascii', 8, 16) !== 'WAVEfmt ' || wav.readUInt32LE(16) !== 16 ||
        wav.readUInt16LE(20) !== 1 || wav.readUInt16LE(22) !== 1 ||
        wav.readUInt32LE(24) !== 24000 || wav.readUInt16LE(34) !== 16 ||
        wav.toString('ascii', 36, 40) !== 'data' ||
        wav.readUInt32LE(40) !== wav.length - 44 || wav.length % 2 !== 0) {
      return res.writeHead(422).end()
    }

    const { codec, type } = formats[format]
    // WAV needs a seekable output to write its final lengths. Capture raw PCM
    // from FFmpeg and construct the WAV header after the full output arrives.
    const outputFormat = format === 'wav' ? 's16le' : 'mp3'
    const data = await new Promise((resolve, reject) => {
      const executable = process.env.FFMPEG_PATH ||
        (process.platform === 'win32' && existsSync(portableFfmpeg) ? portableFfmpeg : 'ffmpeg')
      const ffmpeg = execFile(executable, [
        '-hide_banner', '-loglevel', 'error',
        '-f', 's16le', '-ar', '24000', '-ac', '1', '-i', 'pipe:0',
        '-af', 'atempo=' + speed, '-c:a', codec, '-f', outputFormat, 'pipe:1',
      ], { encoding: 'buffer', timeout: 30_000, maxBuffer: maxBytes * 2, windowsHide: true },
      (error, stdout) => error ? reject(error) : resolve(stdout))
      ffmpeg.stdin.on('error', () => {})
      ffmpeg.stdin.end(wav.subarray(44))
    })
    let output = data
    if (format === 'wav') {
      const header = Buffer.from(wav.subarray(0, 44))
      header.writeUInt32LE(36 + data.length, 4)
      header.writeUInt32LE(data.length, 40)
      output = Buffer.concat([header, data])
    }
    res.writeHead(200, { 'Content-Type': type, 'Cache-Control': 'no-store' }).end(output)
  } catch (error) {
    if (!res.destroyed) res.writeHead(error.code === 'ENOENT' ? 424 : 500).end()
  }
}
