# Windows 便携版打包

目录式 `exe` 便携版随包提供 Python 环境，解压后即可启动。

Windows 分卷必须全部下载到同一个目录，并保留原始文件名。从 `.wim.001` 解压一次即可，解压工具会自动读取后续分卷；“只点第一卷解压”是正常步骤，不代表只使用了第一卷。不要逐卷分别解压，也不要只下载第一卷。7-Zip 26.02 是已验证工具；360 压缩等软件需要支持该分卷格式，并且解压过程不能出现缺卷、CRC 或数据错误。其不同版本是否恢复 WIM 硬链接尚未逐一验收，不能仅凭能启动就断言整包资源完整。

All Windows volumes belong in the same folder with their original filenames. Extract from `.wim.001` once; the extractor reads subsequent volumes automatically. Do not extract each volume separately or download only the first one. 7-Zip 26.02 is the verified extractor. Compatible tools such as 360 Compression must complete without missing-volume, CRC or data errors; their WIM hard-link restoration has not been verified across versions.

当前源码的伴奏模型为 Leap Instrumental。[第三方清单](../THIRD_PARTY_NOTICES.md) 已记录该固定权重及原始配置的独立 `OWNER_ACCEPTED` 分发决定；完整包仍须通过组件清单、资源身份与成品自检，产物验收状态以对应版本 Actions 结果为准。

## 一键打包

在已安装好开发环境、且模型已下载完成的构建机上执行。该命令一次生成桌面 App、Web 后端、Web 前端三个独立目录：

```powershell
powershell -ExecutionPolicy Bypass -File .\build_web_executables.ps1
```

Intel XPU 使用独立环境与入口：

```powershell
powershell -ExecutionPolicy Bypass -File .\build_portable_xpu.ps1
```

自定义 Python 或 `ffmpeg` 路径：

```powershell
powershell -ExecutionPolicy Bypass -File .\build_web_executables.ps1 `
  -PythonExe .\venv\Scripts\python.exe `
  -FfmpegDir C:\ffmpeg\bin
```

完整 XPU 包超过 20 GB。需要把构建临时目录和成品放到其他 NTFS 目录时：

```powershell
powershell -ExecutionPolicy Bypass -File .\build_portable_xpu.ps1 `
  -BuildRoot C:\MusicToMidi-XPU-build `
  -DistRoot C:\MusicToMidi-XPU-dist
```

XPU 构建默认对同卷的暂存资源使用 NTFS 硬链接，跨卷资源逐文件复制；暂存资源与成品资源都会进行身份校验。硬链接失败会停止构建，不会自动改为复制。

## 便携包内容

- Python 解释器与依赖库
- YourMT3+、MIROS、MuScriptor 的固定源码与权重，包括五种 YourMT3+ checkpoint 和 MuScriptor Small / Medium / Large
- Leap XE、Leap Instrumental 与 BS-RoFormer SW Fixed 分离模型
- TransKun V2 / V2 Aug、Aria-AMT 与 ByteDance Pedal 钢琴模型
- Beat This `final0` 节拍模型
- MuseScore General SoundFont、FluidSynth 与 MuseScore Studio 乐谱运行环境
- `ffmpeg.exe` 与 `ffprobe.exe`

完整 App 和 Web 后端包需要以上全部资源；缺少资源或身份校验失败时，构建会停止。Web 前端目录只提供浏览器界面，通过网络连接推理后端。

## 目标机器依赖

- CUDA 包需要兼容的 NVIDIA 显卡与驱动；驱动需在目标机器上单独安装
- Intel GPU 使用 XPU 包，并安装兼容的 Intel 显卡驱动；新增 Leap Instrumental 伴奏路线尚未完成 XPU 实机验收
- 不提供 Vulkan 运行环境

## 非 NVIDIA 显卡说明

- Windows Intel 使用独立的 PyTorch XPU + OpenVINO GPU 便携包；启动时检查 XPU FFT/STFT/BF16 与 OpenVINO `GPU.0` 运算。
- XPU 环境不兼容 IPEX、DirectML 或 CUDA ORT 混装；启动检查失败时停止。
- AMD/ROCm 当前缺少完整七模式所需的 GPU 运行环境，因此不在便携版支持范围内；启动检查失败时会停止。

