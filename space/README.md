---
title: Music to MIDI
emoji: 🎵
colorFrom: blue
colorTo: purple
sdk: gradio
sdk_version: "6.17.3"
python_version: "3.12.12"
app_file: app.py
pinned: false
license: mit
suggested_hardware: zero-a10g
short_description: Dettato、MuScriptor 多乐器与四款钢琴模型，直接将音频转为 MIDI
models:
  - MuScriptor/muscriptor-small
  - MuScriptor/muscriptor-medium
  - MuScriptor/muscriptor-large
  - MuScriptor/assets
  - kobimusic/dettato
  - kobimusic/dettato-evidence
  - kobimusic/dettato-grouper
  - kobimusic/dettato-drums
datasets:
  - loubb/aria-midi
tags:
  - audio-to-midi
  - midi
  - music-transcription
  - ai-music
  - muscriptor
  - dettato
  - zerogpu
  - piano-transcription
---

# Music to MIDI

将 MP3、WAV、FLAC、OGG 或 M4A 音频转换为可编辑的 MIDI。支持 SMART、DETTATO、PIANO_TRANSKUN、PIANO_TRANSKUN_V2_AUG、PIANO_ARIA_AMT 和 PIANO_BYTEDANCE_PEDAL。

选择 Dettato、MuScriptor 或钢琴专用模式后，点击“开始转换”即可生成 MIDI。

