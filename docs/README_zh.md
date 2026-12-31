# 音乐转 MIDI 转换器

**Linux v1.12.0 试听修复**　如果能转写但无法试听，请退出程序，按[修复步骤](portable-build.md#linux-v1120-试听修复)运行一次脚本。完整包和增量升级后的安装都适用。

[速度图、节拍纠错、量化强度／三连音与导出整理](midi-timing-export.md)覆盖桌面、Space、Colab、Web/API、CLI、Docker 和便携入口；实际接入固定官方 MuScriptor 0.4.0，保持六模式依赖基线。

**[v1.12.0 升级说明](releases/v1.12.0.md)** · [项目备份与恢复](projects.md) · [Docker 部署](docker-deployment.md) · [便携包](portable-build.md)

已有 v1.11.0 GPU 便携版时，从 [v1.12.0 下载页](https://github.com/mason369/music-to-midi/releases/tag/v1.12.0) 选择对应系统的 `GPU-Update-v1.11.0-to-v1.12.0` 包。备份项目、退出程序，把升级文件夹解压到原 App 目录旁。Windows 双击 `Update.cmd`，Linux 在升级文件夹运行 `bash Update.sh`。首次安装或版本不匹配时下载完整包全部分卷。[目录示例和故障处理](portable-build.md#离线增量升级)。

| 要处理的录音 | 建议入口 |
|---|---|
| 不确定乐器编制的完整混音 | 默认 MuScriptor Large，乐器留空即可自动识别。Medium 和 Small 使用更小的权重。 |
| 希望自动归类乐器，或使用默认 Docker 配置 | 选择 Dettato。原始采样率低于 40 kHz 时跳过鼓点，保留有音高的乐器。 |
| 钢琴独奏 | 可选 TransKun、TransKun V2 Aug、Aria-AMT。需要延音踏板事件时选 ByteDance Pedal。 |
| 原音和弦 | 在桌面版识别、试听和弦，也可单独导出和弦 MIDI。 |

六种模式共八条转写路线。升级前请保留旧程序、原始录音和项目包。使用已停用模式的项目请用原音重建。已有的独立录音可用 `track-to-midi` 转写，MIDI 仍能按乐器分别导出。

发布工具修复后可[继续公开原批已验收产物](portable-build.md#发布目录)：核对全部验收结果、原标签提交和不可变产物身份，不移动标签或混入重新构建的附件。包内依赖与许可记录保留。

乐谱导出保留选定网格和音符时值，写回源 MIDI 全部速度事件，并跨拍号显式写入三连音。同音高重叠通过独立声部及必要的附加谱表保留延音。Tab 校验同时音、持续音、延音线与音域；无法完整分配弦位的声部保留全部五线谱，并附具体位置的双语报告。见[排谱细节](midi-timing-export.md)。乐谱缓存含版本标识，升级后重新生成修复后的排谱。

钢琴高低声部清晰分开时，乐谱会用双谱表显示。想让谱面更简洁，可先试 `1/16` 网格和 100% 量化强度。降低强度会保留更多演奏细节，谱面也可能出现更短的休止符和更多延音线。

[更新说明](../CHANGELOG.md)

桌面下载 MIDI 或立体声 WAV 失败时会显示原因并记录完整错误，当前转换结果仍可继续使用；修正路径、文件占用或权限问题后可以重试。日志位于 `~/.music-to-midi/logs/`；便携版优先使用程序旁的 `runtime/logs/`。

结果编辑器默认显示并播放全部 MIDI 声部，支持多声部同时独奏、全部/当前可听声部合并导出，以及所有声部分别导出 ZIP。空格播放/暂停，Shift+空格停止并回到开头。拖动卷帘下边缘可调节高度，右侧页面滚动条随内容增长。查看不同音高时，逐拍标尺保持可见。钢琴键盘固定在卷帘左侧，播放时按音高点亮，横向滚动时保持可见。桌面 MIDI 窗口上方提供从原始音频识别、与小节同步的 Tsumugi-Chords 和弦，播放跟随、缩放和滚动均随卷帘逐帧同步，点击可单独试听。独立 Web/API 的结果下载也支持逐声部 MIDI ZIP。详见[结果编辑器说明](soundfont-and-sheet-music.md)。

和弦按根音配色并随播放头高亮；短片段显示完整标签，密集处通过错行和引线标明真实位置。桌面、Space 和 Colab 的 MIDI 音符支持当前位置高亮及悬停详情，显示音高、声部、力度和时间；静音声部不显示播放高亮，编辑选区保持独立。
和弦识别对已声明帧数的原生 FLAC 使用无损 PCM32 解码，核对完整帧数及文件内提供的样本 MD5，兼容附带尾部标签且音频完整的文件。真正损坏、截断或校验不符会明确报错，不跳过坏帧或补静音；其他格式及未声明长度的 FLAC 继续使用严格 FFmpeg 解码。
桌面版按显卡容量调整和弦识别的显存上限。若显存仍不足，已转写的 MIDI 会保留。将鼠标移到和弦栏查看原因，关闭其他占用显存的程序后，点击和弦栏即可重试。
重新打开结果时，若和弦缓存损坏，程序会从原音重新识别。单独转换和弦 MIDI 时，文件写入和试听加载分别报告结果，试听失败不会撤销已完成的导出。
桌面和弦栏支持“和弦随曲播放”和独立 0～200% 音量，首次默认关闭随播、100% 音量，并记住上次设置。关闭随播仍可点击单独试听；0% 同时静音随播和点击试听。和弦与歌曲共用音频时钟，暂停、跳转、工程 BPM 与倍速保持同步，长和弦不会因小节分块重复发声，N/X 不发声。响度校准、平滑调节与峰值保护只作用于试听，导出文件保持原样。便携 App / 可执行 App 共用桌面实现；Space、Colab、独立 Web/API、Docker 和便携 Web 当前没有和弦栏。

<p align="center">
  中文 | <a href="./README.md">English</a>
</p>

支持 MuScriptor、Dettato 多乐器转写和四种钢琴专用转写，提供节拍分析、和弦识别、MIDI 编辑、试听和乐谱导出。

## 独立 Web API 与浏览器前端

独立 Web API 与浏览器前端调用同一个 `MusicToMidiPipeline`，提供与桌面版一致的六种模式。Windows 发布版按用途提供三个目录：

| 包 | 启动文件 | 用途 |
|----|----------|------|
| `MusicToMidi-App` | `MusicToMidi.exe` | 本机桌面 App |
| `MusicToMidi-WebBackend` | `MusicToMidiBackend.exe` | GPU 推理、任务队列、结果文件与 API |
| `MusicToMidi-WebFrontend` | `MusicToMidiFrontend.exe` | 浏览器界面和静态资源，不包含推理模型 |

源码环境在仓库根目录使用一条命令启动 Web 前后端：

```powershell
.\venv\Scripts\python.exe -m src.web
```

该入口会自动识别服务电脑的主要局域网 IPv4，依次启动 WebBackend 和 WebFrontend，确认两端就绪后自动打开 Edge 应用窗口。终端显示的 Web 地址可由同一局域网的其他电脑直接访问；按 `Ctrl+C` 或关闭 Edge 应用窗口会一并停止前后端。多网卡或 VPN 环境可明确指定服务地址：

```powershell
.\venv\Scripts\python.exe -m src.web --host 192.168.1.50
```

其他电脑通过浏览器访问终端显示的 `http://<服务电脑局域网IPv4>:5173`。服务电脑的 Windows 防火墙规则把 TCP `5173` 和 `8765` 限制在受信任局域网内。

打包版的启动顺序是 WebBackend 包中的 `MusicToMidiBackend.exe`，随后是 WebFrontend 包中的 `MusicToMidiFrontend.exe`。同机使用默认配置即可；局域网使用时，两个 EXE 旁边首次运行生成的 `MusicToMidiBackend.json` 和 `MusicToMidiFrontend.json` 保存网络配置，重启后由其他电脑访问前端地址。其他电脑只需要浏览器，不需要安装任何包。后端健康检查为 `http://<后端地址>:8765/api/v1/health`，API 文档为 `http://<后端地址>:8765/docs`。

浏览器支持 multipart 音频上传、查看进度、取消、重试、下载结果和生成乐谱。

独立 Web 版本面向受信任局域网，不内置认证、授权或 TLS；直接暴露到互联网会形成无认证服务。完整的配置 JSON、防火墙命令、连通性验证、停止方式和前后端分机部署说明见 [web/README.md](../web/README.md)。

Docker 自托管默认入口是 `http://127.0.0.1:7860`。当前源码的自托管和生产环境模板都使用 `MUSIC_TO_MIDI_ENABLED_PROFILES=dettato,piano_transkun`，默认启用 Dettato 和 TransKun。已有部署继续使用自己的 `.env`。启用 Dettato 前请确认后端镜像已包含该模型的运行代码。模型按所选配置下载到持久卷，常驻推理容器离线运行。完整的八种模型配置、安装、升级和故障排查见 [Docker 自托管指南](docker-deployment.md)。

## 界面演示

以下展示音频导入、Dettato 乐器识别、MuScriptor 实时预览和 MIDI 编辑。

MuScriptor 转写期间，钢琴卷帘会显示已识别的音符。桌面版在音频渲染后开放试听，网页进度面板显示最近 16 秒的音符和累计数量。

### 1. 主界面与完整混音转写

![主界面与完整混音转写](../resources/screenshots/01-main-interface.png)

### 2. 用 Dettato 自动识别乐器

在“处理模式”中选择“多乐器转写 (Dettato)”，无需手动指定乐器。需要鼓点时请使用原始采样率达到 40 kHz 的录音。

![Dettato 处理设置](../resources/screenshots/02-dettato.png)

### 3. MuScriptor 边转写边预览 MIDI

![MuScriptor 分片转写、可播放进度与钢琴卷帘预览](../resources/screenshots/04-muscriptor-progressive-midi-preview.png)

### 4. MIDI 结果编辑器

![MIDI 结果编辑器](../resources/screenshots/05-midi-editor.png)

## 当前能力

完整混音默认使用 MuScriptor Large，可选 Medium 或 Small。乐器列表留空时自动识别，手动选择会限制输出乐器。钢琴独奏可以直接选择下表中的四款专用模型。

[Dettato 2.0.1](https://github.com/kobimusic/dettato) 自动识别音符、校正起止时间、按乐器归类并检测鼓点。原始采样率低于 40 kHz 时会提示跳过鼓点识别，仍输出有音高的乐器。选择 Dettato 后无需指定乐器。可在现有环境中运行 `python download_dettato_model.py` 单独准备四组权重和配置，默认目录为 `~/.music-to-midi/models/dettato`。也可通过 `DETTATO_WEIGHTS` 指向包含四个模型子目录的本地目录。推理前会对八个文件逐一校验大小和 SHA-256。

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
| `PIANO_TRANSKUN_V2_AUG` | 音频 -> 官方 TransKun V2 Aug checkpoint -> MIDI | `<歌曲名>_piano_transkun_v2_aug.mid` | 独立模式，需要单独下载并校验 V2 Aug 资源。 |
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

运行日志现记录官方 MIDI writer 实际采用的 onset 校正、小节偏移及两者合成的净时间偏移；写出前保持“待计算”，不再误报为禁用校正或零偏移。此修复不改变 MIDI 字节，不增加模型推理或音符分析次数。后台实测与发布前检查见[时间轴核验](muscriptor-model.md#2026-10-12-时间轴日志修正与发布前核验)。

项目严格固定上游官方 `v0.4.0` 提交 `8a1ef88672cc23c26619adaff37ec48d82c0b906`，并对七个运行时源码文件执行 SHA-256 身份校验，不叠加未合并分支。全项目唯一的 Beat This `final0` 分析把完整拍点、BPM、可靠拍号和首个强拍传给官方 v0.4.0 BeatGrid；官方 onset 相位估计只在满足样本数与集中度阈值时校正，否则明确记录 0 校正。项目不启动第二套节拍检测，也不接受占位 120 BPM。tempo 归一化后复制到每个含音符轨以兼容 MuseScore，桌面、Space 和 Colab 使用相同网格显示拍线、强拍和交替小节。

三档 gated 权重分别固定为 [`muscriptor-large`](https://huggingface.co/MuScriptor/muscriptor-large) revision `8809fdfbed2affa7ade94a7059e746e3880720e7`、[`muscriptor-medium`](https://huggingface.co/MuScriptor/muscriptor-medium) revision `f32236969308476e01fd3aae67357de5feb05a2d`、[`muscriptor-small`](https://huggingface.co/MuScriptor/muscriptor-small) revision `8c127f603b807520fa465c838e9bfee8a91ada4e`。三者均采用 CC BY-NC 4.0 并附额外合法使用条件；有效授权来自同一个 Hugging Face 账户在浏览器中逐项接受三个仓库的条款，随后登录 CLI。`hf auth login` 不能代替网页接受条款，源码安装、Colab 与自行部署 Space 也无法匿名全自动下载：

```bash
hf auth login
python download_muscriptor_model.py --size all
```

三档可分别选择；Large 质量优先，Medium 平衡速度与质量，Small 参数最少。三档均固定使用官方 5 秒窗口、prelude forcing 和单次生成路径。Large 是约 1.3B 参数的 decoder-only Transformer，以 5 秒、16 kHz 单声道分片生成 onset、offset、pitch 和 36 组乐器事件。训练包含约 145 万 MIDI 合成预训练、17 万首/约 11,000 小时真实音乐微调，以及 300 首高质量转写的强化学习后训练。

作者在 372 首真实多乐器 `D_Test` 上报告：

| 模型 | Onset F1 | Frame F1 | Offset F1 | Drums F1 | Multi F1 |
|---|---:|---:|---:|---:|---:|
| MuScriptor Large | **60.4** | **72.4** | **48.6** | **49.6** | **47.8** |

这些分数来自作者的留出评测集，其他类型的音乐可能有不同表现。MuScriptor 不输出 velocity，权重限非商用。

Hub 仓库创建于 2026-06-30；论文和 Mirelo 文章发布于 2026-07-09；当前权重 revision 更新于 2026-07-10；官方源码 `v0.4.0` 发布于 2026-10-20。Mirelo Studio 另有一个“使用更多数据训练”的私有增强版，但官方未公布其权重、revision 或同协议分数，不能视作任一公开 MuScriptor checkpoint。

完整训练消融、8 个公共数据集逐项分数、Small/Medium/Large 规模对比、乐器条件收益与前沿观察见 [MuScriptor 模型研究、分数与项目定位](muscriptor-model.md)。

### TransKun 默认 V2

TransKun 默认 V2 是钢琴专用转写后端，适合纯钢琴或以钢琴为主的音频。项目通过 `src/core/transkun_transcriber.py` 调用 `transkun` PyPI 包随附的预训练资源：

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

`PIANO_TRANSKUN_V2_AUG` 是与默认 V2 并列的独立路线，使用官方 `checkpointTransformerAug.zip` 中的 `checkpointMSimplerAug/checkpoint.pt` 与 `model.conf`。下载器会校验固定资源，两种模型在模式选择器中分别提供。

```bash
python download_transkun_v2_aug_model.py
```

默认搜索模型位置包括：

```text
~/.cache/music_ai_models/transkun_v2_aug
models/transkun_v2_aug
```

### Aria-AMT

Aria 音频预处理遵循官方长短音频分支：短音频先合并声道再用 torchaudio 重采样；长音频使用已有 FFmpeg 按原声道重采样为 float32，再合并声道。跨窗口拼接沿用官方恢复流程：非法序列由下一个既有重叠窗口重新生成；连续失败或结尾失败留下未恢复区间时停止输出，并报告具体秒数。模型、权重、精度、解码及 MIDI writer 保持官方实现，不修改 token，也不增加推理重试。MIDI 依赖固定为官方 `ariautils` 提交 `7c815755c6889a784b6a1b3343e9e8daa3e7d128`，包含上游同起点与零时值音符修正，运行时同时校验安装来源。稀疏钢琴 BPM 估计汇总短乐句的真实拍间隔，长空白不计入证据。复现对照、性能测量及跨平台验收边界见[钢琴转写故障分析](piano-transcription.md)。

Aria-AMT 是另一条钢琴专用后端。项目通过 `src/core/aria_amt_transcriber.py` 统一调用官方单文件推理和 MIDI writer；Linux 源码版使用独立的 `src.core.aria_amt_worker` 进程，将模型错误直接返回项目队列。Docker 和便携包会提前准备官方 AudioTransform 读取的三个目录，支持运行时安装目录只读。默认 checkpoint 为：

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
models/aria_amt
```

### ByteDance Pedal

ByteDance Pedal 是钢琴专用的带踏板转写后端，适合独奏钢琴或清晰的钢琴录音。它来自 ByteDance 的 High-Resolution Piano Transcription with Pedals 系统，本项目通过 `piano-transcription-inference` 包装，并保留上游 MIDI 中的延音踏板 `CC64`。

依赖安装命令：

```bash
python -m pip install "piano-transcription-inference==0.0.6" "audioread==3.1.0" "torchlibrosa>=0.1.0,<0.2" "matplotlib>=3.7.0,<4"
```

模型准备命令：

```bash
python download_bytedance_piano_model.py
```

默认搜索模型位置包括：

```text
~/.cache/music_ai_models/bytedance_piano
models/bytedance_piano
```

## 钢琴后端选择建议

四条钢琴路线都只面向钢琴，不负责完整混音的多乐器识别：

| 目标 | 推荐模式 | 说明 |
|------|----------|------|
| 使用项目默认 TransKun 路线 | `PIANO_TRANSKUN` | 使用 PyPI 包随附 V2 资源。 |
| 显式对比官方数据增强 checkpoint | `PIANO_TRANSKUN_V2_AUG` | 独立下载并固定校验。 |
| 使用另一种现代钢琴 AMT 后端 | `PIANO_ARIA_AMT` | 适合用同一批纯钢琴音频做 A/B。 |
| 需要踏板 CC64 | `PIANO_BYTEDANCE_PEDAL` | 保留 sustain pedal 控制事件；建议在目标运行环境实际验证。 |

## 模型与公开对比

#### 钢琴专精模型（公开可核实）

| 模型 | 公开来源 | Benchmark / 协议 | 公开结果 | 状态 | 说明 |
|------|----------|------------------|----------|------|------|
| [TransKun V2（论文 checkpoint）](https://github.com/Yujia-Yan/Transkun) | [TransKun 官方仓库 / model cards](https://github.com/Yujia-Yan/Transkun) | MAESTRO V3 `note onset F1 / onset+offset F1 / onset+offset+velocity F1` | **0.9832 / 0.9349 / 0.9296** | 开源 | 论文公开 checkpoint 的模型卡结果；项目默认入口使用 pip 随包资源 |
| [TransKun pip 随包 checkpoint（No Ext）](https://github.com/Yujia-Yan/Transkun) | [TransKun 官方仓库 / model cards](https://github.com/Yujia-Yan/Transkun) | MAESTRO V3 No Ext 同口径三项指标 | **0.9833 / 0.8149 / 0.8109** | 开源 | 对应项目默认 `PIANO_TRANSKUN`；上游说明为 `without pedal extension of notes` |
| TransKun V2 Aug | 官方数据增强 checkpoint | 与其他 V2 checkpoint 分开记录 | 未写入跨 checkpoint F1 | 见第三方清单 | 对应 `PIANO_TRANSKUN_V2_AUG`；用同一批本地音频与默认 V2 显式 A/B。 |
| [Aria-AMT](https://github.com/EleutherAI/aria-amt) | [EleutherAI 官方仓库](https://github.com/EleutherAI/aria-amt) | 公开 checkpoint 发布 | 仓库公开 `piano-medium-double-1.0.safetensors`；但仓库页未给出与上表完全同口径的统一 MAESTRO/MAPS 榜单 | 开源 | 已集成为钢琴 A/B 选项；暂无同协议公开 benchmark |
| [High-Resolution Piano Transcription with Pedals by Regressing Onset and Offset Times](https://arxiv.org/abs/2010.01815) | [论文](https://arxiv.org/abs/2010.01815) / [ByteDance 仓库](https://github.com/bytedance/piano_transcription) | MAESTRO `onset F1 / pedal onset F1` | **96.72% / 91.86%** | 论文 + 代码 | 代表性踏板感知钢琴论文；协议是钢琴专精口径，不应与多乐器 Slakh 分数混排 |

## 默认处理策略

MuScriptor 固定使用官方 v0.4.0 源码、权重、5 秒窗口和 MIDI writer，并提供两种分段衔接方式：默认的“标准”保留上游原始分段状态；“跨段延音衔接”连接跨分段的持续音符。这个开关不改变速度方案，两种方式默认不量化、过滤或重建音符。需要量化时，在结果编辑器中选择范围和网格，再点击“量化”。

六种模式只使用 Beat This `final0`：先清除竞争拍点、补计漏拍位置，再以全局最小二乘拟合 BPM；下拍独立推断拍号，置信不足时不写入拍号。默认自动写入检测到的唯一 BPM；“跟随原曲速度变化”才写稳定的段落级 tempo map。手动 30–300 BPM 是明确的工程 tempo 覆盖，会保留检测 BPM 的音乐 tick；该流程不量化或清理音符，事件内容保持不变。

发布后的 Standard MIDI 会回读校验 tempo、拍号和全部非 tempo 事件；DAW 需启用 tempo map/速度图导入。MuseScore 3/4 可能把未量化的演奏型 MIDI 判定为 human performance，重新跟拍并覆盖乐谱页显示 BPM。该数值来自 MuseScore 的 MIDI 导入器；项目不会为了强制制谱软件显示文件 tempo 而量化或移动模型音符。

## 环境要求

| 项目 | 要求 |
|------|------|
| Python | 3.11–3.12，Windows 安装脚本优先使用 3.11-3.12 |
| PyTorch | NVIDIA 基线为 `torch/torchaudio==2.7.0`、`torchvision==0.22.0`；Intel XPU 基线为 `torch/torchaudio==2.11.0+xpu`、`torchvision==0.26.0+xpu` |
| Git | 源码安装必需；找不到 Git 时安装器会明确停止 |
| FFmpeg | 必需；用于可靠处理 MP3/M4A/FLAC/OGG 等格式 |
| GPU | Windows 和 Linux/WSL2 使用 NVIDIA CUDA 12.8。Windows 另有独立 Intel XPU 安装及本地构建入口，需在目标 Intel 设备通过硬件检测。无可用设备时不会自动切换到 CPU。 |
| 磁盘 | 完整源码安装建议预留至少 40 GB。打包时另计下载缓存、暂存和成品。同卷硬链接共享实际占用。 |
| 系统 | Windows 10/11、Linux、WSL2 |

不同平台使用各自固定的兼容运行时；跨平台覆盖 NumPy/Torch 组合不属于支持范围：

| 平台 | Python / Torch | NumPy 与 GPU 运行时 | 发布边界 |
|------|----------------|---------------------|----------|
| Windows / NVIDIA 桌面与便携目标 | Python 3.11-3.12；Torch 2.7.0 / torchaudio 2.7.0 / torchvision 0.22.0 | NumPy 1.26.4；CUDA 12.8 wheel | 源码与便携发布均按此契约校验；`release.yml` 同时执行第三方许可闭集门禁、模型身份校验和成品烟测 |
| Windows / Intel XPU | Python 3.11–3.12，Torch 与 torchaudio 2.11.0，torchvision 0.26.0 | NumPy 1.26.4，Intel XPU | 独立 venv-xpu，本地构建 |
| Linux / NVIDIA 源码运行 | Python 3.11–3.12；Torch 2.7.0 / torchaudio 2.7.0 / torchvision 0.22.0 | NumPy 1.26.4；NVIDIA 驱动兼容 CUDA 12.8；仅 `cu128` | `install.sh` / `run.sh` 对完整六模式执行精确运行时校验；`build.yml` 只做源码、测试和打包契约检查 |
| Linux / AMD/ROCm | 不提供完整六模式兼容运行时 | 本次替换没有扩大已验证的硬件范围 | 当前不支持；安装脚本会停止并说明兼容性问题 |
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

Intel GPU 使用独立的原生 XPU 环境：

```powershell
powershell -ExecutionPolicy Bypass -File .\install_xpu.ps1
powershell -ExecutionPolicy Bypass -File .\run_xpu.ps1
```

安装和启动时会检查 Intel XPU 的矩阵、FFT、STFT 和 BF16 卷积运算。

### Linux / WSL2

```bash
chmod +x run.sh
./run.sh
```

启动时检查项目虚拟环境、核心依赖、Beat This final0、MuScriptor、钢琴模型和试听资源。

### 源码直接运行

受支持的源码运行环境是仓库内与加速器匹配的隔离环境：NVIDIA CUDA 使用 `venv`，Windows Intel XPU 使用 `venv-xpu`。入口会在导入 GUI 和模型依赖前严格校验解释器路径、`include-system-site-packages=false`、MuScriptor 包位置、版本和七个源码 SHA-256；全局 `python -m src.main` 会被拒绝。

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

`cu118` / CUDA 11 不属于当前一键启动器和完整六模式验收契约；启动器检测到该环境时会停止并提示更新。

Intel XPU 没有可直接等同 NVIDIA `sm_XX` 的项目级兼容版本号。该栈通过 oneAPI/Level Zero 发现设备，常规 JIT 路径由 Intel Graphics Compiler 针对实际硬件生成代码；真实支持边界由固定 PyTorch 版本的官方硬件矩阵、系统/驱动要求和本项目启动时的真实算子门禁共同决定，不能把任意 Intel GPU 视为自动兼容。

MuScriptor Large 的 5.1 GiB checkpoint 在 XPU 上固定使用 `safetensors==0.8.0` 的官方 `pread` reader，按文件偏移顺序逐张量装入设备。XPU 路径先打开惰性的 `pread` 文件句柄，再建立约 5.50 GiB 的统一内存模型，避免模型先占用系统提交空间后才打开 checkpoint 所触发的 Windows `os error 1455`。该路径不创建完整 checkpoint 的 PyTorch 内存映射，权重、精度和官方 writer 均不改变，失败也不会回退到 mmap、扩大页面文件或自动重试。

Intel XPU Web 后端为每个任务启动独立进程，任务完成后释放显存。

`torchaudio` 2.11 的 `load/save` 会委托给 TorchCodec，而 TorchCodec 的 Windows wheel 需要 full-shared FFmpeg DLL。项目不以 fallback 掩盖缺失 DLL：公开输入先由随包 FFmpeg 转成 WAV，再由固定的 libsndfile PCM 读取器生成 channels-first float32 张量；重采样与模型推理仍走已验证的 XPU 路线。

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
${HF_HOME:-~/.cache/huggingface}/hub  # MuScriptor 三档与 MuseScore SoundFont
```

Windows 中的 `~` 是 `%USERPROFILE%`。NVIDIA 源码环境为仓库内 `venv`，Windows Intel XPU 使用独立的 `venv-xpu`，桌面默认输出为仓库内 `MidiOutput\<音频文件名>`，日志在 `%USERPROFILE%\.music-to-midi\logs`。默认 TransKun V2 资源位于所选环境中的 `transkun==2.0.1` 包内；便携版只读取发布目录内的 `models`、`runtime` 与 `tools` 资源，不依赖上述源码缓存。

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

Space 失败请求会立即删除请求目录；成功结果保留给 Gradio 下载，默认在 24 小时后进入过期清理，随后在清理轮次或实例正常退出时删除。Colab 同样立即清理失败目录，并把成功结果保留到当前运行时结束；Gradio 缓存在 24 小时后进入清理。

## 便携版打包

[第三方清单](../THIRD_PARTY_NOTICES.md) 记录了 25 项组件及其授权信息。打包前会校验清单和文件身份。

Windows CUDA 桌面 App、Web 后端、Web 前端三包：

```powershell
powershell -ExecutionPolicy Bypass -File .\build_web_executables.ps1
```

Windows Intel XPU 本地打包使用独立的 `venv-xpu`。请先在目标硬件上完成算子检测。

```powershell
powershell -ExecutionPolicy Bypass -File .\build_portable_xpu.ps1
```

完整 XPU 成品超过 20 GB。仓库所在卷空间不足时，可把临时目录和成品目录指定到空间充足的 NTFS 卷；删减模型或保留半成品会使成品校验失败：

```powershell
powershell -ExecutionPolicy Bypass -File .\build_portable_xpu.ps1 `
  -BuildRoot C:\MusicToMidi-XPU-build `
  -DistRoot C:\MusicToMidi-XPU-dist
```

XPU wrapper 只在源与 staging 同卷时建立 NTFS 硬链接，跨卷资源正常复制；两者都继续执行 staged 与 packaged SHA-256/manifest 校验。硬链接失败会停止构建并显示文件错误。有效的两个根目录互不嵌套；盘根和项目根会被参数校验拒绝。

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

发布时以对应的完整目录为单位：桌面用户使用 App 目录，Web 用户使用 WebBackend 与 WebFrontend 两个目录。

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
download_sota_models.py      # MuScriptor、Dettato、钢琴与公共资源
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

默认 TransKun V2 模式需要 `transkun` 包和其随包预训练资源：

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

ByteDance Pedal 模式需要 `piano-transcription-inference`、`audioread`、`torchlibrosa`、`matplotlib` 和 ByteDance Piano checkpoint：

```bash
python -m pip install "piano-transcription-inference==0.0.6" "audioread==3.1.0" "torchlibrosa>=0.1.0,<0.2" "matplotlib>=3.7.0,<4"
python download_bytedance_piano_model.py
```

## 许可证

本项目使用 MIT License。第三方模型、数据和上游仓库遵循各自许可证与使用条款；改编代码声明与完整许可证见 [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md)。
