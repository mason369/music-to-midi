# Windows 与 Linux 便携版打包

目录式 `exe` 便携版随包提供 Python 环境，解压后即可启动。

Windows 分卷必须全部下载到同一个目录，并保留原始文件名。从 `.wim.001` 解压一次即可，解压工具会自动读取后续分卷；“只点第一卷解压”是正常步骤，不代表只使用了第一卷。不要逐卷分别解压，也不要只下载第一卷。7-Zip 26.02 是已验证工具；360 压缩等软件需要支持该分卷格式，并且解压过程不能出现缺卷、CRC 或数据错误。其不同版本是否恢复 WIM 硬链接尚未逐一验收，不能仅凭能启动就断言整包资源完整。

All Windows volumes belong in the same folder with their original filenames. Extract from `.wim.001` once; the extractor reads subsequent volumes automatically. Do not extract each volume separately or download only the first one. 7-Zip 26.02 is the verified extractor. Compatible tools such as 360 Compression must complete without missing-volume, CRC or data errors; their WIM hard-link restoration has not been verified across versions.

当前打包范围包含 MuScriptor 三档、Dettato、四种钢琴模型及其公共资源。构建时核对[第三方清单](../THIRD_PARTY_NOTICES.md)。

## 离线增量升级

从 v1.11.0 升到 v1.12.0 起，Windows、Linux NVIDIA 便携版每次发版都提供从上一正式版本升级的包。文件名中的 `Update-起始版本-to-目标版本` 必须与实际版本一致。跨多个版本可逐版升级，也可将最新完整包解压到新目录。源码、XPU、Docker、Colab 和 Space 使用各自的安装或部署流程。