> ZeroGPU 适合短片段试用。[Hugging Face ZeroGPU 文档](https://huggingface.co/docs/hub/main/en/spaces-zerogpu) 当前列出的配额是匿名用户每日 2 分钟、登录免费账户每日 5 分钟 GPU。最小转换请求经 `large` GPU 平台倍率折算后已经超过匿名额度，因此转换入口要求登录。应用在下载模型前估算用量，超过登录免费账户 300 GPU 秒窗口的任务会被拒绝；Colab、桌面版或专用 GPU 更适合长音频。准入估算不包含账户剩余额度和实时排队情况。

以下阈值用于准入估算，实际用时取决于设备和输入。请选择至少能检测到 8 个节拍的片段。两种 TransKun 模式在 ZeroGPU 工作进程内直接运行。

单次转换与项目批处理都会在申请 GPU 前检查节拍模型、试听音色库和所选模型。ZeroGPU 启动时会提前下载并校验 ByteDance 钢琴权重，避免首次请求在下载过程中超时。上游暂时不可用时，其他模式仍可启动，下一次选择 ByteDance 时会重试。

| ZeroGPU 任务 | 准入音频长度上限 |
|---|---:|
| `SMART` + MuScriptor Large | ≤ 5 秒 |
| `SMART` + MuScriptor Medium | ≤ 8 秒 |
| `SMART` + MuScriptor Small | ≤ 10 秒 |
| `DETTATO` | ≤ 20 秒 |
| 任一钢琴专用直接转写 | ≤ 10 秒 |

项目批处理按每首音频检查准入条件。通过长度检查后仍可能遇到账户额度不足。节拍稀疏或只截取了起音的片段可能无法转写出完整音符。请选择有清晰节拍与完整乐句的片段，已知乐器时可在 MuScriptor 中明确指定。

## MuScriptor gated 授权

MuScriptor [Small](https://huggingface.co/MuScriptor/muscriptor-small)、[Medium](https://huggingface.co/MuScriptor/muscriptor-medium)、[Large](https://huggingface.co/MuScriptor/muscriptor-large) 是三个独立的 gated 仓库，不能匿名全自动下载。有效部署条件包括：同一个 Hugging Face 账户已逐项接受条款，并在网页中取得三个仓库各自的读取权限。仅登录 CLI、复制 Space 或同步源码都不会取得这些网页授权。

获批后的凭据位置是 Space `Settings -> Variables and secrets` 中的私有 secret `HF_TOKEN`。公开 variable、仓库和日志都不是受支持的 token 存放位置，并会造成凭据暴露。访客使用部署者已授权的运行实例时不会看到该 secret；复制或重新部署 Space 时，新的部署环境对应新的账户授权和 `HF_TOKEN`。缺少任一授权时，对应 MuScriptor 路线会明确失败，不会改用其它模型。

建议为运行实例单独配置仅能读取所需模型的细粒度令牌。更新 secret 后，等待服务重启，再逐档验证模型能否加载。构建使用校验过的 `aria-amt==0.0.1+mtm.1` 和 `muscriptor==0.4.0+mtm.1` 兼容包，保留原始推理代码。

## 本 Space 使用的模型、固定来源与许可

Hugging Face 卡片顶部的 `models` / `datasets` 元数据列出这个 Space 读取的 Hub 仓库。顶部 `license: mit` **只表示本 Space 自有应用代码使用 MIT**；第三方源码、checkpoint、SoundFont 和数据集仍按各自许可使用。

| 功能 | 实际来源与固定版本 | 在本 Space 中的用途 | 许可/使用边界 |
|---|---|---|---|
| Dettato | [KobiMusic 2.0.1](https://pypi.org/project/dettato/2.0.1/) 与上方四个 `kobimusic` 仓库的固定权重 | 转写、修正、乐器分组、鼓点识别。原始采样率低于 40 kHz 时跳过鼓点 | Apache-2.0，随包保留 LICENSE 和 NOTICE |
| MuScriptor Large / Medium / Small | [`MuScriptor/muscriptor-large`](https://huggingface.co/MuScriptor/muscriptor-large)、[`muscriptor-medium`](https://huggingface.co/MuScriptor/muscriptor-medium)、[`muscriptor-small`](https://huggingface.co/MuScriptor/muscriptor-small) 的固定 revision；推理源码固定为官方 [`v0.4.0`](https://github.com/muscriptor/muscriptor/tree/8a1ef88672cc23c26619adaff37ec48d82c0b906) | `SMART` 多乐器转写；使用官方 5 秒窗口与 prelude forcing；Beat This 网格驱动 onset 校正、tempo 和小节相位，tempo 复制到每个音符轨；空选时自动识别，非空选择成为生成约束 | 三个权重仓库均 gated、CC BY-NC 4.0；逐项网页授权和具备读取权限的 `HF_TOKEN` 是运行条件。授权、节拍信息或运行时身份校验失败时任务终止 |
| MuScriptor 播放资源 | [`MuScriptor/assets`](https://huggingface.co/MuScriptor/assets/tree/7755beb2da7cb1d3c663ff4a9ad0d0e99437f78f)；FluidSynth `2.5.6` | 把 MIDI 及其乐器声部合成为可试听预览 | 资源仓库声明 MIT；FluidSynth 为 LGPL-2.1-or-later。FluidSynth 合成失败时返回错误 |
| TransKun V2 / V2 Aug | [`Yujia-Yan/Transkun`](https://github.com/Yujia-Yan/Transkun)；`transkun==2.0.1` 与官方 V2 Aug 文件 | 两条独立钢琴路线 | 包内 V2 资源随 MIT 包发布；V2 Aug 按官方项目发布记录单独固定，两条路线分别加载各自 checkpoint |
| Aria-AMT | [`EleutherAI/aria-amt`](https://github.com/EleutherAI/aria-amt/tree/a1ab73fc901d1759ec3bc173c146b3c6a3040261)；[`loubb/aria-midi`](https://huggingface.co/datasets/loubb/aria-midi/tree/8cc4cf5c83b47f2689ac256a947b2a57c17a4c8b) | 钢琴专用转写 | 源码 Apache-2.0；checkpoint 为 CC BY-NC-SA 4.0，保持非商用和原许可 |
| ByteDance Pedal | [`piano-transcription-inference==0.0.6`](https://pypi.org/project/piano-transcription-inference/0.0.6/)；[官方 checkpoint](https://doi.org/10.5281/zenodo.4034264) | 保留 sustain pedal `CC64` 的钢琴转写 | 运行包 MIT；checkpoint CC BY 4.0 |

完整归属、文件身份与撤销联系人记录见 [`THIRD_PARTY_NOTICES.md`](https://github.com/mason369/music-to-midi/blob/master/THIRD_PARTY_NOTICES.md)。访问本 Space 不会向访客分发部署者的 `HF_TOKEN`；复制 Space 后的独立部署使用复制者自己的 gated 模型授权和 secret。

## 当前能力

完整混音默认使用 MuScriptor Large，可选 Medium 或 Small。乐器列表留空时自动识别，手动选择会限制输出乐器。钢琴独奏可以直接选择下表中的四款专用模型。

桌面、独立 Web、Space 和 Colab 共用六种模式。独立 Web 的 `POST /api/v1/jobs` 接收音频。CLI 和 `POST /api/v1/manual-jobs` 也可以直接转写独立录音。

```mermaid
flowchart LR
    A[原始音频] --> B[Beat This final0 节拍分析]
    B --> C{处理模式}
    C -->|多乐器| D[MuScriptor]
    C -->|钢琴| E[TransKun / V2 Aug / Aria-AMT / ByteDance Pedal]
    D --> F[MIDI]
    E --> F
    F --> G[编辑与试听]
    F --> H[MIDI / WAV / 乐谱]
    A --> I[Tsumugi-Chords 和弦识别]
    I --> G
```

## MuScriptor Large 公开评价

MuScriptor instrument conditions are empty by default for official automatic detection. Importing audio never infers conditions from filenames. Select only instruments known to be present: selections condition generation and exclude other instrument tokens. Selecting all is not automatic detection; explicit and saved selections, event checks and final MIDI checks remain effective. See the [conditioning findings and limits](https://github.com/mason369/music-to-midi/blob/master/docs/muscriptor-model.md#2026-10-12-条件生成复核).

共享核心的时间轴日志现记录官方 writer 实际采用的 onset 校正、小节偏移及净时间偏移；写出前保持待计算，不再误报禁用或零偏移。此次修正不改变 MIDI 字节或增加推理次数，详见[时间轴核验](https://github.com/mason369/music-to-midi/blob/master/docs/muscriptor-model.md#2026-10-12-时间轴日志修正与发布前核验)。

The shared core logs the onset correction, bar offset and net shift actually used by the official writer. Timing remains pending until writing completes; MIDI bytes and inference counts are unchanged. See the [timing verification](https://github.com/mason369/music-to-midi/blob/master/docs/muscriptor-model.md#2026-10-12-时间轴日志修正与发布前核验).

[官方模型卡](https://huggingface.co/MuScriptor/muscriptor-large) 记录了 MuScriptor Large 在 372 首 D_Test 音乐上的评测。

Mirelo Studio 另有一个“使用更多数据训练”的私有版本；截至 2026-08-08 没有公开权重、revision 或同协议分数。本 Space 使用可固定和校验的公开 Large / Medium / Small 权重。完整分数与后续候选见仓库的 [`docs/muscriptor-model.md`](https://github.com/mason369/music-to-midi/blob/master/docs/muscriptor-model.md)。

MuScriptor Small / Medium / Large 是三个独立选项。所选档位失败、未授权或额度不足时任务终止。Small 与 Medium 的质量、速度、显存和首段延迟以部署 GPU 上的分别测试为准，参数量不能代替实测结果。

## 输出

转写完成后，可在结果工作台试听、编辑音符、下载 MIDI 和生成乐谱。

## 输出文件生命周期

- 转换失败时立即删除该请求的输出目录。
- 成功结果默认在 24 小时后进入过期清理。Space 实例正常退出时删除本实例目录，Gradio 文件缓存也配置为相同清理周期。

## 使用方法

1. 上传一个音频文件并选择模式。
2. 对 `SMART`、`DETTATO` 或任一钢琴模式，点击“开始转换”并下载单个 MIDI。

## 技术栈

| 层 | 版本或组件 |
|----|------------|
| Space 运行时 | Python 3.12.12、Torch 2.8.0、torchaudio 2.8.0、torchvision 0.23.0、NumPy `>=2,<2.5` |
| ZeroGPU / Web | `spaces>=0.51.3,<1`（具体版本由 Space 平台安装）、Gradio 6.17.3、Pydantic 2.12.5 |
| 转写引擎 | MuScriptor、Dettato 2.0.1、TransKun、TransKun V2 Aug、Aria-AMT、ByteDance Pedal |
| 节拍检测 | Beat This `final0`；所有模式使用同一固定 checkpoint |


Space 源码同步不改变权重的访问要求和使用许可。


## 链接

- [GitHub 仓库](https://github.com/mason369/music-to-midi)
- [桌面版](https://github.com/mason369/music-to-midi/releases)
- [第三方代码与许可证声明](https://github.com/mason369/music-to-midi/blob/master/THIRD_PARTY_NOTICES.md)
