<script setup>
import { onBeforeUnmount, ref, watch } from 'vue'
import { voices, voiceGroups } from '../shared/voices.js'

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
let request

function stop() {
  const audio = player.value
  request?.abort()
  request = undefined
  audio.pause()
  audio.removeAttribute('src')
  audio.load()
  if (audioUrl.value) URL.revokeObjectURL(audioUrl.value)
  audioUrl.value = ''
  state.value = 'idle'
  status.value = '已停止'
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

async function play() {
  const text = message.value.trim()
  if (!text) return
  stop()
  const controller = new AbortController()
  request = controller
  state.value = 'starting'
  status.value = '服务器正在合成语音，首次使用音色需要加载模型…'
  const timeout = setTimeout(() => controller.abort(), 65_000)
  try {
    const response = await fetch('/api/synthesize', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text, voice: selected.value, length_scale: 1 / rate.value }),
      signal: controller.signal,
    })
    if (response.status === 503) throw new Error('服务器正在处理上一段语音，请稍后重试。')
    if (!response.ok || !response.headers.get('content-type')?.startsWith('audio/')) {
      throw new Error('合成失败，请检查服务器上的语音依赖和音色模型。')
    }
    const blob = await response.blob()
    if (request !== controller) return
    request = undefined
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
        <textarea id="message" v-model="message" maxlength="200" placeholder="输入你想朗读的文字"></textarea>
        <div class="editor-tools">
          <button @click="message = sample">中文示例</button>
          <span>{{ message.length }} / 200</span>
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
      </section>
      <footer>
        <button class="primary" @click="play" :disabled="state === 'starting' || !selected || !message.trim()">▶ {{ state === 'idle' ? '播放语音' : '重新播放' }}</button>
        <button @click="togglePause" :disabled="state !== 'playing' && state !== 'paused'">{{ state === 'paused' ? '继续' : '暂停' }}</button>
        <button @click="stop" :disabled="state === 'idle'">停止</button>
        <span role="status">{{ status }}</span>
        <div class="audio-output" v-show="audioUrl">
          <audio ref="player" controls aria-label="朗读音频" @ended="onEnded" @playing="onPlaying" @pause="onPause"></audio>
          <a :href="audioUrl" download="语音试音.wav">下载 WAV</a>
        </div>
      </footer>
    </div>
  </main>
</template>
