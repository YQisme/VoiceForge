import { spawn } from 'node:child_process'
import { once } from 'node:events'
import { createInterface } from 'node:readline'
import { existsSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { voiceIds } from '../shared/voices.js'
import { hasPauseMarkup, maxMarkedSpeechLength } from '../shared/speech-text.js'
import { exportAudio } from './audio-export.js'

const models = fileURLToPath(new URL('../models/', import.meta.url))
const localPython = fileURLToPath(new URL(
  process.platform === 'win32' ? '../.venv/Scripts/python.exe' : '../.venv/bin/python',
  import.meta.url,
))
const python = process.env.PIPER_PYTHON || (existsSync(localPython) ? localPython : 'python3')
const maxReferenceBytes = 10 * 1024 * 1024
const cloneFiles = ['config.json', 'model.pth', 'vocab.json']
export function speechApi() {
  return {
    name: 'local-speech-api',
    configureServer(server) {
      let busy = false
      let worker
      const cache = new Map()
      const cacheLimit = 16 * 1024 * 1024
      let cacheBytes = 0

      function getWorker() {
        if (worker) return worker
        const script = fileURLToPath(new URL('./speech_worker.py', import.meta.url))
        const child = spawn(python, ['-X', 'utf8', script, models], {
          env: { ...process.env, HF_HUB_OFFLINE: process.env.HF_HUB_OFFLINE ?? '1' },
          stdio: ['pipe', 'pipe', 'inherit'],
        })
        const lines = createInterface({ input: child.stdout })
        worker = { child, lines }
        child.stdin.on('error', () => {})
        child.on('error', error => server.config.logger.error(String(error)))
        child.once('close', () => {
          if (worker?.child === child) worker = undefined
        })
        return worker
      }

      server.httpServer?.once('listening', getWorker)
      server.httpServer?.once('close', () => worker?.child.kill())
      async function synthesize(req, res, cloning = false) {
        if (req.method !== 'POST') return res.writeHead(405).end()
        let acquired = false
        try {
          const chunks = []
          let size = 0
          const bodyLimit = (cloning ? Math.ceil(maxReferenceBytes / 3) * 4 : 0) + 32_768
          if (Number(req.headers['content-length']) > bodyLimit) return res.writeHead(413).end()
          for await (const chunk of req.iterator({ destroyOnReturn: false })) {
            size += chunk.length
            if (size > bodyLimit) return res.writeHead(413).end()
            chunks.push(chunk)
          }
          const { text, voice, length_scale: speed, reference } = JSON.parse(Buffer.concat(chunks)) ?? {}
          if (typeof text !== 'string' || !text.trim() || text.length > maxMarkedSpeechLength ||
              (!cloning && !voiceIds.has(voice)) || !Number.isFinite(speed) || speed < 0.5 || speed > 2) {
            return res.writeHead(400).end()
          }
          if (cloning) {
            if (typeof reference !== 'string' || !/^UklGR[A-Za-z0-9+/]+={0,2}$/.test(reference) ||
                reference.length % 4 !== 0 || Buffer.byteLength(reference, 'base64') > maxReferenceBytes) {
              return res.writeHead(422).end()
            }
            if (!cloneFiles.every(file => existsSync(fileURLToPath(new URL('../models/xtts-v2/' + file, import.meta.url))))) {
              return res.writeHead(424).end()
            }
          }
          const key = JSON.stringify({ text: text.trim(), voice: cloning ? 'clone' : voice, speed,
            reference: cloning ? reference : undefined })
          const headers = { 'Content-Type': 'audio/wav', 'Cache-Control': 'no-store' }
          const cached = cloning ? undefined : cache.get(key)
          if (cached) {
            cache.delete(key)
            cache.set(key, cached)
            return res.writeHead(200, headers).end(cached)
          }
          if (busy) return res.writeHead(503).end()
          busy = true
          acquired = true
          const { child, lines } = getWorker()
          const controller = new AbortController()
          const timeout = setTimeout(() => {
            controller.abort()
            child.kill()
            if (worker?.child === child) worker = undefined
          }, cloning || hasPauseMarkup(text) ? 300_000 : 60_000)
          const onClose = () => controller.abort()
          child.once('close', onClose)
          let encoded
          try {
            const reply = once(lines, 'line', { signal: controller.signal })
            child.stdin.write(key + '\n')
            encoded = (await reply)[0]
          } finally {
            clearTimeout(timeout)
            child.off('close', onClose)
          }
          if (encoded === 'error') throw new Error('Speech synthesis failed')
          if (encoded === 'invalid-reference') return res.writeHead(422).end()
          if (['invalid-pronunciation', 'invalid-pause', 'invalid-speech-text', 'unsupported-pronunciation'].includes(encoded)) {
            return res.writeHead(400, { 'Content-Type': 'application/json' }).end(JSON.stringify({ error: encoded }))
          }
          const wav = Buffer.from(encoded, 'base64')
          if (!cloning && wav.length <= cacheLimit) {
            while (cacheBytes + wav.length > cacheLimit) {
              const [oldKey, oldWav] = cache.entries().next().value
              cacheBytes -= oldWav.length
              cache.delete(oldKey)
            }
            cache.set(key, wav)
            cacheBytes += wav.length
          }
          res.writeHead(200, headers).end(wav)
        } catch (error) {
          server.config.logger.error(String(error))
          res.writeHead(error instanceof SyntaxError ? 400 : 500).end()
        } finally {
          if (acquired) busy = false
        }
      }
      server.middlewares.use('/api/synthesize', (req, res) => synthesize(req, res))
      server.middlewares.use('/api/clone', (req, res) => synthesize(req, res, true))
      server.middlewares.use('/api/audio-export', exportAudio)
    },
  }
}
