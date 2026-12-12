export const voices = [
  { id: 'zh_CN-huayan-medium', name: '华燕' },
  { id: 'zh_CN-chaowen-medium', name: '朝文' },
  { id: 'moss', name: 'MOSS' },
]
export const voiceGroups = [
  ['Kokoro 女声', 'kokoro-multi-lang-v1_1', 3, 57],
  ['Kokoro 男声', 'kokoro-multi-lang-v1_1', 58, 102],
  ['VITS 中文 LL', 'sherpa-onnx-vits-zh-ll', 0, 4],
  ['AISHELL-3', 'vits-icefall-zh-aishell3', 0, 173],
].map(([name, model, first, last]) => ({
  name,
  voices: Array.from({ length: last - first + 1 }, (_, index) => ({
    id: model + ':' + (first + index),
    name: name + ' ' + (index + 1),
  })),
}))

export const voiceIds = new Set([...voices, ...voiceGroups.flatMap(group => group.voices)].map(voice => voice.id))
