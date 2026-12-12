<script setup>
import { onBeforeUnmount, ref, watch } from 'vue'
import { voices, voiceGroups } from '../shared/voices.js'
import { hasPauseMarkup, maxMarkedSpeechLength, maxSpeechLength, spokenTextLength } from '../shared/speech-text.js'
import { maxReferenceBytes, readReference } from './reference-audio.js'

const bars = [12, 28, 19, 45, 64, 34, 54, 82, 100, 61, 37, 67, 91, 58, 29, 44, 19, 32, 13]
const sample = '傍晚的风穿过街道，路灯一盏盏亮了起来。找个舒服的位置，听听这段文字在不同音色下的变化。'
const message = ref(sample)
const selected = ref(voices[0].id)
const rate = ref(1)
const volume = ref(1)
const state = ref('idle')
const status = ref('准备就绪')
const player = ref(null)
const audioUrl = ref('')
const referenceFile = ref(null)
const referenceError = ref('')
const cloneMessage = ref('')
const cloneAudio = ref(null)
const postRate = ref(1)
const exporting = ref(false)
const exportStatus = ref('')
let request
let exportRequest

function chooseReference(event) {
  const file = event.target.files[0]
  referenceFile.value = null
  referenceError.value = ''
  if (!file) return
  if (!/\.(mp3|wav)$/i.test(file.name) || file.size > maxReferenceBytes) {
    referenceError.value = '请选择不超过 10 MiB 的 MP3 或 WAV 文件。'
    event.target.value = ''
    return
  }
  referenceFile.value = file
}

function stop() {
  const audio = player.value
  request?.abort()
  request = undefined
  exportRequest?.abort()
  exportRequest = undefined
  exporting.value = false
  exportStatus.value = ''
  cloneAudio.value = null
  postRate.value = 1
  audio.pause()
  audio.playbackRate = 1
  audio.removeAttribute('src')
  audio.load()
  if (audioUrl.value) URL.revokeObjectURL(audioUrl.value)
  audioUrl.value = ''
  state.value = 'idle'
  status.value = '已停止'
}

function stopPlayback() {
  if (!cloneAudio.value) return stop()
  player.value.pause()
  player.value.currentTime = 0
  state.value = 'idle'
  status.value = '已停止'
}

async function downloadClone(format) {
  if (!cloneAudio.value || exporting.value) return
  const speed = postRate.value
  const controller = new AbortController()
  exportRequest = controller
  exporting.value = true
  exportStatus.value = '正在导出…'
  try {
    const query = new URLSearchParams({ format, speed: String(speed) })
    const response = await fetch('/api/audio-export?' + query, {
      method: 'POST',
      headers: { 'Content-Type': 'audio/wav' },
      body: cloneAudio.value,
      signal: controller.signal,
    })
    if (response.status === 424) throw new Error('服务器未找到 FFmpeg，无法导出音频。')
    if (!response.ok) throw new Error('音频导出失败，请重试。')
    const blob = await response.blob()
    if (exportRequest !== controller) return
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = '克隆语音-' + speed.toFixed(1) + 'x.' + format
    link.click()
    setTimeout(() => URL.revokeObjectURL(url), 30_000)
    exportStatus.value = '已生成 ' + format.toUpperCase() + ' 下载'
  } catch (error) {
    if (exportRequest === controller) exportStatus.value = error.message
  } finally {
    if (exportRequest === controller) {
      exportRequest = undefined
      exporting.value = false
    }
  }
}

async function resume() {
  const source = audioUrl.value
  try {
    await player.value.play()
    if (source !== audioUrl.value) return
    state.value = 'playing'
    status.value = '正在朗读'
  } catch (error) {
    if (source !== audioUrl.value) return
    state.value = 'paused'
    status.value = error.name === 'NotAllowedError' ? '音频已生成，点击继续播放。' : '无法播放生成的音频。'
  }
}

