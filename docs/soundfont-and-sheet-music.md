# 音色库与乐谱导出 / SoundFonts and sheet music

## v1.12.0

六种模式均需为 MIDI 试听准备音色库，ZeroGPU 在申请 GPU 前检查该资源。按乐器下载得到的是 MIDI 声部。Linux 便携版单独设置 MuseScore 子进程的动态库搜索路径，在存在 `LD_LIBRARY_PATH_ORIG` 时恢复原值，避免加载桌面包的 Qt 或 Brotli 库。验收时同时打开原 MIDI、MusicXML、总谱和分谱 PDF。

All six modes prepare a playback SoundFont. ZeroGPU checks it before requesting a GPU. Instrument downloads contain MIDI parts. Frozen Linux builds restore the original library search path for the MuseScore child process to prevent Qt and Brotli conflicts. Verify the source MIDI, MusicXML and full score and part PDFs.

独立 Web 音色控件的脚本与样式分别从页面同源的 `/api/v1/soundfont-ui.js`、`/api/v1/soundfont-ui.css` 加载。便携前端直接提供共享资源，Docker 同源网关由 API 提供；推理数据请求仍使用配置的后端。Space/Colab 在既有页面 head 嵌入相同 JS/CSS。该结构兼容 `script-src 'self'` 和 Docker 的 `style-src 'self'`，无需跨域脚本、动态执行字符串或放宽 CSP。

Standalone Web loads SoundFont scripts/styles from same-origin `/api/v1/soundfont-ui.js` and `/api/v1/soundfont-ui.css`. The portable frontend serves shared assets directly; Docker's same-origin gateway serves them through the API. Inference requests still use the configured backend. Space/Colab embed the same JS/CSS in their existing page head. This respects self-only script/style policies without remote scripts, eval or weakened CSP.

```mermaid
flowchart LR
    S[共享音色 JS / CSS · Shared definitions] --> F[便携前端同源路径 · Portable frontend origin]
    S --> A[API 资源路径 · API assets]
    A --> G[Docker 同源网关 · Same-origin gateway]
    S --> H[Space / Colab head]
    F --> B[浏览器音色控件 · Browser picker]
    G --> B
    B --> R[所选后端 FluidSynth · Configured render backend]
    H --> R
```

使用低于 100% 的量化强度时，和弦内的起音可能相差几毫秒。MuseScore 导入时若将相近的起音合并到同一时刻，导出器会在制谱副本中按 MIDI 恢复起音，逐声部补齐休止符，并回读音符数量、音高和起止位置。音符数量不符或偏移过大时会停止导出，原 MIDI 保持不变。

With partial quantization, chord notes can start a few milliseconds apart. When MuseScore groups nearby attacks, the exporter restores their timing on the notation copy, fills voice gaps with rests and checks note counts, pitches, starts and ends. A missing note or a large timing mismatch stops the export. The original MIDI stays intact.

## MIDI 声部、和弦与走带

