# 音乐转 MIDI 转换器 (AI Audio to MIDI)

[更新说明](CHANGELOG.md)

**Linux v1.12.0 试听修复**　如果能转写但无法试听，请退出程序，按[修复步骤](docs/portable-build.md#linux-v1120-试听修复)运行一次脚本。完整包和增量升级后的安装都适用。

**[v1.12.0 升级说明](docs/releases/v1.12.0.md)** · [项目备份与恢复](docs/projects.md) · [Docker 部署](docs/docker-deployment.md) · [便携包](docs/portable-build.md)

**已装 v1.11.0 GPU 便携版？** 到 [v1.12.0 下载页](https://github.com/mason369/music-to-midi/releases/tag/v1.12.0) 选对应系统的 `GPU-Update-v1.11.0-to-v1.12.0` 包。备份项目、关闭程序，把升级文件夹解压到原 App 目录旁。Windows 双击 `Update.cmd`，Linux 在升级文件夹里运行 `bash Update.sh`。[查看目录示例和故障处理](docs/portable-build.md#离线增量升级)。

首次安装、旧版本不匹配或需要重装时，请下载对应平台的全部完整包分卷。

| 要处理的录音 | 建议入口 |
|---|---|
| 不确定乐器编制的完整混音 | 默认 MuScriptor Large，乐器留空即可自动识别。Medium 和 Small 使用更小的权重。 |
| 希望自动归类乐器，或使用默认 Docker 配置 | 选择 Dettato。原始采样率低于 40 kHz 时跳过鼓点，保留有音高的乐器。 |
| 钢琴独奏 | 可选 TransKun、TransKun V2 Aug、Aria-AMT。需要延音踏板事件时选 ByteDance Pedal。 |
| 原音和弦 | 在桌面版识别、试听和弦，也可单独导出和弦 MIDI。 |

六种模式共八条转写路线。升级前请保留旧程序、原始录音和项目包。使用已停用模式的项目请用原音重建。已有的独立录音可用 `track-to-midi` 转写，MIDI 仍能按乐器分别导出。

发布工具修复后可[继续公开原批已验收产物](docs/portable-build.md#发布目录)：核对全部验收结果、原标签提交和不可变产物身份，不移动标签或混入重新构建的附件。包内依赖与许可记录保留。

<p align="center">
  中文 | <a href="./docs/README.md">English</a>
</p>

一个本地优先的 AI 音频转 MIDI / Audio to MIDI 转换器，面向编曲、扒谱、采样拆解、钢琴练习和自动音乐转写 (AMT) 实验。你可以把 `MP3`、`WAV`、`FLAC`、`OGG` 或 `M4A` 音频丢进来，在 PyQt6 桌面版、Gradio Web 版或 Google Colab 中生成可编辑的 MIDI 文件。

支持 MuScriptor、Dettato 多乐器转写和四种钢琴专用转写，提供节拍分析、和弦识别、MIDI 编辑、试听和乐谱导出。

钢琴高低声部清晰分开时，乐谱会用双谱表显示。想让谱面更简洁，可先试 `1/16` 网格和 100% 量化强度。降低强度会保留更多演奏细节，谱面也可能出现更短的休止符和更多延音线。详见[乐谱导出](docs/soundfont-and-sheet-music.md)。

桌面下载 MIDI 或立体声 WAV 失败时会显示原因并记录完整错误，当前转换结果仍可继续使用；修正路径、文件占用或权限问题后可以重试。日志位于 `~/.music-to-midi/logs/`；便携版优先使用程序旁的 `runtime/logs/`。

## 在线工具与操作指南

如果想先试听模型效果或直接在浏览器处理文件，可以使用同一作者维护的 [TelkNet](https://telknet.cc/tools)。工具介绍、指南和演示可直接浏览；提交网站的服务器处理任务需要登录。

- [音频转 MIDI 指南](https://telknet.cc/solutions/audio-to-midi)：按完整混音、钢琴或人声选择路线，并检查转写后的音符。
- [MIDI 文字乱码修复](https://telknet.cc/solutions/midi-encoding-converter)：在浏览器内修复歌词和轨道名称的编码，保留音符与节奏数据。

网站提供的模型和参数以对应工具页为准；本仓库的安装、桌面功能与本地模型配置仍按下文说明使用。

## 命令行与批处理

CLI 与独立 Web API 共用同一个 `InferenceEngine` 和核心流水线。最简单的调用只需要输入文件；输出默认放在项目或便携包旁的 `MidiOutput/CLI`：

```powershell
# Windows 源码版；先运行一次 install.ps1，转换时检查所选路线的 GPU 与模型
.\cli.ps1 D:\Audio\song.wav

# Windows 便携包
.\MusicToMidiCLI.exe D:\Audio\song.wav

# 多文件或目录批处理（逐个转换）
.\MusicToMidiCLI.exe batch D:\Audio --recursive -o D:\MidiOutput
```

```bash
# Linux / WSL2 源码版
bash cli.sh /data/audio/song.wav

# Linux 便携包
./MusicToMidiCLI batch /data/audio --recursive -o /data/midi
```

常用示例：

```text
# 自动识别乐器和鼓点
MusicToMidiCLI song.wav --mode dettato

# 指定钢琴模型
MusicToMidiCLI song.wav --mode piano-transkun-v2-aug

# SMART 改用 MuScriptor Medium，并指定输出乐器
MusicToMidiCLI song.wav --backend muscriptor --muscriptor-model medium --instrument acoustic_piano,voice

# 启用量化；省略 --quantize 时保持音符原始时间
MusicToMidiCLI song.wav --quantize 1/32

# 单独转写一个录音文件，可用 --tempo-source 指定节拍参考音频
MusicToMidiCLI routes
MusicToMidiCLI track-to-midi piano.wav --route piano_transkun --tempo-source song.wav

# 供脚本读取的 JSON Lines 事件流
MusicToMidiCLI batch /data/audio --recursive --json
```

每个输入使用独立且不覆盖的输出目录，并写入 `music-to-midi-job.json`；每次批处理另写 `batch-run-*.json`。默认会用源文件 SHA-256、完整参数和产物 SHA-256 校验已有成功项，全部吻合才跳过；`--rerun` 强制新建编号目录。出现失败时，默认继续处理其余独立文件但最终返回退出码 `1`，`--fail-fast` 可在首个失败后停止，`Ctrl+C` 返回 `130`，参数/输入错误返回 `2`。`--dry-run` 只列计划，不加载模型也不创建输出。

源码 CLI 启动器直接使用项目隔离环境（Windows NVIDIA 为 `venv`、Windows Intel 为 `venv-xpu`、Linux/WSL2 NVIDIA 为 `venv`），不会复用桌面 GUI 的全模型启动检查。因此 `--help`、`--version`、`routes` 和 `--dry-run` 可立即执行；转换时会检查所选路线的加速器、模型和产物。缺少隔离环境时会显示安装命令并退出。`--json` 模式的 stdout 只包含 JSON Lines，诊断与第三方日志写入 stderr。

`track-to-midi` 支持八条转写路线（三种 MuScriptor、Dettato 和四种钢琴模型）。默认根据输入文件检测节拍。

递归扫描遇到不可读目录会直接报错。损坏的断点清单会报告并保留，只有通过校验的清单才能跳过转换；汇总文件写入失败会停止运行，并保留已提交的逐项结果。JSON 输出管道被接收端关闭时退出 `1`，错误写入 stderr。

## 独立 Web API 与浏览器前端

独立 Web API 与浏览器前端调用同一个 `MusicToMidiPipeline`，提供与桌面版一致的六种模式。Windows 发布版按用途提供三个目录：

| 包 | 启动文件 | 用途 |
|----|----------|------|
| `MusicToMidi-App` | `MusicToMidi.exe` | 本机桌面 App，不负责提供 Web 服务 |
| `MusicToMidi-WebBackend` | `MusicToMidiBackend.exe` | GPU 推理、任务队列、结果文件与 API |
| `MusicToMidi-WebFrontend` | `MusicToMidiFrontend.exe` | 浏览器界面和静态资源，不包含推理模型 |

源码环境只需在仓库根目录运行一条命令：

```powershell
.\venv\Scripts\python.exe -m src.web
```

这个入口会自动识别服务电脑的主要局域网 IPv4，依次启动 WebBackend 和 WebFrontend，确认两端就绪后自动打开 Edge 应用窗口。终端会显示其他同一局域网电脑可访问的前端地址；按 `Ctrl+C` 或关闭 Edge 应用窗口会一并停止前后端。多网卡或 VPN 环境可用 `--host 192.168.1.50` 明确指定服务电脑的实际局域网 IPv4，完整用法见 [web/README.md](web/README.md)。

打包版的启动顺序如下：

1. WebBackend 包中的 `MusicToMidiBackend.exe`。
2. WebFrontend 包中的 `MusicToMidiFrontend.exe`。
3. 同机使用默认配置即可；局域网使用时，分别修改两个 EXE 旁边首次运行生成的 `MusicToMidiBackend.json` 与 `MusicToMidiFrontend.json`，再重启两个程序。
4. 在浏览器打开前端地址；后端健康检查为 `http://<后端地址>:8765/api/v1/health`，API 文档为 `http://<后端地址>:8765/docs`。

其他电脑只需要浏览器，不需要复制桌面 App 或 WebFrontend 包。完整的配置 JSON、防火墙命令、验证方法、停止方式以及前后端分机部署说明见 [web/README.md](web/README.md)。

独立 Web 通过 multipart 上传音频，支持查看进度、取消、重试、下载 MIDI 和生成乐谱。

Docker 自托管默认入口是 `http://127.0.0.1:7860`。当前源码的自托管和生产环境模板都使用 `MUSIC_TO_MIDI_ENABLED_PROFILES=dettato,piano_transkun`，默认启用 Dettato 和 TransKun。已有部署继续使用自己的 `.env`。启用 Dettato 前请确认后端镜像已包含该模型的运行代码。模型按所选配置下载到持久卷，常驻推理容器离线运行。完整的八种模型配置、安装、升级和故障排查见 [Docker 自托管指南](docs/docker-deployment.md)。

上面的源码/EXE 双端口方案面向受信任局域网，本身不内置认证、授权或 TLS；将 `5173` 或 `8765` 映射到互联网会形成无认证服务。公网单一所有者场景可以使用带自动 HTTPS 和 Argon2id Basic Auth 的高级 Compose；该方案不包含多租户、账号系统或逐任务授权。

## 界面演示

以下展示音频导入、Dettato 乐器识别、MuScriptor 实时预览和 MIDI 编辑。

MuScriptor 转写期间，钢琴卷帘会显示已识别的音符。桌面版在音频渲染后开放试听，网页进度面板显示最近 16 秒的音符和累计数量。

### 1. 主界面与完整混音转写

![主界面与完整混音转写](resources/screenshots/01-main-interface.png)

### 2. 用 Dettato 自动识别乐器

在“处理模式”中选择“多乐器转写 (Dettato)”，无需手动指定乐器。需要鼓点时请使用原始采样率达到 40 kHz 的录音。

![Dettato 处理设置](resources/screenshots/02-dettato.png)

### 3. MuScriptor 边转写边预览 MIDI

![MuScriptor 分片转写、可播放进度与钢琴卷帘预览](resources/screenshots/04-muscriptor-progressive-midi-preview.png)

### 4. MIDI 结果编辑器

![MIDI 结果编辑器](resources/screenshots/05-midi-editor.png)

## 当前能力

完整混音默认使用 MuScriptor Large，可选 Medium 或 Small。乐器列表留空时自动识别，手动选择会限制输出乐器。钢琴独奏可以直接选择下表中的四款专用模型。

[Dettato 2.0.1](https://github.com/kobimusic/dettato) 自动识别音符、校正起止时间、按乐器归类并检测鼓点。原始采样率低于 40 kHz 时会提示跳过鼓点识别，仍输出有音高的乐器。选择 Dettato 后无需指定乐器。可在现有环境中运行 `python download_dettato_model.py` 单独准备四组权重和配置，默认目录为 `~/.music-to-midi/models/dettato`。也可通过 `DETTATO_WEIGHTS` 指向包含四个模型子目录的本地目录。推理前会对八个文件逐一校验大小和 SHA-256。

如果 Dettato 报告文件缺失或校验失败，重新运行 `python download_dettato_model.py` 即可。它只下载缺失或损坏的文件，下载并校验成功后才替换旧文件。转写过程不会联网修复模型。

转写音频和节拍参考即使同名也会分别解码。输出目录中已有同名 WAV 时，程序将新解码的录音放入独立的 `decoded-` 子目录，保留原文件。节拍参考的临时副本在任务结束或取消后清理。

桌面、独立 Web、Space 和 Colab 共用六种模式。独立 Web 的 `POST /api/v1/jobs` 接收音频。CLI 和 `POST /api/v1/manual-jobs` 也可以直接转写独立录音。

```mermaid
flowchart LR
    A[原始音频] --> B[Beat This final0 节拍分析]
    B --> C{处理模式}
    C -->|多乐器| D[MuScriptor]
    C -->|钢琴| E[TransKun / V2 Aug / Aria-AMT / ByteDance Pedal]
    C -->|DETTATO| J[Dettato]
    D --> F[MIDI]
    J --> F
    E --> F
    F --> G[编辑与试听]
    F --> H[MIDI / WAV / 乐谱]
    A --> I[Tsumugi-Chords 和弦识别]
    I --> G
```

项目按音频内容区分同名录音，重复添加同一份音频会复用已校验的项目记录。独立 Web 按歌曲恢复量化强度、三连音、自动网格和导出设置，切歌前请先点击“应用当前设置”。

## 处理模式

| 模式 | 处理流程 | 主要输出 | 说明 |
|------|----------|----------|------|
| `SMART` | 完整混音 → MuScriptor | `song.mid` | 默认 Large，可选 Medium、Small |
| `DETTATO` | 完整混音 → Dettato | `song_dettato.mid` | 自动识别乐器，原始采样率 ≥ 40 kHz 时识别鼓点 |
| `PIANO_TRANSKUN` | 音频 -> TransKun 默认 V2 模型 -> MIDI | `<歌曲名>_piano_transkun.mid` | 适合纯钢琴音频；使用 PyPI 包随附 checkpoint。 |
| `PIANO_TRANSKUN_V2_AUG` | 音频 -> 官方 TransKun V2 Aug checkpoint -> MIDI | `<歌曲名>_piano_transkun_v2_aug.mid` | 独立模式，使用单独下载并校验的 V2 Aug 资源。 |
| `PIANO_ARIA_AMT` | 音频 -> Aria-AMT 钢琴模型 -> MIDI | `<歌曲名>_piano_aria.mid` | 适合纯钢琴音频；需要 Aria-AMT checkpoint 已随包或在模型目录可用。 |
| `PIANO_BYTEDANCE_PEDAL` | 音频 -> ByteDance 带踏板钢琴模型 -> MIDI | `<歌曲名>_piano_bytedance_pedal.mid` | 适合纯钢琴音频；会保留延音踏板 CC64；需要 ByteDance Piano checkpoint 已随包或在模型目录可用。 |

## 输出文件

桌面版默认输出到：

```text
MidiOutput/<音频文件名>/
```

如果同名目录已存在，会自动使用 `<音频文件名>_2`、`<音频文件名>_3` 等后缀。

常见输出：

```text
song.mid
song_dettato.mid
song_piano_transkun.mid
song_piano_transkun_v2_aug.mid
song_piano_aria.mid
song_piano_bytedance_pedal.mid
```

## 后端说明

### MuScriptor Large / Medium / Small

速度图贯通试听、编辑与导出，新增不变速节拍纠错、量化强度、三连音、自动网格和显式导出整理；所有交付面与 API/CLI 参数见[时间轴与导出说明](docs/midi-timing-export.md)。推理包直接接入固定官方 0.4.0，Dettato 使用独立的 2.0.1 版本。

0.4.0 融合已补齐多轨共有原音起点，并修复 Windows 项目清单句柄冲突、项目语言切换及 Web 音色脚本跨端口加载。功能与下载方式见 [v1.10.0 发布说明](docs/releases/v1.10.0.md)；发布流程统一核对源码提交、两平台完整包和容器包，全部成功后公开下载。

运行日志现记录官方 MIDI writer 实际采用的 onset 校正、小节偏移及两者合成的净时间偏移；写出前保持“待计算”，不再误报为禁用校正或零偏移。此修复不改变 MIDI 字节，不增加模型推理或音符分析次数。后台实测与发布前检查见[时间轴核验](docs/muscriptor-model.md#2026-10-12-时间轴日志修正与发布前核验)。

项目严格固定上游官方 `v0.4.0` 提交 `8a1ef88672cc23c26619adaff37ec48d82c0b906`，
并对七个运行时源码文件执行 SHA-256 身份校验，不叠加未合并分支。全项目唯一的
Beat This `final0` 分析会把完整拍点、BPM、可靠拍号和首个强拍直接传给 v0.4.0 BeatGrid：官方 onset
相位估计在满足样本数与集中度阈值时校正系统性起音偏移，不满足阈值时明确记录 0 校正；项目不再启动第二套节拍检测，也不接受占位
120 BPM。写出的 MIDI 包含真实 tempo、拍号、小节相位和可验证的前置偏移标记；tempo 归一化后还会严格复制到每个含音符轨，
兼容 MuseScore 的 conductor-track 行为。桌面、Space 和 Colab 的 MuScriptor 钢琴卷帘使用同一 Beat This 网格显示拍线、强拍线和交替小节底色。
该偏移标记在手动 BPM 变速时按相同比例变化，最终试听的原音也补入同等静音，因此 MIDI、钢琴卷帘、原音和下载文件使用同一时间轴，
不量化、不过滤、不重跑模型。三档 gated 权重分别固定为
[`MuScriptor/muscriptor-large`](https://huggingface.co/MuScriptor/muscriptor-large) revision `8809fdfbed2affa7ade94a7059e746e3880720e7`、
[`MuScriptor/muscriptor-medium`](https://huggingface.co/MuScriptor/muscriptor-medium) revision `f32236969308476e01fd3aae67357de5feb05a2d` 和
[`MuScriptor/muscriptor-small`](https://huggingface.co/MuScriptor/muscriptor-small) revision `8c127f603b807520fa465c838e9bfee8a91ada4e`。三者均为 CC BY-NC 4.0，并附额外合法使用条件。

三个仓库的有效授权条件是：同一个 Hugging Face 账户已在浏览器中**逐项接受条款**，随后由该账户登录 CLI。`hf auth login` 本身不能替用户接受网页条款，源码安装、Colab 和自行部署 Space 也不能匿名全自动下载这些权重：

```bash
hf auth login
python download_muscriptor_model.py --size all
```

三档由用户选择；所选模型无法运行时，任务会显示错误。Large 质量优先，Medium 是速度/质量折中，Small 参数量最少；三档均严格使用官方 5 秒窗口、prelude forcing 和单次生成路径，所选模型不变。桌面端的运行条件包含所选 checkpoint；Space 与 Colab 会按当前选择准备对应固定 revision。

Windows 结果工作台还需要固定 FluidSynth 2.5.6；安装脚本会准备，也可单独运行：

```bash
python download_fluidsynth_runtime.py
python download_musescore_runtime.py
```

界面和官方公开演示保持同一功能语义：可搜索的标签多选与清除、空选自动检测、
实时转写进度/音符、以 MIDI 为主时钟的可拖动播放进度条、钢琴卷帘、默认全部轨道的量化范围与五档显式量化网格、播放/暂停、跟随播放头、原音↔MIDI 混合、Stereo、
逐乐器静音/多选独奏，以及 MIDI、乐谱 ZIP、合成 WAV、原音左声道/MIDI 右声道立体声下载。
新结果默认全部声部可见、可听；独奏可同时选中多个声部，取消独奏后保留各声部原来的静音设置。
MIDI 下载提供全部声部合并、当前可听声部合并、全部声部分别打包 ZIP 三个选项，均使用当前编辑结果和工程 BPM；ZIP 不受静音/独奏影响。
在编辑器内按空格播放/暂停，Shift+空格或“停止并回到开头”重置播放位置；输入文字或数值时不拦截空格。
桌面钢琴卷帘使用 Tsumugi-Chords，结合 SheetSage2-Refined 的节拍和调性识别原音和弦，保留 62 种和弦性质、扩展音和转位低音。和弦与小节网格共用时间轴，支持点击单独试听，播放跟随、缩放和滚动均随卷帘逐帧同步，并同步 MuScriptor 的开头小节偏移。更改工程 BPM 后仍与音符、小节对齐；编辑 MIDI 不改写原音和弦。首次运行前执行 `python download_tsumugi_model.py`（完整准备命令也包含它），便携包内置固定源码和权重。两套模型权重均采用 CC BY-NC 4.0，仅供非商业使用。

在「结果工作台」的钢琴卷帘上方，用「音符显示」切换原 MIDI、叠加和弦、高亮和弦或仅看和弦。高亮时原轨变暗，仅看时隐藏原轨。切回「原 MIDI」会在当前播放位置恢复原音符。向下拖动卷帘底部的「拖动调整卷帘高度」可显示更多音高，右侧整页滚动条会随内容增长。逐拍刻度固定在音符区上方。左侧琴键固定，播放中的原 MIDI 音符点亮蓝色琴键，和弦叠加层点亮金色琴键；暂停或停止后松键。「和弦随曲播放」单独控制声音。若只需要和弦文件，在「转换设置」选择音频后点「单独转换和弦 MIDI…」，保存后可在独立标签页试听。
和弦按根音配色，当前片段随播放头高亮；短片段使用完整标签和引线，密集标签自动错行，保留真实起止时间。桌面、Space 和 Colab 的 MIDI 音符也支持当前位置高亮及悬停反馈，可查看音高、声部、力度和起止时间；静音声部不显示播放高亮，编辑选区保持独立。
和弦识别对已声明帧数的原生 FLAC 使用无损 PCM32 解码，核对完整帧数及文件内提供的样本 MD5，兼容音频完整但附带尾部标签的文件；真正损坏、截断或校验不符会明确报错，不跳过坏帧或补静音。其他格式及未声明长度的 FLAC 继续使用严格 FFmpeg 解码。
桌面版按显卡容量调整和弦识别的显存上限。若显存仍不足，已转写的 MIDI 会保留。将鼠标移到和弦栏查看原因，关闭其他占用显存的程序后，点击和弦栏即可重试。
重新打开结果时，若和弦缓存损坏，程序会从原音重新识别。单独转换和弦 MIDI 时，文件写入和试听加载分别报告结果，试听失败不会撤销已完成的导出。
桌面和弦栏旁提供“和弦随曲播放”和独立的 0～200% 音量。首次使用默认关闭随播、音量 100%；关闭随播仍可点击和弦单独试听，0% 则使两种试听都静音。开关与音量会记住上次设置。和弦与歌曲共用音频时钟，支持暂停、跳转、工程 BPM 和倍速；按识别的原始区间发声，不因小节分块重复敲响，N/X 区间保持静音。音量经过响度校准、平滑调节和峰值保护，仅用于试听，不写入 MIDI 或音频导出。便携 App 和可执行 App 共用此实现；Space/Colab 与独立 Web/API、Docker、便携 Web 目前不提供和弦栏。
独立 Web/API、Docker 和便携 Web 的 MIDI 结果提供逐声部 MIDI ZIP 下载。详细交互、导出保留项与交付面范围见[结果编辑器说明](docs/soundfont-and-sheet-music.md)。
试听音频的来源：逐乐器播放来自最终 MIDI 经官方 MuseScore General
SoundFont 与 FluidSynth 合成，不是无效按钮或 UI 模拟。

#### 模型身份、公开分数与评价

MuScriptor 是 Kyutai、Mirelo AI 与 IRCAM 研究人员在 2026 年 7 月公开的完整混音多乐器 AMT 模型。Large 使用 decoder-only Transformer（48 层、隐藏维度 1536；官方模型卡写约 1.3B 参数，代码 README 四舍五入为 1.4B），以 5 秒、16 kHz 单声道音频分片生成 MT3 风格音符事件。训练链路包含约 145 万 MIDI 的合成预训练、17 万首/约 11,000 小时真实音乐微调和 300 首高质量转写的强化学习后训练。

官方模型卡在作者保留的 372 首真实多乐器 `D_Test` 上报告如下结果（完整训练链路，CFG=2）：

| 模型 | Onset F1 | Frame F1 | Offset F1 | Drums F1 | Multi F1 |
|---|---:|---:|---:|---:|---:|
| MuScriptor Large | **60.4** | **72.4** | **48.6** | **49.6** | **47.8** |

这些分数来自作者的留出评测集，其他类型的音乐可能有不同表现。MuScriptor 不输出 velocity，权重限非商用。

发布时间也应分开理解：[Hugging Face API](https://huggingface.co/api/models/MuScriptor/muscriptor-large) 记录模型仓库创建于 2026-06-30；[论文](https://arxiv.org/abs/2607.08168)与 [Mirelo 官方文章](https://mirelo.ai/blog/turning-audio-to-midi)发表于 2026-07-09；当前公开权重 revision 更新于 2026-07-10，而本项目固定的官方 MuScriptor `v0.4.0` 源码发布于 2026-10-20。仓库与源码发布日期不等于权重被重新训练；三个公开模型 revision 仍按各自 SHA 精确固定。

完整训练消融、8 个公共数据集逐项分数、模型规模对比、乐器条件收益、Mirelo Studio 私有增强版边界与后续模型观察清单见 [MuScriptor 模型研究、分数与项目定位](docs/muscriptor-model.md)。

### TransKun 默认 V2

TransKun 默认路线是钢琴专用转写后端，适合纯钢琴或以钢琴为主的音频。项目通过 `src/core/transkun_transcriber.py` 调用 `transkun` PyPI 包随附的 V2 预训练资源：

```bash
python -m pip install "transkun==2.0.1"
```

可用性检查会确认 `transkun.transcribe`、`pretrained/2.0.pt` 和 `pretrained/2.0.conf` 是否存在。资源缺失对应的修复命令如下：

```bash
python -m pip install --force-reinstall --no-deps "transkun==2.0.1"
python -m pip check
```

### TransKun V2 Aug

钢琴演奏中有长停顿、渐快或渐慢时，可以选择“跟随原曲速度变化”。程序会检查连续拍点的局部节奏，按通过校验的拍点生成速度图。停顿期间推算的拍点不计入检测证据。

`PIANO_TRANSKUN_V2_AUG` 是与默认路线并列的独立模式，使用上游官方 `checkpointTransformerAug.zip` 中的 `checkpointMSimplerAug/checkpoint.pt` 与 `model.conf`。`Aug` 表示训练时使用数据增强；它不会在默认 TransKun 失败时自动接管，反之亦然。

下载与校验命令：

```bash
python download_transkun_v2_aug_model.py
```

默认搜索模型位置包括：

```text
~/.cache/music_ai_models/transkun_v2_aug/checkpointMSimplerAug
models/transkun_v2_aug/checkpointMSimplerAug     # 打包资源
```

### Aria-AMT

Aria 音频预处理遵循官方长短音频分支：短音频先合并声道再用 torchaudio 重采样；长音频使用已有 FFmpeg 按原声道重采样为 float32，再合并声道。跨窗口拼接沿用官方恢复流程：非法序列由下一个既有重叠窗口重新生成；连续失败或结尾失败留下未恢复区间时停止输出，并报告具体秒数。模型、权重、精度、解码及 MIDI writer 保持官方实现，不修改 token，也不增加推理重试。MIDI 依赖固定为官方 `ariautils` 提交 `7c815755c6889a784b6a1b3343e9e8daa3e7d128`，包含上游同起点与零时值音符修正，运行时同时校验安装来源。稀疏钢琴 BPM 估计汇总短乐句的真实拍间隔，长空白不计入证据。复现对照、性能测量及跨平台验收边界见[钢琴转写故障分析](docs/piano-transcription.md)。

Aria-AMT 是另一条钢琴专用后端。项目通过 `src/core/aria_amt_transcriber.py` 统一调用官方单文件推理和 MIDI writer；Linux 源码版由 `src.core.aria_amt_worker` 独立进程执行，模型错误会直接返回项目队列，不再嵌套上游批处理进程。Docker 和便携包会提前准备官方 AudioTransform 读取的三个目录，支持运行时安装目录只读。默认 checkpoint 为：

```text
piano-medium-double-1.0.safetensors
```

依赖安装命令：

```bash
python -m src.utils.install_inference --only aria-amt --repair
```

模型下载命令：

```bash
python download_aria_amt_model.py
```

默认搜索模型位置包括：

```text
~/.cache/music_ai_models/aria_amt
models/aria_amt                  # 打包资源
```

### ByteDance Pedal

ByteDance Pedal 是钢琴专用的带踏板转写后端，适合独奏钢琴或清晰的钢琴录音。它来自 ByteDance 的 High-Resolution Piano Transcription with Pedals 系统，本项目通过 `piano-transcription-inference` 包装，并保留上游 MIDI 中的延音踏板 `CC64`。

依赖安装命令：

```bash
python -m pip install "piano-transcription-inference==0.0.6" "audioread==3.1.0" "torchlibrosa>=0.1.0,<0.2" "matplotlib>=3.7.0,<4"
```

模型下载命令：

```bash
python download_bytedance_piano_model.py
```

默认搜索模型位置包括：

```text
~/.cache/music_ai_models/bytedance_piano
models/bytedance_piano           # 打包资源
```

## 钢琴后端选择建议

四个钢琴后端都是“钢琴专精模型”，不参与完整混音的多乐器识别。选择时可以按目标来分：

| 目标 | 推荐模式 | 说明 |
|------|----------|------|
| 使用项目默认 TransKun 路线 | `PIANO_TRANSKUN` | 使用 PyPI 包随附 V2 资源，依赖和 checkpoint 边界清楚。 |
| 对比官方数据增强 checkpoint | `PIANO_TRANSKUN_V2_AUG` | 使用独立下载并固定校验的 V2 Aug 资源。 |
| 使用另一种现代钢琴 AMT 后端 | `PIANO_ARIA_AMT` | 适合作为纯钢琴 A/B 候选。 |
| 需要踏板 CC64，尤其是古典、抒情、连奏明显的钢琴音频 | `PIANO_BYTEDANCE_PEDAL` | 保留 sustain pedal 控制事件；上游主仓库已归档，建议在目标环境做一次实际音频验证。 |

## 模型与公开对比

#### 当前已集成后端总览

| 后端/模型 | 类型 | 项目入口 | 公开质量口径 | 选择说明 |
|-----------|------|----------|--------------|----------|
| MuScriptor Large | 多乐器 AMT | `SMART` 默认模型 | 作者 D_Test 指标 60.4 / 72.4 / 48.6 / 49.6 / 47.8 | 可手动指定乐器或使用自动识别。 |
| Dettato 2.0.1 | 多乐器 AMT | `DETTATO` | 暂无同口径分数 | 自动识别乐器，原音采样率达到 40 kHz 时同时识别鼓点。 |
| TransKun 默认 V2 | 钢琴专精 | `PIANO_TRANSKUN` | TransKun V2 / pip checkpoint 在 MAESTRO V3 上有公开 F1 | 默认 TransKun 路线，随包权重边界清楚。 |
| TransKun V2 Aug | 钢琴专精 | `PIANO_TRANSKUN_V2_AUG` | 上游官方数据增强 checkpoint；不将不同 checkpoint 的指标混写 | 独立下载、固定大小与 SHA256 校验，不是默认 V2 的 fallback。 |
| Aria-AMT | 钢琴专精 | `PIANO_ARIA_AMT` | 公开 checkpoint；README 不写入未发布的同口径统一 F1 | 适合常规纯钢琴 A/B。 |
| ByteDance Pedal | 钢琴专精 / 踏板感知 | `PIANO_BYTEDANCE_PEDAL` | MAESTRO note onset F1 / 踏板 onset F1 = 96.72% / 91.86% | 需要踏板 CC64 时优先选择。 |
MuScriptor 属于多乐器后端，下面的钢琴专精模型对比采用钢琴评测指标。

#### 钢琴专精模型对比（公开可核实）

#### 钢琴同类模型质量对比

| 模型 | 当前项目入口 | 同类型质量口径 | 公开结果 | 使用判断 |
|------|--------------|----------------|----------|----------|
| TransKun V2 | 公开研究 checkpoint | MAESTRO V3 `note onset F1 / onset+offset F1 / onset+offset+velocity F1` | **0.9832 / 0.9349 / 0.9296** | 公开钢琴 AMT 分数很强，适合作为钢琴专精质量参考。 |
| TransKun pip checkpoint（No Ext） | `PIANO_TRANSKUN` | MAESTRO V3 No Ext 同口径三项指标 | **0.9833 / 0.8149 / 0.8109** | 项目默认 TransKun 路线；仓库说明它不带 pedal extension。 |
| TransKun V2 Aug | `PIANO_TRANSKUN_V2_AUG` | 官方数据增强 checkpoint；不套用其他 checkpoint 的指标 | 未写入跨 checkpoint F1 | 用同一批本地钢琴音频与默认 V2 显式 A/B。 |
| Aria-AMT | `PIANO_ARIA_AMT` | 官方公开 checkpoint，但未发布与 TransKun 完全同口径的统一榜单 | 未写入统一 F1 | 已集成的钢琴 A/B 选项；建议用同一批本地钢琴音频比较。 |
| ByteDance Pedal | `PIANO_BYTEDANCE_PEDAL` | MAESTRO `note onset F1 / 踏板 onset F1` | **96.72% / 91.86%** | 同类中优势是踏板事件，输出 MIDI 会保留 sustain pedal `CC64`。 |

| 模型 | 公开来源 | Benchmark / 协议 | 公开结果 | 状态 | 说明 |
|------|----------|------------------|----------|------|------|
| [TransKun V2（论文 checkpoint）](https://github.com/Yujia-Yan/Transkun) | [TransKun 官方仓库 / model cards](https://github.com/Yujia-Yan/Transkun) | MAESTRO V3 `note onset F1 / onset+offset F1 / onset+offset+velocity F1` | **0.9832 / 0.9349 / 0.9296** | 开源 | 这是论文公开 checkpoint 的模型卡结果；项目另设 V2 Aug 独立入口，不混用指标 |
| [TransKun pip 随包 checkpoint（No Ext）](https://github.com/Yujia-Yan/Transkun) | [TransKun 官方仓库 / model cards](https://github.com/Yujia-Yan/Transkun) | MAESTRO V3 No Ext 同口径三项指标 | **0.9833 / 0.8149 / 0.8109** | 开源 | 仓库明确写明随 pip 包 checkpoint 为 `without pedal extension of notes`；对应项目默认 `PIANO_TRANSKUN` |
| [Aria-AMT](https://github.com/EleutherAI/aria-amt) | [EleutherAI 官方仓库](https://github.com/EleutherAI/aria-amt) | 公开 checkpoint 发布 | 仓库公开 `piano-medium-double-1.0.safetensors`；但仓库页未给出与上表完全同口径的统一 MAESTRO/MAPS 榜单 | 开源 | 已集成为钢琴 A/B 选项；暂无同协议公开 benchmark |
| [High-Resolution Piano Transcription with Pedals by Regressing Onset and Offset Times](https://arxiv.org/abs/2010.01815) | [论文](https://arxiv.org/abs/2010.01815) / [ByteDance 仓库](https://github.com/bytedance/piano_transcription) | MAESTRO `onset F1 / pedal onset F1` | **96.72% / 91.86%** | 论文 + 代码 | 代表性踏板感知钢琴论文；协议是钢琴专精口径，不应与多乐器 Slakh 分数混排 |

## 默认处理策略

MuScriptor 固定使用官方 v0.4.0 源码、权重、5 秒窗口和 MIDI writer，并提供两种分段衔接方式：默认的“标准”保留上游原始分段状态；“跨段延音衔接”连接跨分段的持续音符。这个开关不改变速度方案，两种方式默认不量化、过滤或重建音符。需要量化时，在结果编辑器中选择范围和网格，再点击“量化”。

## 失败时的行为

任务失败时显示原因，并保留诊断信息供排查。

以下情况会得到明确的失败结果和根因：

- 模型、checkpoint、上游源码或必需 Python 包缺失。
- FFmpeg / 音频解码失败。
- 所选转写模型加载或推理失败。
- 模型下载遇到证书、网络或完整性问题。

各场景的用户可见行为：

| 场景 | 当前行为 |
|------|----------|
| FFmpeg 转 WAV 失败 | 停止转换并保留 FFmpeg stderr |
| BPM 检测失败 | 停止处理并显示检测错误 |
| 配置非法模式/后端 | 未知值直接抛出校验错误；仅旧 `piano` 模式会兼容映射为 `smart` |
| SSL 证书验证失败 | 默认停止下载并提示配置 CA/代理；只有显式设置 `ALLOW_INSECURE_HF_DOWNLOAD=1` 才会跳过验证 |

如需尝试其他模型，请在模型选择器中切换后重新开始转换。

## 环境要求

| 项目 | 要求 |
|------|------|
| Python | 3.11–3.12；Windows 安装脚本支持并优先选择 3.11-3.12 |
| PyTorch | NVIDIA 使用 `torch/torchaudio==2.7.0`、`torchvision==0.22.0`。Intel XPU 使用 `torch/torchaudio==2.11.0+xpu`、`torchvision==0.26.0+xpu`。 |
| Git | 源码安装必需；Windows 安装器找不到 Git 时会明确停止 |
| FFmpeg | 必需；用于可靠处理 MP3/M4A/FLAC/OGG 等格式 |
| GPU | Windows 和 Linux/WSL2 使用 NVIDIA CUDA 12.8。Windows 另有独立 Intel XPU 安装及本地构建入口，需在目标 Intel 设备通过硬件检测。无可用设备时不会自动切换到 CPU。 |
| 磁盘 | 完整源码安装建议预留至少 40 GB。打包时另计下载缓存、暂存和成品。同卷硬链接共享实际占用。 |
| 系统 | Windows 10/11、Linux、WSL2 |

各平台使用各自固定的兼容运行时；跨平台覆盖 NumPy/Torch 组合不属于支持范围：

| 平台 | Python / Torch | NumPy 与 GPU 运行时 | 发布边界 |
|------|----------------|---------------------|----------|
| Windows / NVIDIA 桌面与便携目标 | Python 3.11-3.12；Torch 2.7.0 / torchaudio 2.7.0 / torchvision 0.22.0 | NumPy 1.26.4；CUDA 12.8 wheel | 源码与便携发布均按此契约校验；`release.yml` 同时执行第三方许可闭集门禁、模型身份校验和成品烟测 |
| Windows / Intel XPU | Python 3.11–3.12，Torch 与 torchaudio 2.11.0，torchvision 0.26.0 | NumPy 1.26.4，Intel XPU | 独立 venv-xpu，本地构建 |
| Linux / NVIDIA 源码运行 | Python 3.11-3.12 x64；Torch 2.7.0 / torchaudio 2.7.0 / torchvision 0.22.0 | NumPy 1.26.4；NVIDIA 驱动兼容 CUDA 12.8；仅 `cu128` | `install.sh` / `run.sh` 对完整六模式执行精确运行时校验；安装器要求 Debian/Ubuntu/WSL2 的 apt 软件源提供对应 Python venv/dev 包；`build.yml` 只做源码、测试和打包契约检查 |
| Linux / AMD/ROCm | 尚未完成完整六模式实机验收 | 本次替换没有扩大已验证的硬件范围 | 当前不支持；安装脚本会停止并说明兼容性问题 |
| Hugging Face Space | Python 3.12.12；Torch 2.8.0 / torchaudio 2.8.0 / torchvision 0.23.0 | NumPy `>=2,<2.5`；ZeroGPU | 使用 `space/requirements.txt`；桌面 NumPy 1.26 不属于 Space 兼容组合 |
| Google Colab | Colab 当前预装 Python/Torch | 保留预装 Torch；只安装 pinned Web/runtime 依赖 | 避免替换 Torch 导致 CUDA 运行库冲突 |

Windows 源码版应放在本机磁盘的纯英文、无空格目录，例如：

```text
C:\MusicToMidi
D:\Projects\music-to-midi
```

含中文、空格或括号的路径可能导致 PyTorch DLL 加载失败。映射盘和 UNC/SMB 网络路径尚未通过源码虚拟环境身份验收，可能让 `venv` 记录路径与启动路径不一致；本机 NTFS 的纯英文无空格目录是当前已支持的源码运行位置。

## 快速开始

### MuScriptor gated 授权

完整源码一键安装器会先检查三档 MuScriptor 仓库的访问权限，即使之后只使用 Dettato 也会执行这一步。Docker 按启用的配置准备模型，新部署默认启用 Dettato 和 TransKun。

MuScriptor Small / Medium / Large 都是 Hugging Face gated 模型，匿名用户无法下载。源码安装的授权条件是：同一个 Hugging Face 账户已在浏览器中分别接受 [Small](https://huggingface.co/MuScriptor/muscriptor-small)、[Medium](https://huggingface.co/MuScriptor/muscriptor-medium)、[Large](https://huggingface.co/MuScriptor/muscriptor-large) 的条款，并在账号获批后从项目隔离环境登录：

```powershell
# Windows；无 venv 时的最小授权环境仅包含官方 HF CLI
py -3.11 -m venv venv
.\venv\Scripts\python.exe -m pip install "huggingface_hub>=0.20,<2" "hf_xet==1.5.2"
.\venv\Scripts\hf.exe auth login
```

```bash
# Linux / WSL2
python3.11 -m venv venv
./venv/bin/python -m pip install "huggingface_hub>=0.20,<2" "hf_xet==1.5.2"
./venv/bin/hf auth login
```

登录使用具有三个 gated 仓库读取权限的个人 token。仓库、README、命令行参数和日志都不是受支持的 token 存放位置；无人值守环境的凭据入口是受保护的 `HF_TOKEN` secret。总下载脚本会在下载其它大型模型前依次做三个轻量权限预检，任一仓库未接受条款或未登录都会立即停止，不会改用其它模型。完整便携 release 已随包携带通过身份校验的权重，启动时不再从 Hub 下载；这不改变 CC BY-NC 4.0 与附加条款的适用范围。

### Windows

推荐：

```powershell
powershell -ExecutionPolicy Bypass -File .\run.ps1
```

或双击：

```text
run.bat
```

启动时检查项目虚拟环境、核心依赖、Beat This final0、MuScriptor、钢琴模型和试听资源。

Intel GPU 使用独立的原生 XPU 环境，不与 CUDA 环境共用 wheel 或 DLL：

```powershell
powershell -ExecutionPolicy Bypass -File .\install_xpu.ps1
powershell -ExecutionPolicy Bypass -File .\run_xpu.ps1
```

安装和启动时会检查 Intel XPU 的矩阵、FFT、STFT 和 BF16 卷积运算。

MuScriptor Large 的 5.1 GiB checkpoint 在 XPU 上固定使用 `safetensors==0.8.0` 的官方 `pread` reader，并按文件偏移顺序一次只装载一个张量。XPU 路径会先打开惰性的 `pread` 文件句柄，再建立约 5.50 GiB 的统一内存模型，避免模型占用系统提交空间后才打开 checkpoint 所触发的 Windows `os error 1455`。该实现不会把完整 checkpoint 映射为 PyTorch storage，也不改变官方权重、精度与 writer；读取失败会直接停止，不会改回 mmap、扩大页面文件或自动重试。

Intel XPU Web 后端为每个任务启动独立进程，任务完成后释放显存。

### Linux / WSL2

```bash
chmod +x run.sh
./run.sh
```

启动时检查项目虚拟环境、核心依赖、Beat This final0、MuScriptor、钢琴模型和试听资源。

### 源码直接运行

受支持的源码运行环境是仓库内隔离且与加速器匹配的虚拟环境：NVIDIA CUDA 使用 `venv`，Windows Intel XPU 使用 `venv-xpu`。`run.ps1` 与 `run_xpu.ps1` 会在导入 GUI 和模型依赖前分别选择并严格校验解释器路径、`include-system-site-packages=false`、MuScriptor 包位置、版本和七个源码 SHA-256；全局 `python -m src.main` 会被拒绝。

```powershell
# Windows 桌面 App
.\venv\Scripts\python.exe -m src.main

# Windows Web 前后端；自动识别局域网 IPv4 并打开前端
.\venv\Scripts\python.exe -m src.web
```

```bash
# Linux / WSL2 桌面 App
./venv/bin/python -m src.main

# Linux / WSL2 Web 前后端；浏览器手动打开终端显示的地址
./venv/bin/python -m src.web --no-window
```

## 手动安装

### 1. 创建虚拟环境

Windows:

```powershell
py -3.11 -m venv venv
.\venv\Scripts\activate
python -m pip install --upgrade pip wheel "setuptools==80.10.2"
```

Linux:

```bash
python3.11 -m venv venv
source venv/bin/activate
python -m pip install --upgrade pip wheel "setuptools==80.10.2"
```

### 2. 安装 PyTorch

CUDA 12.8（完整六模式受支持且由启动器严格校验的运行时）:

```bash
pip install torch==2.7.0 torchaudio==2.7.0 torchvision==0.22.0 --index-url https://download.pytorch.org/whl/cu128
```

Windows Intel XPU 的标准安装入口是 `install_xpu.ps1`。手动准备对应独立的 `venv-xpu` 和 `requirements-xpu.txt` 固定版本；在 `venv` 中覆盖 CUDA wheel 会破坏两套环境的隔离契约。

Intel XPU 没有可直接等同 NVIDIA `sm_XX` 的项目级兼容版本号。该栈通过 oneAPI/Level Zero 发现设备，常规 JIT 路径由 Intel Graphics Compiler 按实际硬件生成代码；真正的支持边界以固定 PyTorch 版本的官方硬件矩阵、操作系统/驱动要求和本项目启动时的真实算子门禁共同决定，不能把“任意 Intel GPU”视为自动兼容。

`torchaudio` 2.11 的 `load/save` 已改为依赖 TorchCodec；TorchCodec 在 Windows 上又要求 full-shared FFmpeg DLL。项目不把缺失 DLL 隐藏成运行时回退：所有公开输入先由随包 FFmpeg 显式转换为 WAV，转写器再用固定的 libsndfile PCM 读取器生成 channels-first float32 张量，重采样和模型推理仍由 torchaudio/PyTorch 在通过启动检测的 XPU 设备上执行。

`cu118` / CUDA 11 不属于当前一键启动器和完整六模式验收契约；启动器检测到该环境时会停止并提示更新。

AMD/ROCm 尚未完成完整六模式实机验收，当前安装脚本仍会停止并说明兼容性问题。

官方发布使用 CUDA 12.8。Windows Intel XPU 请使用单独的本地构建脚本。

### 3. 安装项目依赖

```bash
pip install -r requirements.txt
python -m src.utils.install_inference
python -m pip check
python -m src.utils.source_runtime
```

安装器验证两个上游源码压缩包的 SHA-256，构建带 `+mtm.1` 标识的本地兼容包。Aria-AMT 绑定所选环境中配套的 Torch 和 torchaudio，MuScriptor 支持 NumPy 1.26.4 至 2.4.x。推理源码保持不变。


以上手动步骤用于 CUDA 环境。Windows Intel 请运行 `install_xpu.ps1`。修复已有环境时，先激活对应的虚拟环境，再执行以下命令。安装器会先校验上游源码和依赖，再重装兼容包。

```bash
python -m src.utils.install_inference --repair
python -m pip check
```

### 4. 下载并校验全部模型

```bash
python download_sota_models.py
```

模型默认缓存到：

```text
~/.music-to-midi/models/beat_this
~/.music-to-midi/models/dettato
~/.cache/music_ai_models/tsumugi-chords
~/.cache/music_ai_models/transkun_v2_aug
~/.cache/music_ai_models/aria_amt
~/.cache/music_ai_models/bytedance_piano
~/.cache/music_ai_models/fluidsynth/2.5.6
~/.cache/music_ai_models/musescore/4.7.6
${HF_HOME:-~/.cache/huggingface}/hub  # MuScriptor 三档与 MuseScore SoundFont
```

Windows 中的 `~` 是 `%USERPROFILE%`。NVIDIA 源码环境为仓库内 `venv`，Windows Intel XPU 使用独立的 `venv-xpu`，桌面默认输出为仓库内 `MidiOutput\<音频文件名>`，日志在 `%USERPROFILE%\.music-to-midi\logs`。默认 TransKun V2 资源位于所选环境中的 `transkun==2.0.1` 包内；便携版则只读取发布目录内的 `models`、`runtime` 与 `tools` 资源，不依赖上述源码缓存。

默认 TransKun V2 的模型资源随 `transkun==2.0.1` 安装；`PIANO_TRANSKUN` 资源或身份异常对应的修复命令是 `python -m pip install --force-reinstall --no-deps "transkun==2.0.1"`。`PIANO_TRANSKUN_V2_AUG` 使用独立缓存，由 `python download_transkun_v2_aug_model.py` 准备。

### 5. 启动

```powershell
# Windows
.\venv\Scripts\python.exe -m src.main
```

```bash
# Linux / WSL2
./venv/bin/python -m src.main
```

## Google Colab

笔记本同步 `origin/master`。请先核对安装单元输出的提交号。本地尚未推送的修改不会自动出现在 Colab 中。

Colab 入口：

```text
colab_notebook.ipynb
```

使用步骤：

1. 打开笔记本。
2. 选择 GPU 运行时。
3. 若要使用 MuScriptor，先按上文逐项接受三个 gated 仓库条款，把 token 保存为 Colab 私有 secret `HF_TOKEN`，并在第 3 个代码单元勾选 `ENABLE_MUSCRIPTOR`；该单元会在启动前验证三档访问权限。
4. 依次运行其余单元格。
5. 最后一个单元格会启动 Gradio，并输出公开访问链接。

Colab 版本会保留预装 PyTorch，避免重装 torch 导致 CUDA 运行库冲突。

## Gradio Space

下列上限按单个文件计算，实际可用时长还取决于账户剩余额度。片段过短时可能检测不到足够拍点或完整音符。可在本地或 Colab 使用较长片段。已知编制时，可在 MuScriptor 中只选实际存在的乐器。

Space 入口：

```text
space/app.py
```

本地启动：

```bash
cd space
python app.py
```

Colab 和 Space 共用 Gradio 界面。ZeroGPU 适合短片段，MuScriptor Large、Medium、Small 的准入时长上限分别为 5 秒、8 秒、10 秒，Dettato 为 20 秒，四种钢琴模式均为 10 秒。片段须能检测到至少 8 个节拍。较长的录音可用本地 GPU 或 Colab。

Space 的失败请求会立即删除专属输出目录；成功结果会保留给 Gradio 下载，默认在 24 小时后进入过期清理，并在后续请求删除过期结果或在 Space 实例正常退出时清理。Colab 同样在失败时立即清理，并把成功结果保留到当前运行时结束；Gradio 缓存按 24 小时进入清理。

## 便携版打包

[第三方清单](THIRD_PARTY_NOTICES.md) 记录了 25 项组件及其授权信息。打包前会校验清单和文件身份。

Windows CUDA 完整三包构建（桌面 App、Web 后端、Web 前端）：

```powershell
powershell -ExecutionPolicy Bypass -File .\build_web_executables.ps1
```

Windows Intel XPU 本地打包使用独立的 `venv-xpu`。请先在目标硬件上完成算子检测。

```powershell
powershell -ExecutionPolicy Bypass -File .\build_portable_xpu.ps1
```

CUDA 输出为 `dist\MusicToMidi-App`、`dist\MusicToMidi-WebBackend`、`dist\MusicToMidi-WebFrontend`；XPU 输出为 `dist\MusicToMidi-XPU-App`、`dist\MusicToMidi-XPU-WebBackend`、`dist\MusicToMidi-WebFrontend`。Web 前端不含推理运行时，因此 CUDA/XPU 共用同一套前端文件；每个输出目录中的 `_internal` 与该目录对应。

完整模型与运行时会让 XPU 便携目录超过 20 GB。构建盘空间不足时，可把临时目录和成品目录指定到同一块有足够空间的 NTFS 卷；删减模型或留下半成品会使成品校验失败：

```powershell
powershell -ExecutionPolicy Bypass -File .\build_portable_xpu.ps1 `
  -BuildRoot C:\MusicToMidi-XPU-build `
  -DistRoot C:\MusicToMidi-XPU-dist
```

XPU wrapper 默认只对同卷的 staged 资源建立 NTFS 硬链接，跨卷资源仍逐文件复制；两种路径都继续执行 staged 与 packaged SHA-256/manifest 校验。硬链接创建失败会终止构建并显示文件错误。有效的 `BuildRoot` 与 `DistRoot` 是互不嵌套的普通目录；盘根和项目根会被参数校验拒绝。

自定义 Python 或 FFmpeg 路径：

```powershell
powershell -ExecutionPolicy Bypass -File .\build_web_executables.ps1 `
  -PythonExe .\venv\Scripts\python.exe `
  -FfmpegDir C:\ffmpeg\bin
```

打包脚本要求并严格校验以下全部资源；缺少任一项，或大小、SHA256、源码 manifest、运行时包身份不符时，会在 PyInstaller 前立即失败：

```text
MuScriptor Small / Medium / Large + MuseScore SoundFont + FluidSynth
Dettato + dettato-evidence + dettato-grouper + dettato-drums -> models/dettato
Beat This final0 + Tsumugi-Chords + MuseScore Studio
transkun==2.0.1 包及其内置默认 V2 资源
TransKun V2 Aug 模型缓存 -> models/transkun_v2_aug
Aria-AMT 模型缓存 -> models/aria_amt
ByteDance Piano 模型缓存 -> models/bytedance_piano
ffmpeg.exe / ffprobe.exe
```

便携版资源来源优先级：

```text
MUSIC_TO_MIDI_BUNDLE_MUSCRIPTOR_SMALL_DIR
MUSIC_TO_MIDI_BUNDLE_MUSCRIPTOR_MEDIUM_DIR
MUSIC_TO_MIDI_BUNDLE_MUSCRIPTOR_LARGE_DIR
MUSIC_TO_MIDI_BUNDLE_BEAT_THIS_DIR
MUSIC_TO_MIDI_BUNDLE_TRANSKUN_V2_AUG_DIR 或 ~/.cache/music_ai_models/transkun_v2_aug 或 checkpoints/transkun_v2_aug
MUSIC_TO_MIDI_BUNDLE_ARIA_AMT_DIR 或 ~/.cache/music_ai_models/aria_amt 或 checkpoints/aria_amt
MUSIC_TO_MIDI_BUNDLE_BYTEDANCE_PIANO_DIR 或 ~/.cache/music_ai_models/bytedance_piano 或 checkpoints/bytedance_piano
MUSIC_TO_MIDI_BUNDLE_FFMPEG_DIR 或 tools/ffmpeg / ffmpeg
```

构建结果包含以下三个完整目录：

```text
dist/MusicToMidi-App/
dist/MusicToMidi-WebBackend/
dist/MusicToMidi-WebFrontend/
```

桌面用户使用完整 App 目录；Web 用户使用完整 WebBackend 与 WebFrontend 目录。单个 EXE 不包含对应角色的全部运行文件。

## 项目结构

```text
src/
  core/
    pipeline.py              # 主处理流水线
    muscriptor_transcriber.py
    dettato_transcriber.py
    transkun_transcriber.py  # TransKun 默认 V2 钢琴专用后端
    transkun_v2_aug_transcriber.py # TransKun V2 Aug 钢琴专用后端
    aria_amt_transcriber.py  # Aria-AMT 钢琴专用后端
    bytedance_piano_transcriber.py # ByteDance Pedal 钢琴专用后端
    midi_generator.py        # MIDI 生成与后处理
    beat_detector.py         # BPM/节拍检测
  gui/
    main_window.py           # PyQt6 主窗口
    widgets/track_panel.py   # 模式、后端、模型选择
    workers/processing_worker.py
  models/
    data_models.py           # Config、ProcessingResult、NoteEvent 等
    gm_instruments.py        # GM 128 乐器映射
  utils/
    runtime_paths.py         # 运行时资源路径

space/app.py                 # Gradio Web 界面
colab_notebook.ipynb         # Colab 运行入口
download_sota_models.py      # Beat This + 全部公开工作流模型下载 + 默认 TransKun 严格校验
download_dettato_model.py    # Dettato 四组权重与配置下载、校验和修复
download_transkun_v2_aug_model.py # TransKun V2 Aug 下载与校验
download_aria_amt_model.py   # Aria-AMT 模型下载
download_bytedance_piano_model.py # ByteDance Pedal 模型下载
MusicToMidi.spec             # PyInstaller 配置
```

## 开发命令

以下命令同样在仓库内 `venv` 激活后执行。

```bash
pytest
pytest tests/test_pipeline_removed_modes.py -v
black src/
isort src/
flake8 src/
mypy src/
pyinstaller MusicToMidi.spec
```

常用自检：

```bash
python -m src.main --self-test
python -c "from src.utils.gpu_utils import print_gpu_diagnosis; print_gpu_diagnosis()"
```

## 常见问题

### PyTorch DLL 加载失败

优先检查：

- 项目路径是否含中文、空格或括号。
- 是否已安装 Visual C++ Redistributable 2022 x64。
- PyTorch、torchaudio、torchvision 版本是否匹配。

Windows 可重新运行：

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

### FFmpeg 不可用

Windows 可使用安装脚本自动安装，或手动安装后加入 PATH。Linux:

```bash
sudo apt-get update
sudo apt-get install -y ffmpeg
```

### 钢琴专用转写不可用

默认 TransKun 模式需要 `transkun` 包和其随包预训练资源：

```bash
python -m pip install --force-reinstall --no-deps "transkun==2.0.1"
python -m pip check
```

TransKun V2 Aug 模式使用独立、固定校验的官方 checkpoint：

```bash
python download_transkun_v2_aug_model.py
```

Aria-AMT 模式需要 `aria-amt` 包和 checkpoint：

```bash
python -m src.utils.install_inference --only aria-amt --repair
python download_aria_amt_model.py
```

### BPM 检测失败

当前版本不会用默认 120 BPM 继续生成 MIDI。若 Beat This `final0` 模型缺失/身份不符，或检测结果不足、乱序、含 NaN、局部速度不可信，流程会停止并报告具体错误；不会改用 librosa、第二检测器或旧 BPM。

### 配置校验失败

未知的处理模式、转写后端或多乐器模型会直接报错，不会自动改成默认值。有效配置值如下：

```text
processing_mode: smart / piano_transkun / piano_transkun_v2_aug / piano_aria_amt / piano_bytedance_pedal
transcription_backend: muscriptor
multi_instrument_model: muscriptor
```

旧配置中的 `processing_mode=piano` 会兼容映射为 `smart`。

## 许可证

本项目使用 MIT License。第三方模型、数据和上游仓库遵循各自许可证与使用条款；代码改编与完整声明见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