## 发布目录

发布流程从 v1.10.0 完整包的同一条下载流中提取 MIROS 和 Beat This final0，并校验固定文件身份。源码安装和 Space 在上游暂时不可达时可从固定镜像获取相同权重，仍须通过原 SHA-256 校验。
Release builds stream MIROS and Beat This final0 from the v1.10.0 bundle and verify the pinned files. Source installations and Space can retrieve the identical checkpoint from a pinned mirror after a transient upstream failure. The original SHA-256 is required.

Linux 托管构建释放预装 Android SDK 的空间，并通过硬链接暂存模型。

Windows 托管构建使用工作盘上的 Hugging Face 缓存、关闭 pip 下载缓存，并在暂存同卷资源时使用 NTFS 硬链接。打包仍校验固定版本与 SHA-256。Windows 前后端在最终目录运行烟测，服务进程及实际监听进程退出后才压缩。

`release.yml` 是完整版本的编排入口。推送与工程版本一致的 `vX.Y.Z` 标签，或在同一标签提交手动运行，即可执行下列流程；全部验收通过后自动调用 `release-publish.yml` 公开版本。安装包、容器包使用同一源码 SHA；公开前校验每个平台的连续分卷和所有附件的 SHA-256。任一检查或上传失败都不会将草稿公开，也不会覆盖既有公开版本。

Hosted Linux builds reclaim the preinstalled Android SDK space and stage models using hard links.

On hosted Windows runners, Hugging Face downloads use the work volume, pip download caching is disabled, and same-volume staging uses NTFS hard links. The build verifies pinned revisions and SHA-256 hashes. Windows services are smoke-tested in their final directories and their listeners must exit before compression.

`release.yml` coordinates a complete version. Push a matching `vX.Y.Z` tag or run it manually at that exact tagged commit; after acceptance, it automatically calls `release-publish.yml` to publish. Portable and Docker packages share one source SHA; publication requires consecutive volumes and verified local/remote SHA-256 for every asset. Failed checks/uploads leave the draft unpublished and never overwrite an existing public version.

如果只有发布工具需要修复，可在修复后的分支运行 `release-publish.yml`，传入原标签 `tag` 和原 `release.yml` 运行 ID `artifact_run_id`。`tools/release_provenance.py` 要求原运行属于同一仓库、同一正式工作流、同一标签提交，所有源码、双平台安装包、容器及 Space 检查成功；外部未完成、取消或缺失验收的运行不能发布。只下载该运行三个未过期的不可变产物 ID，并由下载动作核验摘要，再逐文件核验原构建清单。发布工具可以来自修复提交，但安装包、镜像和发行说明仍来自已验收的原标签，不移动标签或重新构建。正常编排也执行同一套来源检查。

When only the publisher needs repair, run `release-publish.yml` from the repaired branch with the original `tag` and `artifact_run_id` from `release.yml`. `tools/release_provenance.py` requires the same repository, release workflow and tagged source commit, with all source, native Windows/Linux, container and Space gates successful. Other unfinished, cancelled or incompletely verified runs cannot publish. Downloads select exactly three nonexpired immutable artifact IDs and require digest validation, followed by per-file build-manifest checks. Publisher code may come from a repair commit; binaries, images and release notes retain the original verified tagged source without moving the tag or rebuilding. Normal orchestration performs the same provenance checks.

