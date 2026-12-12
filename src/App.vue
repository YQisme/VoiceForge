<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { voices, voiceGroups } from '../shared/voices.js'
import { hasPauseMarkup, maxMarkedSpeechLength, maxSpeechLength, spokenTextLength } from '../shared/speech-text.js'
import { maxReferenceBytes, readReference } from './reference-audio.js'
import { loadSavedVoices, removeSavedVoice, saveVoice } from './saved-voices.js'

const bars = [12, 28, 19, 45, 64, 34, 54, 82, 100, 61, 37, 67, 91, 58, 29, 44, 19, 32, 13]
const sample = '傍晚的风穿过街道，路灯一盏盏亮了起来。找个舒服的位置，听听这段文字在不同音色下的变化。'
const message = ref(sample)
const selected = ref(voices[0].id)
const savedVoices = ref([])
const selectedSavedVoice = computed(() => savedVoices.value.find(voice => `saved:${voice.id}` === selected.value))
const voicesStatus = ref('')
const removingVoice = ref(false)
const rate = ref(1)
const volume = ref(1)
const mode = ref('reading')
const cloneRate = ref(1)
const cloneVolume = ref(1)
const activeVolume = computed(() => mode.value === 'clone' ? cloneVolume.value : volume.value)
const state = ref('idle')
const status = ref('准备就绪')
const player = ref(null)
const audioUrl = ref('')
const referenceFile = ref(null)
const referenceError = ref('')
const referenceDragDepth = ref(0)
const cloneMessage = ref('')
const cloneAudio = ref(null)
const completedCloneReference = ref(null)
const voiceName = ref('')
const voiceSaveStatus = ref('')
const savingVoice = ref(false)
const postRate = ref(1)
const exporting = ref(false)
const exportStatus = ref('')
let request
let exportRequest

async function addCloneToReading() {
  const reference = completedCloneReference.value
  const name = voiceName.value.trim()
  if (!reference || !name || savingVoice.value) return
  savingVoice.value = true
  voiceSaveStatus.value = ''
  try {
    const saved = await saveVoice(name, reference)
    savedVoices.value.push(saved)
    if (completedCloneReference.value === reference) voiceSaveStatus.value = '已添加到朗读音色。'
  } catch (error) {
    if (completedCloneReference.value === reference) {
      voiceSaveStatus.value = error?.name === 'ConstraintError' ? '已有同名音色，请换个名字。' : '无法在此浏览器保存音色。'
    }
  } finally {
    savingVoice.value = false
  }
}

async function removeSelectedVoice() {
  const voice = selectedSavedVoice.value
  if (!voice || removingVoice.value) return
  removingVoice.value = true
  voicesStatus.value = ''
  try {
    await removeSavedVoice(voice.id)
    if (selectedSavedVoice.value?.id === voice.id) selected.value = voices[0].id
    savedVoices.value = savedVoices.value.filter(saved => saved.id !== voice.id)
    voicesStatus.value = '已移除此音色。'
  } catch {
    voicesStatus.value = '无法移除此音色，请重试。'
  } finally {
    removingVoice.value = false
  }
}

function setReference(files) {
  if (!files.length) return
  const file = files[0]
  referenceFile.value = null
  referenceError.value = ''
  if (files.length !== 1) {
    referenceError.value = '一次请选择一个参考录音文件。'
    return
  }
  if (!/\.(mp3|wav)$/i.test(file.name) || file.size > maxReferenceBytes) {
    referenceError.value = '请选择不超过 10 MiB 的 MP3 或 WAV 文件。'
    return
  }
  referenceFile.value = file
}

function chooseReference(event) {
  setReference(event.target.files)
  event.target.value = ''
}

function enterReference(event) {
  if (event.dataTransfer.types.includes('Files')) referenceDragDepth.value += 1
}

function leaveReference() {
  referenceDragDepth.value = Math.max(0, referenceDragDepth.value - 1)
}

function dropReference(event) {
  referenceDragDepth.value = 0
  setReference(event.dataTransfer.files)
}

function selectMode(nextMode) {
  if (mode.value === nextMode) return
  stop()
  mode.value = nextMode
  referenceDragDepth.value = 0
  status.value = '准备就绪'
}

