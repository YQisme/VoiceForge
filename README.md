# 局域网语音试音室

VoiceForge 是一款面向局域网部署的普通话文本转语音工具，支持使用内置音色朗读文本，也可通过 XTTS-v2 根据参考录音生成接近原说话人音色的语音。

用户通过 Vue 3 网页提交文本，服务器上的 Python 工作进程调用本地模型合成 WAV 音频，浏览器负责播放。服务器备齐运行依赖和所需模型文件后，合成与播放均可在没有互联网连接的局域网内完成。手机和电脑可直接通过浏览器访问，无需安装语音包。

## 功能与特点

- **两种朗读模式**。用页面顶部的「朗读文本」和「音色克隆」切换。两页分别保留输入、语速和音量，切换时会停止当前播放。
- **普通话试听**。输入最多 200 个字符，或用内置中文示例快速测试。支持按模型选择音色，Kokoro 按男女声分组。
- **播放控制**。可调节 0.5–2 倍语速和 0–100% 音量，支持暂停、继续、停止。生成后的音频可用浏览器播放器重播，也可下载 WAV。
- **参考音色克隆**。安装 XTTS-v2 后，可拖入或选择参考录音，用接近该说话人的音色朗读新的普通话文本，也可把音色添加到本地音色库。
- **模型复用**。Python 工作进程持续运行。同一模型的多个音色共享已加载的模型。MOSS 在服务启动时预加载，其余模型在首次使用时加载。
- **重复播报缓存**。使用内置音色时，相同文字、音色和语速会复用服务器内存中的 WAV。缓存上限为 16 MiB，服务重启后清空。新句耗时取决于模型、文字长度和服务器性能。
- **局域网访问**。使用 `yarn dev` 启动开发服务。合成和页面使用同一个地址，无需单独启动 Python HTTP 服务。

## 音色与模型

音色菜单列出 282 个内置音色，另可显示本地音色库中保存的克隆音色。使用某个音色前，服务器需要备齐对应模型及其配套文件。