草稿查询使用认证后的分页 Release 列表精确匹配标签。[GitHub 的按标签接口](https://docs.github.com/en/rest/releases/releases#get-a-release-by-tag-name)只返回已公开版本，不能用于判断草稿是否存在。现有草稿附件必须与预期集合、大小、状态及摘要相符；所有附件确认完整后才公开。

Draft discovery matches the exact tag in authenticated, paginated release listings. GitHub's by-tag endpoint only returns published releases, so it cannot establish draft existence. Existing draft assets must match expected names, sizes, states and digests; publication occurs only after the complete remote asset set is verified.

Space 同步还必须确认 Hub 中的精确提交、运行状态 `RUNNING`、声明的 Gradio 版本及真实界面的组件和事件图。只等待官方定义的 `BUILDING`、`RUNNING_BUILDING`、`APP_STARTING`、`RUNNING_APP_STARTING` 四种中间状态；旧实例仍可访问时，也必须等待替换实例启动完成。构建错误、运行错误、未知状态、HTTP 错误或启动超时都会阻断发布；等待正在进行的构建不会重启服务或重装依赖。状态定义与 [HF 官方实现](https://github.com/huggingface/huggingface_hub/blob/main/src/huggingface_hub/_space_api.py) 和 [等待接口文档](https://huggingface.co/docs/huggingface_hub/v1.32.0/en/package_reference/hf_api#huggingface_hub.HfApi.wait_for_space) 对齐。

Space synchronization also verifies the exact Hub commit, `RUNNING` status, declared Gradio version and the live UI's component/event graph. Only the four official intermediate states (`BUILDING`, `RUNNING_BUILDING`, `APP_STARTING`, `RUNNING_APP_STARTING`) are awaited; an older live instance cannot satisfy replacement-app readiness. Build/runtime/HTTP errors, unknown states or a startup timeout block publication. Waiting for an in-flight build never restarts the service or reinstalls dependencies. State definitions match the official HF implementation and wait API linked above.

```mermaid
flowchart TD
    V[Tag / version / source SHA] --> S[Source and packaging contracts]
    V --> W[Windows GPU build and smoke checks]
    V --> L[Linux GPU build and smoke checks]
    S --> D[Docker build, public pull and distribution]
    S --> H[Space sync: await build/start, verify RUNNING and live UI]
    W --> H
    L --> H
    D --> H
    H --> P[release-publish: original source gates and immutable artifact IDs]
    F[Repaired publisher + original tag/run] --> P
    P --> A[Original-source notes, complete assets and SHA-256 verification]
    A --> U[Upload draft and verify remote assets]
    U --> R[Publish one Release]
```

发行附件仅包含完整包、轻量前端、Docker ZIP/tar.gz 和 `SHA256SUMS.txt`。内部构建清单用于 Actions 任务间校验，不上传 Release；测试报告、截图和日志也不作为发行附件。包内许可证、第三方声明、依赖清单和 FFmpeg 构建记录保留。

Public assets contain complete bundles, lightweight frontends, Docker ZIP/tar.gz and `SHA256SUMS.txt`. Internal build manifests are used between Actions jobs but excluded from Release assets, as are test reports, screenshots and logs. Packages retain licenses, third-party notices, dependency inventories and FFmpeg build records.

- 桌面 App 的完整目录为 `dist\MusicToMidi-App\`
- Web 版的两个完整目录为 `dist\MusicToMidi-WebBackend\` 与 `dist\MusicToMidi-WebFrontend\`
- XPU 对应目录为 `dist\MusicToMidi-XPU-App\` 与 `dist\MusicToMidi-XPU-WebBackend\`
- 每个程序都需要 EXE 和同目录 `_internal`；复制整个目录即可保留完整运行文件
- 首次运行时程序会优先读取 exe 邻近的 `models/` 和 `tools/ffmpeg/`
- 日志和运行时缓存优先写入 EXE 邻近的 `runtime/`；该目录不可写时改用用户目录


## Tsumugi-Chords 和弦识别资源

用 `python download_tsumugi_model.py` 单独准备和弦资源，或运行完整的 `download_sota_models.py`。Tsumugi-Chords 使用配套的 SheetSage2-Refined v0.5.0 权重提取节拍和调性。两个源码版本、和弦模型与解码表、编码器和四个预测头，以及上游许可均记录在 `resources/tsumugi-chords.json`。构建、暂存和运行时校验文件 SHA-256。桌面便携包的 `models/tsumugi-chords` 可离线使用，内部入口为 `--tsumugi-worker`。两套权重限非商业使用。

The desktop bundle verifies both upstream source trees, the chord model and decoder tables, and the beat/key encoder and heads against the same manifest at preparation, packaging and inference time. Source is MIT and weights are CC BY-NC 4.0. The worker uses the selected CUDA device and the shared inference lock. The upstream packages declare Torch 2.8 or later. This integration runs the pinned source directly on the project's desktop Torch 2.7.0 / cu128 baseline.