1. 保存项目、备份原音，关闭桌面端、CLI、WebBackend 和 WebFrontend。仍需使用旧模式时先单独保留旧程序。
2. 在 [Releases](https://github.com/mason369/music-to-midi/releases) 下载对应系统的 Update 压缩包和 `SHA256SUMS.txt`。Windows 使用 `Get-FileHash -Algorithm SHA256 文件名`，Linux 使用 `sha256sum 文件名`，逐个比对。若升级包也分卷，先下载同版全部分卷。Windows 用 7-Zip 合并 `.zip.001` 开始的分卷后解压 ZIP，Linux 将匹配的 `.tar.gz.0*` 依序合并再解压。
3. 完整解压升级文件夹，保留原便携目录名和升级文件夹内的所有文件。无需安装 Python。目录结构以 Windows 为例。

```text
D:\Midi\
  MusicToMidi-Windows-GPU-App\
  MusicToMidi-Windows-GPU-WebBackend\
  MusicToMidi-Windows-WebFrontend\
  MusicToMidi-Windows-GPU-Update-v1.11.0-to-v1.12.0\
    Update.cmd
    PortableUpdate.exe
    payload.zip
```

4. Windows 双击 `Update.cmd`。Linux 用 `tar -xzf` 解压后，在升级文件夹内运行 `bash Update.sh`。核对路径和版本后输入 Y。只更新这台电脑上已有的目录。若桌面端和服务端分开部署，每台电脑各执行一次。不要单独解开 `payload.zip`。
5. 看到升级完成后再启动应用。核对版本和项目，随后可移走下载的升级文件夹。若恢复中断，保留原位置和 `.MusicToMidi-update`，先解决屏幕提示的问题，再运行同一包。临时日志路径在窗口首尾显示。

在终端追加 `--check` 只校验文件并试写暂存区，追加 `--root "D:\Midi"` 可指定便携目录所在位置。示例为 `.\Update.cmd --check --root "D:\Midi"`。预检不替换原文件，安装时仍可能出现新的占用或权限变化。

| 提示 | 处理方法 |
| --- | --- |
| 原文件缺失、校验不符、出现同名文件 | 检查起始版本和安装目录。先将自己放入的同名文件移到安全位置。若原程序已修改，保留现有目录，在新位置解压完整包。 |
| 正在运行或拒绝访问 | 关闭提示中的进程，检查原目录和临时目录的读写与执行权限。检查安全软件的拦截记录。避免将程序放在系统保护目录或只读共享盘。 |
| 空间不足、无法创建链接 | 在安装盘腾出提示的空间，选择可写的本地 NTFS 或 Linux 文件系统。Linux 启动失败时检查挂载选项及 `TMPDIR` 是否允许执行。 |
| 发现未完成的升级 | 不要手动清除备份，也不要覆盖另一版。排除故障后重新运行原升级包。遇到备份校验错误时先保留整个现场和日志。 |

## Offline updates

Starting with v1.11.0 → v1.12.0, each NVIDIA portable release includes a Windows and a Linux upgrade from the preceding stable version. Back up recordings and projects, close the app, CLI and web services, and verify the matching Update archive against `SHA256SUMS.txt`. Join numbered parts in order before extraction. Keep the original folder names. Extract the whole update directory beside the installed roles as shown above. Leave `payload.zip` intact.

Run `.\Update.cmd --lang en_US` on Windows or `bash Update.sh --lang en_US` on Linux from inside the update folder. Confirm the path and type Y. Each host updates only the roles present. Use `--root "/path/to/parent"` for another location or `--check` to validate and stage without replacing files. A dry run cannot predict subsequent changes to permissions or locks.

For permission or sharing errors, close the named processes and check write and execute access to the application and temporary directories, including Linux `noexec` mounts. Use local NTFS or a Linux filesystem with hard links and enough free space. For an interrupted update, keep `.MusicToMidi-update` and restart the same package after correcting the error. The console shows the temporary log location. If the original installation was modified or the base version differs, keep it and extract a full release into a new folder.

## Linux v1.12.0 试听修复

在 Debian 13 等使用较新 glibc 的系统上，v1.12.0 随包的 FluidSynth 可能无法启动。若转写能生成 MIDI，但试听或音色导出报错，请在安装或升级完成后按以下步骤处理。只部署 WebFrontend 的机器无需处理。

1. 关闭桌面、命令行和 Web 服务。[下载脚本](https://raw.githubusercontent.com/mason369/music-to-midi/master/tools/fix_linux_audio_v112.sh)，保存到 `MusicToMidi-Linux-GPU-App` 或 `MusicToMidi-Linux-GPU-WebBackend` 的上级目录。离线机器可从其他电脑复制脚本。
2. 在该目录打开终端，先核对脚本，再预检。确认目录和文件数量后输入 Y。请使用安装目录的所有者账号。

```bash
echo '196904db7a7bf5aa17c2d66b51cfd506176fac0c6b7f08b765ef16732ab2d15a  fix_linux_audio_v112.sh' | sha256sum -c - &&
bash fix_linux_audio_v112.sh --check &&
bash fix_linux_audio_v112.sh
```

3. 脚本核验程序版本、文件摘要和写入权限，将随包的 `libc.so.6`、`libm.so.6`、`libpthread.so.0` 改名保留在原目录，随后检查 FluidSynth 能否启动。系统文件不会改动。看到成功提示后重新打开程序。

也可用 `--root "/路径/便携版"` 指定上级目录。若中断，关闭运行中的程序后重跑。保留 `.mtm-v112` 文件。用 `bash fix_linux_audio_v112.sh --restore` 可恢复原始文件名。如需重跑原始 v1.11.0 → v1.12.0 升级包，先恢复文件名。下一次升级会识别两种文件名。

## Linux v1.12.0 playback fix

On Debian 13 and other systems with newer glibc, FluidSynth may fail to start even after transcription succeeds. Close the app, CLI and servers. [Save the script](https://raw.githubusercontent.com/mason369/music-to-midi/master/tools/fix_linux_audio_v112.sh) beside the App or WebBackend directory after installing or updating. Run the commands above as the owner of the installation and enter Y to confirm. A frontend-only installation needs no changes.

The script checks the version, hashes and permissions, renames three bundled glibc files and verifies FluidSynth startup. It leaves system libraries untouched. Use `--root "/path/to/portable"` for another installation. If interrupted, rerun it. Keep the `.mtm-v112` files. Use `--restore` before rerunning the original v1.11.0 → v1.12.0 updater. The next update accepts both layouts.

## v1.12.0 发布前检查

1. 确认 `pyproject.toml`、`src/__init__.py`、标签、[中英文发行说明](releases/v1.12.0.md)与构建源码一致。核对 25 项第三方组件、SBOM 和 FFmpeg 构建审计。逐项记录本次构建结果。
2. 正式 Windows 与 Linux GPU 分卷面向 NVIDIA。Windows Intel XPU 使用独立的 `venv-xpu`。在无 Intel GPU 的主机上可以检查安装、DLL、打包、启动和无设备报错，推理验收仍需真实硬件。
3. 在空目录中按 `SHA256SUMS.txt` 核对同版全部分卷。Windows 从第一卷解压，Linux 按发行说明顺序合并解压。确认 App 和 WebBackend 可找到 `_internal` 下的模型与运行库，单独启动 WebFrontend 并连接该后端。
4. 禁用外网后用自有录音检查三档 MuScriptor、Dettato 与四种钢琴转写，回读 MIDI，验证试听、项目恢复和乐谱导出。另在桌面检查原音和弦识别。分开记录各设备和各平台的结果。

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
- MuScriptor Large / Medium / Small 的固定源码与权重
- Dettato 2.0.1 及其四组模型配置和权重
- TransKun V2 / V2 Aug、Aria-AMT 与 ByteDance Pedal 钢琴模型
- Beat This `final0` 节拍模型
- 桌面和弦识别使用 Tsumugi-Chords 与 SheetSage2-Refined 的固定资源
- MuseScore General SoundFont、FluidSynth 与 MuseScore Studio 乐谱运行环境
- `ffmpeg.exe` 与 `ffprobe.exe`

完整 App 和 Web 后端包需要以上全部资源；缺少资源或身份校验失败时，构建会停止。Web 前端目录只提供浏览器界面，通过网络连接推理后端。

## 目标机器依赖

- CUDA 包需要兼容的 NVIDIA 显卡与驱动；驱动需在目标机器上单独安装
- Intel GPU 使用 XPU 包，安装兼容的 Intel 显卡驱动。
- 不提供 Vulkan 运行环境

## 非 NVIDIA 显卡说明

- Windows Intel 使用独立的 PyTorch XPU 运行环境，启动时验证矩阵、FFT/STFT 和 BF16 运算。
- AMD/ROCm 当前缺少完整六模式所需的 GPU 运行环境，因此不在便携版支持范围内；启动检查失败时会停止。

## 发布目录

构建时校验 Beat This final0、MuScriptor、Dettato 及钢琴模型身份，缺少必需资源会中止打包。

Windows CUDA、Windows Intel XPU 和 Linux 使用相同的 Dettato 暂存流程。可通过 `DETTATO_WEIGHTS` 指定源目录。缺失或损坏时，在打包前运行 `python download_dettato_model.py`。打包脚本只暂存四份配置和四份权重，使用 `MUSIC_TO_MIDI_BUNDLE_DETTATO_DIR` 将该目录传给 PyInstaller。暂存目录校验失败时构建停止。Web 前端通过后端获取可用路线，本身不携带权重。

Windows CUDA, Windows Intel XPU and Linux builds stage the same four Dettato configurations and four checkpoints. Set `DETTATO_WEIGHTS` to select a local source and run `python download_dettato_model.py` before building to repair missing or corrupt files. PyInstaller reads the verified staging directory from `MUSIC_TO_MIDI_BUNDLE_DETTATO_DIR`. A failed check stops the build. The Web frontend gets its available routes from the backend.

Linux 托管构建释放预装 Android SDK 的空间，并通过硬链接暂存模型。

Linux 便携包将 MuseScore 的 AppImage 内容保留在 `resources/musescore`，避免更新器的私有库覆盖 Qt 所用的 Brotli。打包时将 4.7.6 手册中指向上游构建机的别名改为同目录的相对链接，检查每条链接的最终目标是否随包发出。启动 MuseScore 时仅对子进程恢复打包程序启动前的动态库搜索路径。打包后验证桌面启动、转写、试听和 PDF 导出。

在精简的 Debian 或 Ubuntu 主机上，安装 `libegl1` 和 `fonts-wqy-microhei` 后再导出乐谱。前者供 MuseScore 启动，后者让 PDF 能显示和检索中文轨名。

Windows 托管构建使用工作盘上的 Hugging Face 缓存、关闭 pip 下载缓存，并在暂存同卷资源时使用 NTFS 硬链接。打包仍校验固定版本与 SHA-256。Windows 前后端在最终目录运行烟测，服务进程及实际监听进程退出后才压缩。

`release.yml` 是完整版本的编排入口。推送与工程版本一致的 `vX.Y.Z` 标签，或在同一标签提交手动运行，即可执行下列流程；全部验收通过后自动调用 `release-publish.yml` 公开版本。安装包、容器包使用同一源码 SHA；公开前校验每个平台的连续分卷和所有附件的 SHA-256。任一检查或上传失败都不会将草稿公开，也不会覆盖既有公开版本。

Hosted Linux builds reclaim the preinstalled Android SDK space and stage models using hard links.

Linux builds keep the MuseScore AppImage contents in `resources/musescore` so the updater's private libraries cannot override Qt's Brotli libraries. Packaging makes the 4.7.6 manual alias relative to its directory and verifies that every link resolves to a bundled file. Only the MuseScore subprocess restores the library search path from before PyInstaller startup. Verify desktop startup, transcription, playback and PDF export after packaging.

On minimal Debian or Ubuntu hosts, install `libegl1` for MuseScore startup and `fonts-wqy-microhei` for readable, searchable Chinese track names in PDFs.

On hosted Windows runners, Hugging Face downloads use the work volume, pip download caching is disabled, and same-volume staging uses NTFS hard links. The build verifies pinned revisions and SHA-256 hashes. Windows services are smoke-tested in their final directories and their listeners must exit before compression.

`release.yml` coordinates a complete version. Push a matching `vX.Y.Z` tag or run it manually at that exact tagged commit; after acceptance, it automatically calls `release-publish.yml` to publish. Portable and Docker packages share one source SHA; publication requires consecutive volumes and verified local/remote SHA-256 for every asset. Failed checks/uploads leave the draft unpublished and never overwrite an existing public version.

如果只有发布工具需要修复，可在修复后的分支运行 `release-publish.yml`，传入原标签 `tag` 和原 `release.yml` 运行 ID `artifact_run_id`。`tools/release_provenance.py` 要求原运行属于同一仓库、同一正式工作流、同一标签提交，所有源码、双平台安装包、容器及 Space 检查成功；外部未完成、取消或缺失验收的运行不能发布。只下载该运行三个未过期的不可变产物 ID，并由下载动作核验摘要，再逐文件核验原构建清单。发布工具可以来自修复提交，但安装包、镜像和发行说明仍来自已验收的原标签，不移动标签或重新构建。正常编排也执行同一套来源检查。

When only the publisher needs repair, run `release-publish.yml` from the repaired branch with the original `tag` and `artifact_run_id` from `release.yml`. `tools/release_provenance.py` requires the same repository, release workflow and tagged source commit, with all source, native Windows/Linux, container and Space gates successful. Other unfinished, cancelled or incompletely verified runs cannot publish. Downloads select exactly three nonexpired immutable artifact IDs and require digest validation, followed by per-file build-manifest checks. Publisher code may come from a repair commit; binaries, images and release notes retain the original verified tagged source without moving the tag or rebuilding. Normal orchestration performs the same provenance checks.

草稿查询使用认证后的分页 Release 列表精确匹配标签。[GitHub 的按标签接口](https://docs.github.com/en/rest/releases/releases#get-a-release-by-tag-name)只返回已公开版本，不能用于判断草稿是否存在。现有草稿附件必须与预期集合、大小、状态及摘要相符，所有附件确认完整后才公开。

重跑发布时，GitHub 可能暂时只列出部分已通过的构建。当前工作流会等到一次查询列出所有验收结果。创建草稿、上传和公开后，若列表暂未更新，每个阶段最多额外等待 60 秒。只重复查询。权限错误、任务失败、重复记录或校验不符会立即停止。修复后仍可使用上面的原产物发布流程。

When GitHub takes time to list previous jobs during a rerun, the publisher requires all checks in one response across all pages. After creating a draft, uploading files or publishing, it allows up to 60 seconds of extra waiting per stage for listings to update. It repeats reads only. Permission errors, failed checks, duplicates and mismatches stop publication immediately.

Draft discovery matches the exact tag in authenticated, paginated release listings. GitHub's by-tag endpoint only returns published releases, so it cannot establish draft existence. Existing draft assets must match expected names, sizes, states and digests; publication occurs only after the complete remote asset set is verified.

Space 同步还必须确认 Hub 中的精确提交、运行状态 `RUNNING`、声明的 Gradio 版本及真实界面的组件和事件图。只等待官方定义的 `BUILDING`、`RUNNING_BUILDING`、`APP_STARTING`、`RUNNING_APP_STARTING` 四种中间状态；旧实例仍可访问时，也必须等待替换实例启动完成。构建错误、运行错误、未知状态、HTTP 错误或启动超时都会阻断发布；等待正在进行的构建不会重启服务或重装依赖。状态定义与 [HF 官方实现](https://github.com/huggingface/huggingface_hub/blob/main/src/huggingface_hub/_space_api.py) 和 [等待接口文档](https://huggingface.co/docs/huggingface_hub/v1.32.0/en/package_reference/hf_api#huggingface_hub.HfApi.wait_for_space) 对齐。

Space synchronization also verifies the exact Hub commit, `RUNNING` status, declared Gradio version and the live UI's component/event graph. Only the four official intermediate states (`BUILDING`, `RUNNING_BUILDING`, `APP_STARTING`, `RUNNING_APP_STARTING`) are awaited; an older live instance cannot satisfy replacement-app readiness. Build/runtime/HTTP errors, unknown states or a startup timeout block publication. Waiting for an in-flight build never restarts the service or reinstalls dependencies. State definitions match the official HF implementation and wait API linked above.

```mermaid
flowchart TD
    V[Tag / version / source SHA] --> S[Source, release notes and packaging contracts]
    V --> G[Third-party notices and license gate]
    X[Local Windows XPU build] --> Y[DLL and startup checks, then Intel hardware acceptance]
    G --> W
    G --> L
    V --> W[Windows GPU build and smoke checks]
    V --> L[Linux GPU build and smoke checks]
    S --> D[Docker build, public pull and distribution]
    S --> H[Space sync: await build/start, verify RUNNING and live UI]
    W --> B[Verify previous public volumes and build native delta]
    L --> B
    B --> T[Run archived updater and compare files, links and CLI]
    T --> H
    D --> H
    H --> P[release-publish: original source gates and immutable artifact IDs]
    F[Repaired publisher + original tag/run] --> P
    P --> A[Original-source notes, complete assets and SHA-256 verification]
    A --> U[Upload draft and verify remote assets]
    U --> R[Publish one Release]
```

发行附件包含完整包、两平台增量包、轻量前端、Docker ZIP/tar.gz 和 `SHA256SUMS.txt`。每个平台先校验上一正式版分卷的 SHA-256，再解压并逐文件对比新构建。升级器内置两版文件清单，差异文件按内容去重。实际运行升级包后，核对新目录的文件内容、Linux 模式位和符号链接、共享硬链接与两份 CLI 的转写路线。未通过时停止发布。内部构建清单只用于 Actions 任务间校验。包内保留许可证、第三方声明、依赖清单和 FFmpeg 构建记录。

Public assets contain full volumes, both incremental updates, lightweight frontends, Docker ZIP/tar.gz and `SHA256SUMS.txt`. Each native job verifies the previous release volumes, builds an updater with both file inventories and one copy of each changed payload, runs it on the extracted previous release and compares files, Linux modes, symlinks, shared hard links and CLI routes. Failures block publication. Internal build manifests stay in Actions. Packages retain licenses, third-party notices, dependency inventories and FFmpeg build records.

- 桌面 App 的完整目录为 `dist\MusicToMidi-App\`
- Web 版的两个完整目录为 `dist\MusicToMidi-WebBackend\` 与 `dist\MusicToMidi-WebFrontend\`
- XPU 对应目录为 `dist\MusicToMidi-XPU-App\` 与 `dist\MusicToMidi-XPU-WebBackend\`
- 每个程序都需要 EXE 和同目录 `_internal`；复制整个目录即可保留完整运行文件
- 首次运行时程序会优先读取 exe 邻近的 `models/` 和 `tools/ffmpeg/`
- 日志和运行时缓存优先写入 EXE 邻近的 `runtime/`；该目录不可写时改用用户目录


## Tsumugi-Chords 和弦识别资源

用 `python download_tsumugi_model.py` 单独准备和弦资源，或运行完整的 `download_sota_models.py`。Tsumugi-Chords 使用配套的 SheetSage2-Refined v0.5.0 权重提取节拍和调性。两个源码版本、和弦模型与解码表、编码器和四个预测头，以及上游许可均记录在 `resources/tsumugi-chords.json`。构建、暂存和运行时校验文件 SHA-256。桌面便携包的 `models/tsumugi-chords` 可离线使用，内部入口为 `--tsumugi-worker`。两套权重限非商业使用。

The desktop bundle verifies both upstream source trees, the chord model and decoder tables, and the beat/key encoder and heads against the same manifest at preparation, packaging and inference time. Source is MIT and weights are CC BY-NC 4.0. The worker uses the selected CUDA device and the shared inference lock. The upstream packages declare Torch 2.8 or later. This integration runs the pinned source directly on the project's desktop Torch 2.7.0 / cu128 baseline.

和弦子进程默认取两者中较高的显存上限，一项为显卡容量的 60%，另一项为扣除 1 GiB 后的容量且最多取 7 GiB。7.93 GiB 显卡的上限约为 6.93 GiB，16 GiB 显卡仍为 9.6 GiB。可用 `MUSIC_TO_MIDI_TSUMUGI_MEMORY_FRACTION` 指定 0.50～0.95 的比例，其他值沿用默认算法。该上限只约束 PyTorch 分配器，实际可用显存还受其他进程影响。

窗口版的和弦子进程在模块导入或推理失败时将错误和调用栈写入同目录下的 `output.error.json`，并以非零状态退出。主进程优先读取该文件，将调用栈记入应用日志。若文件不可用，则读取子进程日志，日志也为空时显示退出码。失败不会写入和弦结果缓存。

主进程读到本次任务完整的失败报告后，最多等待 2 秒让子进程自行退出，随后回收仍未结束的进程。未报告失败的分析保留原超时和取消机制。Windows 强制停止时会跟踪启动器创建的子进程，等它们释放日志文件再清理。和弦栏在旧线程结束后开放重试。缓存解析、来源、模型身份或和弦区间校验失败时，程序从原音重新识别，通过校验后才替换旧缓存。

The chord worker uses the greater of 60% of GPU capacity and the capacity remaining after subtracting 1 GiB, with the latter capped at 7 GiB. Set `MUSIC_TO_MIDI_TSUMUGI_MEMORY_FRACTION` to a value from 0.50 through 0.95 to override this PyTorch allocator limit. Invalid values leave the default in effect. On import or inference failure the worker writes `output.error.json` and exits with a nonzero status. The app logs the traceback and shows the error, falling back to captured output and then the exit code. Failed runs produce no cached result.

Once the app reads a complete failure report from the current run, it allows 2 seconds for a normal exit before stopping a lingering worker. Other runs retain the usual timeout and cancellation handling. On Windows, forced shutdown also waits for processes started by the launcher to release log files before cleanup. The chord lane accepts retries once the previous thread has finished. If a cache entry cannot be parsed or fails source, model or interval checks, the app analyzes the original audio again and replaces the entry only after validation.
