import { spawn } from 'node:child_process'
import { once } from 'node:events'
import { createInterface } from 'node:readline'
import { existsSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { voiceIds } from '../shared/voices.js'

const models = fileURLToPath(new URL('../models/', import.meta.url))
const localPython = fileURLToPath(new URL(
  process.platform === 'win32' ? '../.venv/Scripts/python.exe' : '../.venv/bin/python',
  import.meta.url,
))
const python = process.env.PIPER_PYTHON || (existsSync(localPython) ? localPython : 'python3')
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
      server.middlewares.use('/api/synthesize', async (req, res) => {
        if (req.method !== 'POST') return res.writeHead(405).end()
        let acquired = false
        try {
          const chunks = []
          let size = 0
          for await (const chunk of req) {
            size += chunk.length
            if (size > 4096) return res.writeHead(413).end()
            chunks.push(chunk)
          }
          const { text, voice, length_scale: speed } = JSON.parse(Buffer.concat(chunks))
          if (typeof text !== 'string' || !text.trim() || text.length > 200 ||
              !voiceIds.has(voice) || !Number.isFinite(speed) || speed < 0.5 || speed > 2) {
            return res.writeHead(400).end()
          }
          const key = JSON.stringify({ text: text.trim(), voice, speed })
          const headers = { 'Content-Type': 'audio/wav', 'Cache-Control': 'no-store' }
          const cached = cache.get(key)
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
          }, 60_000)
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
          const wav = Buffer.from(encoded, 'base64')
          if (wav.length <= cacheLimit) {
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
      })
    },
  }
}
