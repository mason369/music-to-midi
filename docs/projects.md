# 项目、工作流与断点续跑

项目保存歌曲、模型选择、处理状态和完成产物。`workflow.json` 只保存可重复使用的工作流程；`music-to-midi-project.json` 记录当前项目；`.mtmproject` 项目包包含原音、MIDI 和清单，可以在另一台机器或另一种界面导入。

## 桌面与独立 Web

1. 多选或拖入多首音频。桌面普通文件入口默认保存在输出目录的 `Projects/Library`；也可通过“新建项目”使用独立目录。独立 Web 将项目保存在服务数据目录的 `projects` 子目录。
2. 选择 Dettato、MuScriptor 或钢琴专用模型。选择 MuScriptor 时再指定模型大小。
3. 选择设置应用于“当前歌曲”或“全部歌曲”，点击“应用当前设置”。导入工作流同样只保存配置。
4. 点击“继续整个项目”，按各首歌曲保存的设置依次处理。
5. 重新打开项目后，可继续未完成的歌曲。符合当前设置的 MIDI 会先校验再复用。

切换歌曲后点击“打开歌曲结果”恢复结果工作台。只支持直接转写工作流。升级前先导出 `.mtmproject`，另存原音和已有的 MIDI。使用已停用模式的工作流需用原音新建项目。

桌面和独立 Web 在新建空项目时会清空上一首的文件选择和结果。添加内容不同的同名录音后，按歌曲序号确认选择。重复添加相同内容会定位到已有记录，原文件名保持不变。

独立 Web 在切换歌曲、刷新或导入工作流时恢复已保存的量化网格、强度、三连音、自动网格，以及速度、拍号、首拍、倍频、休止填补、空小节裁切和速度图平滑设置。手动编辑后请在切歌前选择应用范围并点击“应用当前设置”。

## Space 与 Colab

使用界面顶部“项目与批处理”：新建项目、添加多个文件、保存工作模式和模型后，再点击“继续整个项目”。“打开项目”恢复本浏览器保存的项目；也可导入 `.mtmproject`。完成的 MIDI 可以在共享编辑器中试听、编辑、量化和导出。

Space/Colab 的运行磁盘可能在会话销毁时被回收。浏览器只保存项目标识，不会保存音频本体；离开运行环境前导出项目包，下一次导入后继续。项目功能不延长 ZeroGPU 配额，也不绕过单次音频长度限制。

原有单曲快速转换入口仍可使用；需要跨会话恢复或批处理时使用项目入口。

## 命令行

自动识别乐器时可使用下列命令。`--mode dettato` 会同时选择 Dettato 后端，无需指定 MuScriptor 档位。ZeroGPU 批量转换时逐首检查时长和准入条件。

```sh
python -m src.cli project create ./dettato-project song.wav --mode dettato
python -m src.cli project run ./dettato-project
```

下例从 MuScriptor Medium 开始，随后改用钢琴模型。

```powershell
python -m src.cli project create D:\MusicProject song1.wav song2.wav --mode smart --muscriptor-model medium
python -m src.cli project run D:\MusicProject
python -m src.cli project status D:\MusicProject --json
python -m src.cli project configure D:\MusicProject --mode piano_aria_amt --save-profile workflow.json
python -m src.cli project run D:\MusicProject
python -m src.cli project export D:\MusicProject D:\MusicProject.mtmproject
python -m src.cli project import D:\RestoredProject D:\MusicProject.mtmproject
```

`--profile` 读取工作流；`--song` 指定歌曲 ID；`--fail-fast` 在首次失败时停止队列。默认会记录失败并继续其他歌曲，最终返回失败状态和非零退出码。Ctrl+C 保留已完成步骤。现有 `batch --resume` 命令继续兼容。

## 恢复与校验边界

- 续跑以每首歌曲的转写为单位。中断的推理从头开始，已完成且通过校验的结果会复用。
- 同一项目内按原音 SHA-256 去重。更换模型或影响 MIDI 的配置只使相应转写步骤重新待处理，保留历史产物。
- 原音和成功产物都有大小与 SHA-256 校验。缺失或被外部修改会明确失败，不把损坏结果当成功，也不静默重新计算覆盖它。
- JSON 原子提交，操作系统锁隔离读写与推理；进程退出后锁释放。多个窗口不能同时修改正在执行的项目。
- 清单存在性检查也进入同一状态互斥；构造 `ProjectStore` 时只解析稳定父目录，避免 Windows 元数据句柄阻止另一线程原子替换清单。没有重试或备用清单。独立 Web 切换语言会更新默认名称、项目状态与可访问标签，同时保留自定义名称和当前选择。
- 项目包只接收清单内的文件，拒绝路径穿越、符号链接、清单不一致及校验失败。移动整个项目目录或使用项目包，勿只移动 JSON。
- Docker 应持久化已有 API 数据卷；便携包使用相同项目格式。更新程序前保留项目及输出目录。

## 验收范围

代码与契约检查覆盖桌面、CLI、独立 Web/API、Space/Colab 共享组件、Docker 源码复制及便携入口。实际云端 ZeroGPU/Colab、Linux GPU、Intel XPU 和新构建便携包的验收必须分别执行，不能从本机 NVIDIA 或契约测试推断已经通过。

旧版项目支持范围见 [v1.10.0 发行说明](releases/v1.10.0.md#支持范围)。当前升级步骤见 [v1.12.0 发行说明](releases/v1.12.0.md)。