async function play(cloning) {
  const text = (cloning ? cloneMessage.value : message.value).trim()
  if (state.value === 'starting' || !text || (cloning && !referenceFile.value)) return
  stop()
  const controller = new AbortController()
  request = controller
  state.value = 'starting'
  status.value = cloning ? '正在处理参考录音…' : '服务器正在合成语音，首次使用音色需要加载模型…'
  const timeout = setTimeout(() => controller.abort(), cloning || hasPauseMarkup(text) ? 305_000 : 65_000)
  try {
    const reference = cloning ? await readReference(referenceFile.value) : undefined
    if (request !== controller) return
    if (cloning) status.value = '服务器正在克隆音色，首次使用需要加载模型…'
    const response = await fetch(cloning ? '/api/clone' : '/api/synthesize', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text, voice: cloning ? undefined : selected.value, length_scale: 1 / rate.value, reference }),
      signal: controller.signal,
    })
    if (response.status === 503) throw new Error('服务器正在处理上一段语音，请稍后重试。')
    if (response.status === 424) throw new Error('服务器尚未安装 XTTS-v2 模型。')
    if (response.status === 422) throw new Error('参考录音无效，请选择可播放的 MP3 或 PCM WAV。')
    if (response.status === 413) throw new Error('参考音频超过上传大小限制。')
    if (response.status === 400) {
      const { error } = await response.json().catch(() => ({}))
      if (error === 'invalid-pronunciation') throw new Error('发音标注无效，请使用【重:chong2】这样的格式。')
      if (error === 'invalid-pause') throw new Error('请把【停顿:300ms】放在正文中间。每处填 1–5000 毫秒，总停顿最多 30 秒。')
      if (error === 'unsupported-pronunciation') throw new Error('普通朗读找不到这个声调的同音字，可在音色克隆中使用此拼音。')
      throw new Error(`请检查朗读文本，正文最多 ${maxSpeechLength} 字。`)
    }
    if (!response.ok || !response.headers.get('content-type')?.startsWith('audio/')) {
      throw new Error('合成失败，请检查服务器上的语音依赖和音色模型。')
    }
    const blob = await response.blob()
    if (request !== controller) return
    request = undefined
    if (cloning) cloneAudio.value = blob
    audioUrl.value = URL.createObjectURL(blob)
    const audio = player.value
    audio.src = audioUrl.value
    audio.muted = false
    audio.volume = volume.value
    await resume()
  } catch (error) {
    if (request !== controller) return
    request = undefined
    state.value = 'idle'
    status.value = controller.signal.aborted ? '合成超时，请重试。' : error.message
  } finally {
    clearTimeout(timeout)
  }
}

function togglePause() {
  if (state.value === 'paused') return resume()
  player.value.pause()
  state.value = 'paused'
  status.value = '已暂停'
}

function onEnded() {
  state.value = 'idle'
  status.value = '朗读完成'
}
function onPlaying() {
  if (!audioUrl.value) return
  state.value = 'playing'
  status.value = '正在朗读'
}
function onPause() {
  if (state.value !== 'playing' || player.value.ended) return
  state.value = 'paused'
  status.value = '已暂停'
}
watch(volume, value => { player.value.volume = value })
watch(postRate, value => {
  player.value.preservesPitch = true
  player.value.playbackRate = value
})
onBeforeUnmount(stop)

</script>

