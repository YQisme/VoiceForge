# 局域网语音试音室

一个面向局域网的普通话文字转语音工具。Vue 3 页面提交文字，服务器使用本地模型合成 WAV，Chrome 负责播放。备齐依赖和模型后，整条链路可在断网的局域网内运行，手机和电脑都无需安装语音包。

## 功能与特点

- **普通话试听**。输入最多 200 个字符，或用内置中文示例快速测试。支持按模型选择音色，Kokoro 按男女声分组。
- **播放控制**。可调节 0.5–2 倍语速和 0–100% 音量，支持暂停、继续、停止。生成后的音频可用浏览器播放器重播，也可下载 WAV。
- **模型复用**。Python 工作进程持续运行。同一模型的多个音色共享已加载的模型。MOSS 在服务启动时预加载，其余模型在首次使用时加载。
- **重复播报缓存**。相同文字、音色和语速会复用服务器内存中的 WAV。缓存上限为 16 MiB，服务重启后清空。新句耗时取决于模型、文字长度和服务器性能。
- **局域网访问**。使用 `yarn dev` 启动开发服务。合成和页面使用同一个地址，无需单独启动 Python HTTP 服务。

## 音色与模型

音色菜单共列出 282 个选项。使用某个音色前，服务器需要备齐对应模型及其配套文件。

| 模型 | 普通话音色 | 文件或目录（相对于 `models/`） |
| --- | ---: | --- |
| Piper 华燕 | 1 | `zh_CN-huayan-medium.onnx` 和对应的 `.onnx.json` |
| Piper 朝文 | 1 | `zh_CN-chaowen-medium.onnx` 和对应的 `.onnx.json`，另需 g2pW 和 BERT 分词器 |
| MOSS | 1 | `moss.onnx`、`moss.json` |
| Kokoro v1.1-zh | 55 个女声、45 个男声 | `kokoro-multi-lang-v1_1/` |
| VITS 中文 LL | 5 | `sherpa-onnx-vits-zh-ll/` |
| AISHELL-3 | 174 | `vits-icefall-zh-aishell3/` |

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

## 项目结构

| 路径 | 职责 |
| --- | --- |
| `src/App.vue` | 输入、音色选择、语速音量和播放控制 |
| `shared/voices.js` | 前后端共用的音色列表 |
| `server/speech-api.js` | 合成请求验证、工作进程管理和 WAV 内存缓存 |
| `server/speech_worker.py` | 调度 Piper、MOSS 和 Sherpa-ONNX 模型 |
| `vite.config.js` | Vue 插件、局域网监听和语音接口注册 |

## 常见问题

- **手机打不开网页**。确认手机和服务器在同一局域网，使用 `Network` 地址，并检查服务器防火墙和 Wi-Fi 是否隔离设备。
- **首次播报较慢**。模型需要先加载。可先用常用音色试播一句。对固定通知，重复提交相同文字、音色和语速可命中缓存。
- **提示服务器正在处理上一段**。当前服务同一时间只处理一个未缓存的合成请求。等上一段处理完成后再试。页面的「停止」会取消浏览器等待和播放，正在执行的合成仍可能继续到服务器返回。
- **某个音色合成失败**。确认对应模型文件齐全、Python 依赖安装在服务使用的环境中。朝文还需检查 g2pW 和分词器缓存。
- **有播放器进度但听不到声音**。检查标签页静音、设备媒体音量和蓝牙输出。可下载 WAV，用系统播放器对照试听。