| 模型 | 普通话音色 | 文件或目录（相对于 `models/`） | 发布及下载来源 |
| --- | --- | --- | --- |
| Piper 华燕 | 1 | `zh_CN-huayan-medium.onnx` 和对应的 `.onnx.json` | [Rhasspy Piper 华燕模型文件](https://huggingface.co/rhasspy/piper-voices/tree/main/zh/zh_CN/huayan/medium) |
| Piper 朝文 | 1 | `zh_CN-chaowen-medium.onnx` 和对应的 `.onnx.json`，另需 g2pW 和 BERT 分词器 | [Rhasspy Piper 朝文模型文件](https://huggingface.co/rhasspy/piper-voices/tree/main/zh/zh_CN/chaowen/medium) |
| MOSS | 1 | `moss.onnx`、`moss.json` | [OpenMOSS 的 VITS ONNX 模型](https://huggingface.co/OpenMOSS/moss-vits-onnx-model)，Windows 安装脚本使用修订 `715b76a` |
| Kokoro v1.1-zh | 55 个女声、45 个男声 | `kokoro-multi-lang-v1_1/` | [Hexgrad 的原始模型](https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh)及 [Sherpa-ONNX 转换版和下载说明](https://k2-fsa.github.io/sherpa/onnx/tts/all/Chinese-English/kokoro-multi-lang-v1_1.html) |
| VITS 中文 LL | 5 | `sherpa-onnx-vits-zh-ll/` | [csukuangfj 发布的 VITS 中文 LL 模型](https://huggingface.co/csukuangfj/sherpa-onnx-vits-zh-ll) |
| AISHELL-3 | 174 | `vits-icefall-zh-aishell3/` | [Sherpa-ONNX 的 AISHELL-3 模型说明和下载](https://k2-fsa.github.io/sherpa/onnx/tts/pretrained_models/vits.html#aishell3-chinese-multi-speaker-174-speakers)，使用 Icefall 在 AISHELL-3 数据集上训练 |
| XTTS-v2 | 根据参考录音克隆 | `xtts-v2/` 下的 `config.json`、`model.pth`、`vocab.json` | [Coqui XTTS-v2 模型页](https://huggingface.co/coqui/XTTS-v2)，Windows 安装脚本使用 `v2.0.2` |

Piper 朝文还需要用于多音字推断的 g2pW 和中文分词器。[Rhasspy 发布的 g2pW 文件](https://huggingface.co/datasets/rhasspy/piper-checkpoints/tree/main/zh/zh_CN/_resources)及 [bert-base-chinese 分词器](https://huggingface.co/google-bert/bert-base-chinese/tree/main)。

AISHELL-3 输出 8 kHz 音频，可用来比较短通知的音质和响应速度。MOSS 面向普通话文本，纯英文输入无法合成。MOSS 模型发行方限制商用。[OpenMOSS 模型说明](https://huggingface.co/OpenMOSS/moss-vits-onnx-model)

## Linux 安装和启动

### 1. 在联网环境备齐依赖和模型

准备支持项目所用 Vite 8 的 Node.js、Yarn Classic 1.22.22，以及能安装语音依赖的 Python 3。在与离线目标机系统、CPU 架构和 Python 版本匹配的环境执行以下命令。

~~~sh
yarn install --frozen-lockfile
python3 -m venv .venv
.venv/bin/python -m pip install 'piper-tts[zh]' pypinyin cn2an sherpa-onnx
mkdir -p models
.venv/bin/python -m piper_tts.download_voices --data-dir models zh_CN-huayan-medium zh_CN-chaowen-medium
~~~

从 [Sherpa-ONNX 模型发行页](https://github.com/k2-fsa/sherpa-onnx/releases/tag/tts-models) 下载 Kokoro、VITS 中文 LL 和 AISHELL-3 的完整压缩包，解压到 `models/` 并保留原目录名。将已有的 MOSS 模型文件放到表中的位置。

准备朝文的辅助模型时，先在联网环境运行以下命令，并在网页中试播朝文。这样可以把下载的分词器缓存放到项目的模型目录中。

~~~sh
HF_HUB_OFFLINE=0 HF_HOME="$PWD/models/hf-cache" yarn dev
~~~

### 2. 在离线服务器运行

迁移项目源码和完整的 `models/`，包括 g2pW 文件及 `models/hf-cache/`。同时备齐目标平台的 Yarn 依赖和 Python 安装包及其依赖，在离线服务器安装。项目的 Git 忽略规则会排除模型、虚拟环境和本地依赖，迁移时需单独准备这些文件。

~~~sh
HF_HOME="$PWD/models/hf-cache" yarn dev
~~~

服务默认监听 TCP 5173。用同一局域网内的 Chrome 打开 Vite 输出的 `Network` 地址，例如 `http://192.168.0.24:5173/`。服务器本机可访问 `http://localhost:5173/`。启动后先在断网条件下为所需模型各试播一段新文字。

项目优先使用根目录的 `.venv`。如果 Python 安装在其他位置，可用 `PIPER_PYTHON` 指定完整路径，例如 `PIPER_PYTHON=/opt/tts/bin/python`。

## 安装参考音色克隆模型

1. 在项目使用的 Python 环境安装与平台匹配的 PyTorch 和 Torchaudio，再安装 `coqui-tts[zh]==0.28.0`、`transformers==4.57.6` 和 `six`。不同 PyTorch 版本的音频解码依赖可能不同，按 coqui-tts 安装说明准备。[Coqui 安装文档](https://coqui-tts.readthedocs.io/en/latest/installation.html)
2. 查看模型许可。从模型发行页下载 `config.json`、`model.pth`、`vocab.json` 到 `models/xtts-v2/`。将模型和 Python 依赖一起准备到离线机。[XTTS-v2 模型发行页](https://huggingface.co/coqui/XTTS-v2)
3. 运行 `yarn dev`，从顶部导航切到「音色克隆」。将本人或已获授权的录音拖到「参考录音」框，也可以点击该框选择文件。输入克隆朗读文本，设置语速和音量，再点击「生成并试听」。

### 保存到本地音色库

克隆成功后，为该参考音色命名并点击「添加到朗读音色」。切到「朗读文本」，在音色下拉框的「本地音色库」分组选择已保存的音色，即可通过 XTTS-v2 朗读新文本。选中该音色后，可点击「移除已选音色」。

本地音色库使用浏览器的 IndexedDB 保存参考录音，重开浏览器后仍可使用。每个浏览器和访问地址各有自己的库，例如 `localhost` 和服务器的局域网 IP 分别保存。清除该站点的浏览器数据会清空对应的库。

### 指定发音和停顿

在克隆朗读文本中，用 `【字:带调拼音】` 为某一次出现的汉字指定读音。例如 `【重:chong2】庆和【重:zhong4】点`。拼音末尾用 1–4 标声调，5 表示轻声，`ü` 也可以写成 `v`。正文仍限 200 字，拼音标注本身不计入字数。整句的重音、节奏和语气由 XTTS 生成。

「朗读文本」也支持相同的拼音标注。使用内置音色时，系统会把标记的字替换为相应声调的同音字交给所选模型，实际发音会受该模型的词典和变调影响。使用本地音色库中的克隆音色时，标注由 XTTS-v2 处理。

两种朗读都可以用 `【停顿:300ms】` 在指定位置额外插入 300 毫秒的静音。例如 `你【停顿:300ms】好`。单个标注支持 1–5000 毫秒，每次合成最多额外插入 30 秒，标注不计入正文字数。试听和下载会保留停顿，调整克隆音频的后期语速时停顿也会随之缩放。

### 试听与导出

「生成并试听」上方的语速用于合成，音量用于播放器。克隆完成后，可用播放器下方的「后期语速」滑块按 0.5–2 倍试听已有音频。点击「下载 WAV」或「下载 MP3」可导出当前后期语速的文件。导出需要服务器安装带 `libmp3lame` 的 FFmpeg，并将其加入 PATH，或通过 `FFMPEG_PATH` 指定可执行文件。

支持最大 10 MiB 的 MP3 或 PCM WAV。长录音可以直接上传，XTTS 仅使用开头最多 30 秒。浏览器会先把 MP3 转为单声道 PCM WAV，再交给服务器。清晰的单人录音更适合作为参考。克隆结果与参考音色的相似度因录音和模型而异，首次加载和 CPU 合成可能较慢。录音在服务端临时使用，正常处理结束后删除临时文件。参考录音和克隆结果均不进入服务器内存缓存。

克隆长文本时，系统优先在中文标点处分段合成，并在拼接处做短淡入淡出，减少接缝突变。浏览器收到完整音频后开始播放。

## Windows 一键安装、启动与关闭

先安装支持 Vite 8 的 Node.js 和 Python 3.12 x64。联网双击 `install.bat`，在窗口中选择安装内容。

- **1 仅文本朗读**。安装项目依赖和现有朗读模型。
- **2 文本朗读＋音色克隆**。额外安装 PyTorch、XTTS-v2 和 WAV/MP3 导出所需的 FFmpeg。已有支持 MP3 编码的 FFmpeg 会直接复用。

完整版会检测 NVIDIA GPU 和驱动。符合 CUDA 12.8 要求时，安装 CUDA 版 PyTorch 和 Torchaudio，并运行 CUDA 运算验证。检测不到兼容的 NVIDIA GPU，或 CUDA 安装、验证失败时，使用 CPU 版。CUDA 版自带推理所需的运行时，无需另外安装 CUDA Toolkit。完成一次音色克隆后，可以在 `.run/vite-error.log` 中查看 `XTTS-v2 inference device` 记录的实际推理设备。

也可在命令行执行 `install.bat tts` 或 `install.bat full`。安装时会停止由启动脚本开启的服务，并复用已安装的依赖和模型。以后需要音色克隆时，重新运行并选择完整版即可。

安装 Node.js 和项目依赖后，双击 `start.bat` 启动。窗口会显示启动结果，按任意键关闭窗口后，服务仍在后台运行。本机可打开 `http://localhost:5173/`，其他设备使用服务器的局域网 IP 和 5173 端口。双击 `stop.bat` 关闭由启动脚本创建的服务及其语音进程。运行日志位于 `.run/vite.log` 和 `.run/vite-error.log`。

## 项目结构

| 路径 | 职责 |
| --- | --- |
| `src/App.vue` | 模式切换、参考录音拖放、音色选择和播放控制 |
| `src/saved-voices.js` | 使用 IndexedDB 保存、读取和移除本地音色 |
| `shared/voices.js` | 前后端共用的音色列表 |
| `server/speech-api.js` | 合成请求验证、工作进程管理和 WAV 内存缓存 |
| `server/speech_worker.py` | 调度 Piper、MOSS、Sherpa-ONNX 和 XTTS-v2 模型 |
| `server/speech_markup.py` | 解析拼音与停顿标注 |
| `server/clone_voice.py` | XTTS-v2 推理、长文本分段与音频拼接 |
| `vite.config.js` | Vue 插件、局域网监听和语音接口注册 |

## 常见问题

- **手机打不开网页**。确认手机和服务器在同一局域网，使用 `Network` 地址，并检查服务器防火墙和 Wi-Fi 是否隔离设备。
- **首次播报较慢**。模型需要先加载。可先用常用音色试播一句。使用内置音色播报固定通知时，重复提交相同文字、音色和语速可命中缓存。
- **提示服务器正在处理上一段**。当前服务同一时间只处理一个未缓存的合成请求。等上一段处理完成后再试。页面的「停止」会取消浏览器等待和播放，正在执行的合成仍可能继续到服务器返回。
- **某个音色合成失败**。确认对应模型文件齐全、Python 依赖安装在服务使用的环境中。朝文还需检查 g2pW 和分词器缓存。
- **有播放器进度但听不到声音**。检查标签页静音、设备媒体音量和蓝牙输出。可下载 WAV，用系统播放器对照试听。