<template>
  <main>
    <header>
      <div>
        <h1>语音试音室</h1>
        <p>输入一段文字，听听不同音色的朗读效果。</p>
      </div>
      <div class="wave" :class="{ active: state === 'playing' }" aria-hidden="true">
        <i v-for="(height, index) in bars" :key="index"
          :style="{ height: height + '%', animationDelay: index * -55 + 'ms' }"></i>
      </div>
    </header>
    <div class="desk">
      <section class="editor">
        <label class="heading" for="message">朗读文本</label>
        <textarea id="message" v-model="message" :maxlength="maxMarkedSpeechLength" aria-describedby="reading-markup-hint" placeholder="输入你想朗读的文字"></textarea>
        <p id="reading-markup-hint" class="hint">用【重:chong2】指定拼音和声调，用【停顿:300ms】在两字间插入停顿。</p>
        <div class="editor-tools">
          <button @click="message = sample">中文示例</button>
          <span>{{ spokenTextLength(message) }} / {{ maxSpeechLength }}</span>
        </div>
      </section>
      <section class="controls">
        <label class="heading" for="voice">选择音色</label>
        <select id="voice" v-model="selected">
          <option v-for="voice in voices" :key="voice.id" :value="voice.id">
            {{ voice.name }}（普通话）
          </option>
          <optgroup v-for="group in voiceGroups" :key="group.name" :label="group.name">
            <option v-for="voice in group.voices" :key="voice.id" :value="voice.id">{{ voice.name }}</option>
          </optgroup>
        </select>
        <p class="hint">由服务器离线合成普通话</p>
        <label>语速 <output>{{ rate.toFixed(1) }}×</output>
          <input v-model.number="rate" type="range" min="0.5" max="2" step="0.1">
        </label>
        <label>音量 <output>{{ Math.round(volume * 100) }}%</output>
          <input v-model.number="volume" type="range" min="0" max="1" step="0.05">
        </label>
        <button class="primary" @click="play(false)" :disabled="state === 'starting' || !message.trim()">播放语音</button>
      </section>
      <section class="clone" aria-labelledby="clone-heading">
        <h2 id="clone-heading">音色克隆</h2>
        <div class="clone-fields">
          <div>
            <label class="heading" for="reference-audio">参考录音</label>
            <input id="reference-audio" type="file" accept=".mp3,.wav,audio/mpeg,audio/wav" aria-describedby="reference-hint" @change="chooseReference">
            <p id="reference-hint" class="hint">上传本人或已获授权的 MP3 或 PCM WAV，文件最大 10 MiB。长录音取开头最多 30 秒。</p>
            <p v-if="referenceError" role="alert" class="hint">{{ referenceError }}</p>
          </div>
          <div>
            <label class="heading" for="clone-message">克隆朗读文本</label>
            <textarea id="clone-message" v-model="cloneMessage" :maxlength="maxMarkedSpeechLength" aria-describedby="clone-pronunciation-hint" placeholder="输入要用参考音色朗读的文字"></textarea>
            <p id="clone-pronunciation-hint" class="hint">【重:chong2】指定拼音和声调，1–4 表示一到四声，5 表示轻声。用「你【停顿:300ms】好」在两字间插入停顿。正文最多 200 字。</p>
            <button class="primary" @click="play(true)" :disabled="state === 'starting' || !referenceFile || !cloneMessage.trim()">生成并试听</button>
          </div>
        </div>
      </section>
      <footer>
        <button @click="togglePause" :disabled="state !== 'playing' && state !== 'paused'">{{ state === 'paused' ? '继续' : '暂停' }}</button>
        <button @click="stopPlayback" :disabled="state === 'idle'">停止</button>
        <span role="status">{{ status }}</span>
        <div class="audio-output" v-show="audioUrl">
          <audio ref="player" controls aria-label="朗读音频" @ended="onEnded" @playing="onPlaying" @pause="onPause"></audio>
          <a v-if="!cloneAudio" :href="audioUrl" download="语音试音.wav">下载 WAV</a>
          <div v-if="cloneAudio" class="clone-export">
            <label for="post-rate">后期语速 <output>{{ postRate.toFixed(1) }}×</output></label>
            <input id="post-rate" v-model.number="postRate" type="range" min="0.5" max="2" step="0.1" :disabled="exporting">
            <button @click="downloadClone('wav')" :disabled="exporting">下载 WAV</button>
            <button @click="downloadClone('mp3')" :disabled="exporting">下载 MP3</button>
            <p v-if="exportStatus" class="hint" role="status">{{ exportStatus }}</p>
          </div>
        </div>
      </footer>
    </div>
  </main>
</template>