function moveTab(event) {
  const otherMode = mode.value === 'reading' ? 'clone' : 'reading'
  const targets = { ArrowLeft: otherMode, ArrowRight: otherMode, Home: 'reading', End: 'clone' }
  const target = targets[event.key]
  if (!target) return
  event.preventDefault()
  selectMode(target)
  document.getElementById(target + '-tab').focus()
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
  completedCloneReference.value = null
  voiceSaveStatus.value = ''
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
  const source = cloning ? referenceFile.value : selectedSavedVoice.value?.reference
  if (state.value === 'starting' || !text || (cloning && !source)) return
  const voice = source ? undefined : selected.value
  const lengthScale = 1 / (cloning ? cloneRate.value : rate.value)
  stop()
  const controller = new AbortController()
  request = controller
  state.value = 'starting'
  status.value = source ? '正在处理参考录音…' : '服务器正在合成语音，首次使用音色需要加载模型…'
  const timeout = setTimeout(() => controller.abort(), source || hasPauseMarkup(text) ? 305_000 : 65_000)
  try {
    const reference = source ? await readReference(source) : undefined
    if (request !== controller) return
    if (source) status.value = '服务器正在用参考音色合成语音…'
    const response = await fetch(source ? '/api/clone' : '/api/synthesize', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text, voice, length_scale: lengthScale, reference }),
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
    if (cloning) {
      cloneAudio.value = blob
      completedCloneReference.value = source
      voiceName.value = source.name.replace(/\.[^.]+$/, '').slice(0, 32)
    }
    audioUrl.value = URL.createObjectURL(blob)
    const audio = player.value
    audio.src = audioUrl.value
    audio.muted = false
    audio.volume = activeVolume.value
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
watch(activeVolume, value => { player.value.volume = value })
watch(postRate, value => {
  player.value.preservesPitch = true
  player.value.playbackRate = value
})
onMounted(async () => {
  try {
    savedVoices.value = await loadSavedVoices()
  } catch {
    voicesStatus.value = '此浏览器无法读取已保存的音色。'
  }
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
      <nav class="workspace-tabs" aria-label="语音功能">
        <div role="tablist" aria-label="朗读模式" @keydown="moveTab">
          <button id="reading-tab" type="button" role="tab" aria-controls="reading-panel"
            :aria-selected="mode === 'reading'" :tabindex="mode === 'reading' ? 0 : -1"
            @click="selectMode('reading')">朗读文本</button>
          <button id="clone-tab" type="button" role="tab" aria-controls="clone-panel"
            :aria-selected="mode === 'clone'" :tabindex="mode === 'clone' ? 0 : -1"
            @click="selectMode('clone')">音色克隆</button>
        </div>
      </nav>
      <div v-show="mode === 'reading'" id="reading-panel" class="workspace" role="tabpanel" aria-labelledby="reading-tab">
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
            <optgroup v-if="savedVoices.length" label="本地音色库">
              <option v-for="voice in savedVoices" :key="voice.id" :value="`saved:${voice.id}`">{{ voice.name }}</option>
            </optgroup>
            <option v-for="voice in voices" :key="voice.id" :value="voice.id">
              {{ voice.name }}（普通话）
            </option>
            <optgroup v-for="group in voiceGroups" :key="group.name" :label="group.name">
              <option v-for="voice in group.voices" :key="voice.id" :value="voice.id">{{ voice.name }}</option>
            </optgroup>
          </select>
          <button v-if="selectedSavedVoice" type="button" class="remove-voice" :disabled="removingVoice" @click="removeSelectedVoice">移除已选音色</button>
          <p v-if="voicesStatus" class="hint" role="status">{{ voicesStatus }}</p>
          <p class="hint">由服务器离线合成普通话</p>
          <label class="control-range">语速 <output>{{ rate.toFixed(1) }}×</output>
            <input v-model.number="rate" type="range" min="0.5" max="2" step="0.1">
          </label>
          <label class="control-range">音量 <output>{{ Math.round(volume * 100) }}%</output>
            <input v-model.number="volume" type="range" min="0" max="1" step="0.05">
          </label>
          <button class="primary" @click="play(false)" :disabled="state === 'starting' || !message.trim()">播放语音</button>
        </section>
      </div>
      <div v-show="mode === 'clone'" id="clone-panel" class="workspace" role="tabpanel" aria-labelledby="clone-tab">
        <section class="editor">
          <label class="heading" for="clone-message">克隆朗读文本</label>
          <textarea id="clone-message" v-model="cloneMessage" :maxlength="maxMarkedSpeechLength" aria-describedby="clone-pronunciation-hint" placeholder="输入要用参考音色朗读的文字"></textarea>
          <p id="clone-pronunciation-hint" class="hint">【重:chong2】指定拼音和声调，1–4 表示一到四声，5 表示轻声。用「你【停顿:300ms】好」在两字间插入停顿。正文最多 200 字。</p>
        </section>
        <section class="controls">
          <label class="heading" for="reference-audio">参考录音</label>
          <label class="reference-drop" :class="{ dragging: referenceDragDepth > 0 }" for="reference-audio"
            @dragenter.prevent="enterReference" @dragover.prevent @dragleave="leaveReference" @drop.prevent="dropReference">
            <input id="reference-audio" type="file" accept=".mp3,.wav,audio/mpeg,audio/wav" aria-describedby="reference-hint" @change="chooseReference">
            <strong>{{ referenceFile ? '拖入或点击更换录音' : '拖入录音，或点击选择' }}</strong>
            <span v-if="referenceFile" class="reference-name" role="status">{{ referenceFile.name }}</span>
          </label>
          <p id="reference-hint" class="hint">选择本人或已获授权的 MP3 或 PCM WAV，最大 10 MiB，长录音取开头最多 30 秒。</p>
          <p v-if="referenceError" class="hint reference-error" role="alert">{{ referenceError }}</p>
          <label class="control-range">语速 <output>{{ cloneRate.toFixed(1) }}×</output>
            <input v-model.number="cloneRate" type="range" min="0.5" max="2" step="0.1">
          </label>
          <label class="control-range">音量 <output>{{ Math.round(cloneVolume * 100) }}%</output>
            <input v-model.number="cloneVolume" type="range" min="0" max="1" step="0.05">
          </label>
          <button class="primary" @click="play(true)" :disabled="state === 'starting' || !referenceFile || !cloneMessage.trim()">生成并试听</button>
        </section>
      </div>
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
          <form v-if="completedCloneReference" class="save-voice" @submit.prevent="addCloneToReading">
            <label for="voice-name">音色名称</label>
            <div class="save-voice-fields">
              <input id="voice-name" v-model="voiceName" type="text" maxlength="32" aria-describedby="save-voice-hint">
              <button type="submit" :disabled="savingVoice || !voiceName.trim()">添加到朗读音色</button>
            </div>
            <p id="save-voice-hint" class="hint">参考录音保存在当前浏览器的本地音色库，添加后可在「朗读文本」中使用。</p>
            <p v-if="voiceSaveStatus" class="hint" role="status">{{ voiceSaveStatus }}</p>
          </form>
        </div>
      </footer>
    </div>
  </main>
</template>