- 新结果默认所有声部可见、可听；重新打开结果不继承上一结果的静音或独奏。S 可多选，两条贝斯可一起试听、一起导出；手动静音优先于独奏，退出独奏后恢复原静音设置。
- “全部声部合并导出 MIDI”导出当前完整编辑；“当前可听声部合并导出 MIDI”应用静音和多选独奏；“所有声部分别导出 MIDI（ZIP）”不受试听选择影响，每个乐器一个带编号、名称和 BPM 的文件。同一乐器按编辑器声部归组，不按文件中的空元数据轨生成多余 MIDI。
- 编辑器导出沿用 `midi_editor.export_edited_midi` 的音符、tempo、拍号、CC64、pitch bend 和其他事件校验。ZIP 完整校验后才替换目标文件，原 MIDI 保持不变；没有可听声部时明确提示，不生成空文件。
- 桌面 MIDI/立体声 WAV 下载在 Qt 动作边界处理异常：资源检查、保存对话框和写文件失败均记录完整调用栈并显示现有中英文错误提示，保留结果以便修正问题后重试。取消保存不写文件；导出失败不会通过 Qt 回调继续抛出异常。便携 App 和可执行 App 复用此组件；Space/Colab 的浏览器下载与独立 Web/API 的文件响应不经过 Qt 回调。
- 空格播放/暂停，Shift+空格或停止按钮停止并回到零点，同时重置进度条、播放头和水平视图；文本、数值输入和下拉框保留键盘原行为。快捷键仅作用于当前获得焦点的结果编辑器。
- 本地桌面和弦轨使用 **Tsumugi-Chords**。SheetSage2-Refined 提供节拍和调性，官方和弦模型及解码器从原音识别 62 种和弦性质、扩展音和转位低音。原音以原采样率、原声道解码为 PCM32，识别记录保留 Harte 标签与按调性拼写的谱面符号。保留原生边界，只在小节处分割显示，MuScriptor 开头补齐偏移同步到和弦。小节、和弦、音符共用参考 BPM 和拍号；工程变速不会导致三者漂移，编辑 MIDI 不会改写原音和弦。后台分析可取消并与转写共用 GPU 锁；失败显示原因、点击重试，不替换为 MIDI 估计或 Omnizart。
- 单独转换和弦 MIDI 时，SheetSage2 的帧内偏移可能让首拍或首个重拍落在音频起点前一帧以内。卷帘将这个标记显示在 0 秒。BPM 仍按原始拍间隔计算，缓存和导出和弦的起止时间保持不变。
- 点击和弦暂停整曲并通过当前 SoundFont 单独试听。取消、快速连续点击、停止和关闭编辑器会取消旧请求，防止较慢的旧试听覆盖新选择。
- FLAC 兼容处理：对 STREAMINFO 声明帧数的原生 FLAC，使用现有 libsndfile 无损读取整数样本，保持原采样率、声道、精度和完整时长，核对声明帧数及可用的样本 MD5，再送入官方前端。支持尾部 ID3v1 / APEv2 标签和前置 ID3v2（含页脚）的文件，不修改原文件。无损数据完整时，尾部标签不再被严格 FFmpeg 误当作坏音频帧；真正的坏帧、截断和校验不一致必须失败，不运行模型、不写成功缓存。MD5 全零表示文件未提供该可选校验，仍检查完整帧数；未声明帧数的 FLAC 和其他格式沿用严格 FFmpeg 解码。校验定义参照 [FLAC RFC 9639 §8.2](https://www.rfc-editor.org/rfc/rfc9639.html#section-8.2)，读取方式参照 [python-soundfile 文档](https://python-soundfile.readthedocs.io/en/latest/#soundfile.SoundFile)。
- 和弦栏上方的“和弦随曲播放”首次默认关闭，0～200% 独立音量默认 100%，并以固定应用名的用户级 INI 记住两项设置。关闭随播仍可点击试听；0% 静音两种试听，静音时点击和弦不会暂停歌曲。200% 提供实际音频增益，点击试听与随播采用相同的响度校准和音量标尺。控制条在窄窗口自动换行，支持键盘调整、中英文切换和明确的准备/失败/重试状态。
- `chord_audio` 从原始和弦区间和 MuScriptor 开头偏移生成一次完整 SoundFont 音轨，保留长和弦和转位，N/X 区间不发声；显示用小节分块不进入发声调度。`ChordMonitor` 在用户启用时后台准备音轨，用代次检查丢弃过期结果；静音/关闭随播取消未完成请求，换音色清除旧音轨，失败需要明确重试。已完成音轨在当前结果内复用，切换音量无需重新合成。
- 和弦 PCM 接入 `SynchronizedPcmPlayer`，与原音、MIDI 和声部混音共用帧坐标及一个音频输出。暂停、跳转、BPM、倍速和从中途播放因此统一生效。音量最多用 20 ms 平滑过渡；叠加时采用双声道联动的 10 ms 前视峰值保护（PCM 已在内存中，无需额外播放延迟），避免高音量硬削波。关闭和弦且过渡结束后，原音/MIDI 混音路径保持原始样本。此设置只控制监听，不更改识别和弦、转写 MIDI、编辑历史或任何导出。
- 和弦栏直接响应卷帘每一帧的横向位移与缩放，包含两次滚动条步进之间的小数像素位移；仅和弦、小节等内容变化使用延迟重算。持续播放不会推迟和弦绘制或阻止新的小节布局生效。
- 和弦按根音保持一致配色，名称使用紧凑音乐记法（如 `C♯m7`），原始模型标签保留在悬停详情中。当前片段高亮，悬停加亮边框；短片段不截断名称，而是用错开的完整标签与引线指向真实时间块，标签也可点击试听。N/X 使用中性色且不试听。标签避让只影响绘制，播放期间保留标签行高度，避免卷帘上下跳动。
- 桌面、Space 和 Colab 的音符在播放头所在时间区间高亮；暂停和跳转后仍显示当前位置，区间采用起点包含、终点不包含。静音/非独奏声部不显示播放高亮。悬停显示音高、MIDI 编号、声部、力度、起止时间和时长，不改变选择或音符数据。桌面在原缓存瓦片上叠加反馈，仅重绘进入/离开高亮的音符；浏览器用独立透明 Canvas 绘制可见音符反馈，复用现有编辑与播放流程。

| 交付面 | 多选独奏、可听组导出、批量 MIDI、快捷键 | 和弦轨 |
|---|---|---|
| PyQt 桌面 / 便携 App / 可执行 App | 同一 `MuscriptorResultWidget` | 原音 Tsumugi-Chords 识别与 SoundFont 试听 |
| Space / Colab | 同一 `muscriptor_result_runtime` 浏览器实现 | 本次按反馈限定本地窗口 |
| 独立 Web/API / Docker / 便携 Web | 结果与恢复项目都支持批量 MIDI ZIP；没有 MIDI 编辑器，不适用 MIDI 独奏或编辑器快捷键 | 没有钢琴卷帘，不适用 |

```mermaid
flowchart LR
    MIDI[模型 MIDI 与当前编辑音符] --> Editor[桌面 / Space / Colab 结果编辑器]
    Editor --> Mix[手动静音 + 多选独奏 → 试听与可听组导出]
    Editor --> Export[midi_editor 校验 → 合并 MIDI / 声部 ZIP]
    Export --> Download[桌面 Qt 下载动作 / Desktop Qt download action]
    Download --> Failure[失败记录调用栈 + 显示原因 + 保留结果以便重试 / Log failure, report cause and allow retry]
    Audio[原始音频] --> Lookup{缓存与原音和模型匹配且和弦区间完整？}
    Lookup -->|是| Native
    Lookup -->|否| Decode[FLAC 无损 PCM32 + 帧数 / MD5 校验<br/>FLAC lossless PCM32 + frame count / MD5 verification<br/>其他格式严格 FFmpeg / Strict FFmpeg for other formats]
    Decode --> Budget[和弦子进程按显卡容量设置显存上限]
    Budget --> Keys[SheetSage2-Refined 节拍和调性]
    Keys --> Worker[共用 GPU 锁内的 Tsumugi-Chords 识别与解码]
    Decode --> Worker
    Worker -->|成功并通过校验| Native[原音秒坐标和弦 + 固定模型身份缓存]
    Worker -->|启动或推理失败| Report[写入 .error.json 并以非零状态退出]
    Report --> Retry[主进程回收失败的子进程，显示原因并保留 MIDI，点击和弦栏可重试]
    Native --> Chords[时间偏移与小节显示 → 彩色和弦与完整避让标签]
    Native --> Roll[卷帘音符显示：原 MIDI / 叠加 / 高亮 / 仅看和弦]
    MIDI --> Roll
    Native --> Standalone[独立和弦 MIDI 按原始拍间隔计算 BPM，保留和弦时值]
    Standalone --> ChordGrid[试听页将起点前一帧内的首拍与重拍标记显示在 0 秒]
    Standalone -->|文件写入后试听加载失败| PreviewError[单独提示试听错误，保留导出文件]
    Native --> Monitor[原始区间 + 时间偏移 → 可取消 FluidSynth 音轨 → 响度校准]
    Controls[随播开关 / 0～200% 音量 / 偏好记忆] --> Monitor
    Monitor --> Clock[单一 PCM 时钟 + 原音 / MIDI → 平滑增益与峰值保护]
    Chords --> Audition[点击 → 暂停歌曲 → 同音量标尺单独试听]
    Controls --> Audition
    Editor --> View[逐帧位移与缩放 / Per-frame view motion]
    View --> Chords
    View --> Feedback[播放位置 / 悬停 → 音符反馈层与详情]
    Editor --> Feedback
    MIDI --> API[midi_exports → 保留源 tempo map 与事件 tick → Web/API ZIP]
```

## MIDI instruments, chords and transport

Desktop MIDI and stereo WAV downloads handle failures at the Qt action boundary. Asset checks, file dialogs and writes log full tracebacks and display the existing Chinese or English error message, leaving the result available for retry. Cancelling the dialog writes nothing; errors do not escape back into Qt. Portable desktop and executable App entries share this widget. Space/Colab browser downloads and standalone Web/API file responses do not use the Qt callback.

New results start with all instruments audible and visible. Solo is additive; manual mutes remain independent and take priority. Export all current notes, only the audible group, or all instruments as separate numbered MIDI files in one ZIP. Batch export ignores monitor selection and preserves the current project BPM and edits. Empty selections report an error instead of replacing a file.

With playhead following enabled, replay after the end returns the piano roll to the opening bar before playback starts. Seeking backward also moves the roll and chord lane to the selected time. Space plays/pauses; Shift+Space or Stop and rewind returns transport and horizontal view to zero. Text, numeric and select inputs retain normal keyboard behavior. Only the focused result editor receives transport shortcuts. Tsumugi-Chords reads native-rate PCM32 audio and uses SheetSage2-Refined for beats and keys. The lane displays the model's key-spelled symbols and retains the Harte labels, native boundaries, upper tensions and slash bass for audition. Bar splits affect display only; MuScriptor lead-in offsets and project tempo changes remain aligned. MIDI edits do not alter source-audio chords. Background inference shares the accelerator lock, supports cancellation and reports failures with click-to-retry; it never falls back to MIDI templates or Omnizart. Chord recognition remains a model prediction, not a guarantee of score accuracy.

On desktop, **Note display** above the piano roll switches between **Original MIDI**, **Overlay chords**, **Highlight chords** (dim the original notes) and **Chords only** (hide the original notes). These views share the playhead and preserve MIDI edits. Drag the height grip directly below the piano roll down to reveal more pitches, or up to shorten it. With the grip focused, the up and down arrow keys adjust the height. The outer page scrolls to reach the controls below. The beat ruler stays above the visible notes while browsing pitch rows or scrolling down a tall roll. The piano keyboard stays at the left edge during horizontal scrolling and follows the pitch rows vertically. During playback, keys light up for the current notes. Chord pitches appear in gold in the chord views. Pause, stop and the end of the song release the keys. Chord playback has its own switch. **Convert chords to MIDI…** on the setup tab writes the recognized voicings to a separate MIDI file and opens a dedicated result tab.

For standalone chord MIDI, SheetSage2 can place the first beat or downbeat up to one frame before the start of the audio. The piano roll displays that marker at zero. BPM still uses the original beat intervals, and the cached predictions and exported chord timings remain unchanged.

Space and Colab share the browser mixer/export/transport implementation. Chord display is desktop-only as requested. Standalone Web/API, Docker and portable Web offer instrument ZIP downloads for both jobs and restored project results, preserving the source tempo map and event ticks. They have no MIDI editor/solo state, so editor-specific shortcuts and audible-group exports do not apply. Those browser surfaces retain their existing SoundFont/FluidSynth dependencies. Only desktop chord analysis requires the additional pinned Tsumugi-Chords resources.

For native FLAC with a declared STREAMINFO frame count, the existing libsndfile decoder reads lossless integer samples at the original rate, channel count and precision, then verifies the full frame count and available sample MD5 before the official frontend runs. Trailing ID3v1 / APEv2 tags and leading ID3v2 tags, including footers, are supported without modifying the source. Complete samples no longer fail because strict FFmpeg interprets a trailing tag as an audio frame. Actual frame damage, truncation and checksum mismatches fail before model inference or success-cache publication. An all-zero MD5 denotes an omitted optional checksum; frame-count validation still applies. FLAC with an unknown declared length and other formats retain strict FFmpeg decoding. See [FLAC RFC 9639 §8.2](https://www.rfc-editor.org/rfc/rfc9639.html#section-8.2) and the [python-soundfile API](https://python-soundfile.readthedocs.io/en/latest/#soundfile.SoundFile).

Desktop chord controls provide **Chords follow song** (initially off) and **0–200% chord volume** (initially 100%), persisted in a user INI under a stable application name. Follow off still allows click auditions; 0% mutes both, and clicking while muted does not pause the song. 200% applies real audio gain, using the same loudness calibration and volume scale for accompaniment and click auditions. The controls wrap in narrow windows, support keyboard input and both locales, and report preparation failures with an explicit retry.

`chord_audio` renders native chord intervals and the MuScriptor lead-in offset into SoundFont PCM; visual bar splits never retrigger notes and N/X remains silent. `ChordMonitor` prepares audio on demand in a cancellable worker, rejects stale generations, caches the current result and invalidates it when the SoundFont changes. Muting or disabling follow cancels pending work. The PCM joins the existing `SynchronizedPcmPlayer` frame axis and single output, so pause, seek, project BPM and speed apply equally. Gain ramps take at most 20 ms. Stereo-linked 10 ms lookahead peak protection uses the already loaded PCM without adding transport latency. Once disabled and the ramp ends, the original/MIDI mix is sample-identical. Preferences affect monitoring only, not chord recognition, MIDI, edit history or exports. Portable and executable desktop Apps use these same modules; the browser/API delivery surfaces do not expose the desktop chord lane.

The chord lane repaints with each frame of horizontal motion or zoom, including fractional pixel movement between scrollbar steps. Only chord and bar content changes use a delayed rebuild. Continuous playback therefore neither delays chord drawing nor prevents a new bar layout from taking effect.

Chord colors remain stable by root. Compact notation such as `C♯m7` preserves the full model label in hover details. The current interval and hovered blocks receive separate highlights. Short intervals use full, staggered labels with leaders to their true timing; labels also support audition. N/X remain neutral and silent. Label placement never alters model boundaries, and reserved row height prevents vertical jumps while scrolling.

Desktop, Space and Colab highlight MIDI notes at the current playhead position, including after pause or seek, using half-open time intervals. Muted or excluded solo instruments do not receive playback highlights. Hover details show pitch, MIDI number, instrument, velocity, start, end and duration without modifying selection or note data. Desktop feedback overlays cached tiles and invalidates changed note regions; browsers use a separate transparent canvas over visible notes. Existing editing and playback controls retain their behavior.

## 使用音色库

桌面、Space 和 Colab 的 MIDI 结果页提供“音色库与乐器音色”。导入 `.sf2` 或 `.sf3` 文件，在“来源乐器”中逐项选择音色预设，再点击“应用音色”。选择下拉框本身不会改变试听。切回“默认音色库”并点击“应用音色”，可恢复默认声音。

应用后，主试听、独奏/静音、立体声对照、WAV 导出和分乐器 WAV 导出使用同一音色选择。WAV 保留现有两档规格：24-bit / 48 kHz 和 16-bit / 44.1 kHz。

独立 Web 的每个 MIDI 下载结果提供“音色试听”。应用音色后，可播放和下载 24-bit / 48 kHz WAV。API 接受两档音频规格。

- 单个音色库上限为 1 GiB。预设列表读取文件自身的名称、bank 和 program；编号显示为从 0 开始的 `bank:program`。
- 可导入多个库，并为当前结果选择一个活动库。各来源乐器可以选择活动库中的不同预设。
- 鼓轨选择 bank 128 的鼓组；旋律轨选择其他 bank 的旋律预设。缺少原乐器对应预设时，必须明确选择可用预设。
- 导入保留独立副本和 SHA-256 身份，渲染检查文件是否变化。无效文件、缺失预设和合成失败会报错。
- 自定义音色渲染不支持异步 Type 2 MIDI 或带 SysEx 音源控制的 MIDI，遇到这些情况会停止并说明原因。
- 桌面的导入库随当前结果保留；Space/Colab 随请求目录保留。独立 API 的音色库随对应任务保存和清理。

**音色库改变播放声音，不扩展 AI 模型的识别类别。** MIDI、MusicXML 和 PDF 保留转录/编辑后的原乐器编号，文件不嵌入用户音色库。MuScriptor 的官方模型及权重不作修改。

### 独立 API

以下接口使用已成功完成任务的 `job_id` 和 MIDI `artifact_id`。音色库 ID 仅在所属结果内有效。

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| GET | `/api/v1/jobs/{job_id}/soundfonts/{artifact_id}` | 返回来源乐器和已导入库的预设目录 |
| POST | `/api/v1/jobs/{job_id}/soundfonts/{artifact_id}` | multipart 上传 `file`，返回音色库 ID 和真实预设 |
| POST | `/api/v1/jobs/{job_id}/soundfonts/{artifact_id}/render` | 按以下 JSON 返回 WAV |

```json
{
  "preset": "pcm24_48000",
  "soundfont": {
    "id": "上传响应中的 SHA-256 ID",
    "assignments": [
      {"source_program": 0, "is_drum": false, "bank": 8, "program": 80}
    ]
  }
}
```

`preset` 也支持 `pcm16_44100`。`soundfont: null` 使用默认音色库。以上预设示例必须存在于实际导入的库中；服务端不会替换不存在的预设。

## 乐谱导出

功能对照 MuScriptor 官方 [`sheets.py`](https://github.com/muscriptor/muscriptor/blob/e34b397bf0584e67bfd81dc591c390e6dcb03350/muscriptor/utils/sheets.py)，使用 MuseScore 4 排版。

桌面结果页选择“下载 → 乐谱包（MusicXML / PDF）”；Space/Colab 点击同名按钮；独立 Web 点击 MIDI 结果旁的“生成乐谱”。ZIP 包含：

- `score.mid`：用于排版的 MIDI 副本；
- `score.musicxml`：可继续编辑的乐谱；
- `full_score.pdf`：总谱；
- 按乐器编号命名的 PDF 分谱；
- 通过弦数、音域、持续音及延音线校验的吉他/贝斯 `_tab.pdf` 指法谱；无法完整分配的声部保留全部五线谱，附 `TAB_README.txt` 与 `tablature_report.json` 标明原因及小节位置；
- `sheet_music_manifest.json`：源文件校验值、排版网格、音符数和 MuseScore 版本。

制谱仅重排导入 MIDI 时自动产生的分页和换行。对于单谱表钢琴，只有两个声部始终分处中央 C 两侧时才改用大谱表。和弦、休止和延音线随整个声部移动。声部跨区、已有多谱表或使用八度谱号时，保留原来的谱表分配。吉他和贝斯指法谱单独设置 TAB 谱号，五线谱分谱保持原谱号。

钢琴声部的 CC64 踏板值达到 64 时标记踩下，降到 64 以下时标记松开。只有能确定钢琴声部且有完整起止的动作才写成踏板线，同一状态的连续消息合并。松开落在末小节之后的静音区时，谱线在最后一条小节线结束。原始控制器数值仍保留在 `score.mid` 中。

乐谱包清单版本为 `3`。生成时核对分谱数量和 PDF 文件首尾标记，缺少分谱或 PDF 被截断时停止打包。升级后重新生成即可使用新排版，项目中已保存的旧文件仍可单独下载。

排版前仅量化私有 MIDI 副本。结果编辑器与独立 Web 使用当前网格，默认 `1/32`；量化强度、三连音和自动网格设置同步用于乐谱副本，HTTP 入口可传 `quantize_grid`、`quantize_strength`、`quantize_triplet`、`quantize_auto`，各组设置独立缓存。源 MIDI 不被覆盖。MuseScore 不可用、没有真实输出、分谱失败或任务取消时不会发布成功结果。速度图、无变速纠错、休止填补与空小节裁切的操作和架构见 [MIDI 时间轴与导出增强](midi-timing-export.md)。

乐谱是对当前 MIDI 的自动排版。它不保证修正模型识别错误，也不能保证所有自由节奏、复杂复调或指法选择都符合人工制谱要求；可在 MuseScore 中继续编辑 MusicXML。

排谱不会再次按自由演奏重估速度和起点。三连音按原时值显式分组，跨拍号及小节边界保留延音线；源速度图的全部事件写回 MusicXML。缓存版本随排版规则更新，避免旧谱复用。弦位分配不通过删音、移调或截断持续音来使多音和弦“可演奏”；报告中的冲突需要人工编配。

关闭时值简化后，共享层仍核对导入前后的乐器、音高、起点和结束时间，恢复上游截短的同音高重叠。独立声部保留延音，现有谱表的四个声部不足时增加谱表；不截断、删除或移动音符来容纳重叠。此步骤只修改排谱副本，不增加推理或排谱转换次数。

部分强度会保留偏离网格的演奏起点，排谱导入使用最高 1/1024 记谱分辨率；MusicXML 不保证任意 MIDI tick 的位级还原。ZIP 内的 `score.mid` 保留显式量化后的实际事件。源 MIDI 未声明拍号时，MuseScore 的 4/4 是排版默认值，不代表模型检测结果；需要时先纠正工程拍号再导出。

MuseScore 使用自己随包提供的 Qt 插件。启动时只为子进程清除父程序的 PyQt 插件／QML 搜索路径，并明确选择 Windows 的 `windows` 或 Linux 的 `offscreen`；主界面与系统环境不变。这样可避免 GUI 测试或打包运行时的 Qt 配置污染外部排谱进程。依据：[Qt 平台选择](https://doc.qt.io/qt-6/qpa.html)、[Qt 插件部署](https://doc.qt.io/qt-6/deployment-plugins.html)。

固定排谱运行时为官方 stable 通道 MuseScore Studio 4.7.6（261022093，源码 `96480d58445e3b24b230a3fe7d4725d639aa2eb3`）。4.7.4 与 4.7.5 的真实 Windows 验收均捕获退出访问冲突；4.7.5 中的 #34136 并未覆盖完整关闭竞态。本机转储的 `ChannelImpl<AudioOutputParams>`／`Asyncable` 类型与上游 [#34445](https://github.com/musescore/MuseScore/issues/34445) 一致。[#34781](https://github.com/musescore/MuseScore/pull/34781) 在关闭前取消延后的初始化订阅，并收到引擎清理应答后再停止线程。版本检查拒绝缺少修复的旧运行时，仍严格检查退出码，不重跑转换或停用音源。两平台大小、SHA-256、源码和许可证固定核验；Windows MSI 签名有效，Linux AppImage 与官方 zsync 相符。截至 2026-10-24，上游 GitHub 正式发行仍待批准，本项目不生产发版。

中途谱号变化按其独立时间位置写入，不作为音符切分点。因此部分强度保留的原演奏时差不会因谱号位置再次拆成无法表示的极短时值。

## English

The exporter reflows breaks created during MIDI import. A single-staff piano part switches to a grand staff only when two voices remain on opposite sides of middle C. Chords, rests and ties stay with their voice. Crossing voices, existing multi-staff parts and octave clefs keep the original staff assignment. Guitar and bass tablature gets a TAB clef on a separate copy.

For a uniquely matched piano part, CC64 values of 64 or greater start the pedal line. Values below 64 end it. Only paired gestures are marked. Repeated values on the same side of the threshold do not duplicate lines. Releases in omitted trailing silence end at the final barline. The original controller values remain in `score.mid`.

Manifest version `3` separates the new layout from earlier cached archives. The exporter checks the part count and PDF header and end markers before packaging. Regenerate a score to use the updated layout. Existing project downloads remain available.

Mid-note clef changes retain independent timing instead of splitting notes. Their positions therefore cannot turn partial-strength performance offsets into unnotatable fragments.

Import SF2/SF3 files in the MIDI result's **SoundFont and instrument sounds** panel. Select a preset for each source instrument and click **Apply sounds**. Selection alone does not render. Desktop, Space and Colab apply the selection to preview and WAV/stem exports. The standalone Web client provides a **SoundFont preview** action for each MIDI result, with playback and a 24-bit / 48 kHz WAV download. Its API also supports 16-bit / 44.1 kHz.

Each file is limited to 1 GiB. One imported library is active per result, with individual instrument assignments. Drum presets use bank 128. Missing presets, changed files, malformed banks and synthesis failures are explicit errors. Asynchronous Type 2 MIDI and SysEx sound-source control are unsupported for custom rendering. SoundFonts do not extend model recognition, alter the exported MIDI instruments, or become embedded in MIDI or sheet music.

**Sheet music (MusicXML / PDF)** exports a ZIP containing a MIDI engraving copy, MusicXML, full-score PDF, part PDFs, applicable guitar/bass tablature, and an integrity manifest. The implementation follows the official MuScriptor MuseScore workflow. Only a private copy is quantized for engraving; the original MIDI is preserved. Automatic engraving may still require human review for transcription accuracy, complex rhythm, voicing and fingering.

The current grid, strength, triplet and automatic-grid settings also apply to the engraving copy, with separate cache identities. HTTP job and project-result endpoints accept all four settings. See [MIDI timing and export enhancements](midi-timing-export.md) for adaptive maps, corrections that retain performance speed, gap filling, leading-bar trimming and the shared architecture.

Engraving does not re-estimate the existing performance grid. Explicit triplet groups retain timing, meter changes and barline ties; MusicXML receives every source tempo event. Versioned caches prevent reuse of older engraving. Tab checks string capacity, pitch range, sustained notes and ties. Parts without a complete assignment retain all standard notation and receive `TAB_README.txt` plus `tablature_report.json` with exact locations instead of conflicting Tab. No notes are removed, transposed or cut short to force playability; these passages need human arrangement.

With duration simplification disabled, the shared layer also matches instruments, pitches, starts and ends before restoring same-pitch overlaps shortened by the upstream importer. Independent voices preserve sustains; a new staff is added when the existing staves' four voices are occupied. Notes are not shortened, removed or shifted to fit. This affects only the engraving copy and adds no inference or engraving-conversion calls.

Partial strength retains performance offsets and uses the finest 1/1024 notation import resolution; MusicXML is not a bit-exact representation of arbitrary MIDI ticks. The ZIP's `score.mid` retains the explicitly quantized events. When the source declares no meter, MuseScore's 4/4 is an engraving default, not a detected result; correct the project meter before exporting when needed.

MuseScore uses its own bundled Qt plugins. Its child environment removes inherited PyQt plugin/QML search paths and selects `windows` on Windows or `offscreen` on Linux, without changing the parent or system environment. This prevents GUI-test/frozen-app Qt settings from contaminating the external renderer. See [Qt platform selection](https://doc.qt.io/qt-6/qpa.html) and [plugin deployment](https://doc.qt.io/qt-6/deployment-plugins.html).

For deployment, the same shared modules serve desktop, Space, Colab, standalone API, Docker and portable launchers. Existing FluidSynth and MuseScore runtime requirements remain in effect. Desktop chord analysis additionally requires the pinned Tsumugi-Chords resources; run `python download_tsumugi_model.py` or `python download_sota_models.py`. Full portable App builds include and verify these resources. Space/Colab and standalone Web/API/Docker do not expose the desktop chord lane or run its model; their existing shared exports and playback paths remain covered separately.

The engraving runtime pins official stable-channel MuseScore Studio 4.7.6 build 261022093 at source `96480d58445e3b24b230a3fe7d4725d639aa2eb3`. Windows acceptance caught native shutdown failures in both 4.7.4 and 4.7.5; #34136 did not cover the complete shutdown race. Types recovered from the local dump match upstream [#34445](https://github.com/musescore/MuseScore/issues/34445): `ChannelImpl<AudioOutputParams>` and `Asyncable`. [Fix #34781](https://github.com/musescore/MuseScore/pull/34781) disconnects delayed initialization before shutdown and waits for engine deinitialization acknowledgement before stopping its worker. Older runtimes are rejected; nonzero exits remain errors, without conversion retries or disabled audio. Sizes, SHA-256, source revision and license are fixed; Windows signing and Linux zsync identity are verified. As checked on 2026-10-24, upstream GitHub publication still awaited approval. This project is not being released to production.
