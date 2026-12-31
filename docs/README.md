# Music to MIDI Converter (AI Audio to MIDI)

[Tempo maps, grid correction, quantization strength/triplets and export options](midi-timing-export.md#english) cover desktop, Space, Colab, Web/API, CLI, Docker and portable entries with actual pinned official MuScriptor 0.4.0 inference and Dettato 2.0.1.

**[v1.12.0 upgrade guide](releases/v1.12.0.md)** · [Project backup and restore](projects.en.md) · [Docker](docker-deployment.en.md) · [Portable builds](portable-build.md)

**Linux v1.12.0 playback**  If transcription succeeds but playback fails, close the app and apply the [Linux playback fix](portable-build.md#linux-v1120-playback-fix). It works with both full and upgraded installations.

Already using the v1.11.0 GPU portable release? Choose the `GPU-Update-v1.11.0-to-v1.12.0` archive for your OS on the [v1.12.0 download page](https://github.com/mason369/music-to-midi/releases/tag/v1.12.0). Back up projects, close the app and extract the update folder next to the App directory. On Windows run `Update.cmd`. On Linux run `bash Update.sh` inside the update folder. For new installations or a different base version, download every full volume. See [offline update instructions](portable-build.md#offline-updates).

| Audio or task | Start here |
|---|---|
| Mixed recording with unknown instruments | MuScriptor Large, with the instrument list empty. Medium and Small use smaller checkpoints. |
| Automatic grouping or a default Docker installation | Dettato. At source rates below 40 kHz it transcribes pitched instruments and skips drums. |
| Solo piano | TransKun, TransKun V2 Aug, Aria-AMT or ByteDance Pedal for sustain pedal events. |
| Chords from the recording | The desktop chord tool reads the original audio and can export a separate MIDI file. |

Six modes expose eight transcription routes. Save the previous program, recordings and project archives before upgrading. Recreate workflows that used retired modes from the original audio. The editor can still export individual instruments from MIDI. Use `track-to-midi` for existing audio files.

After a publisher repair, [publication can resume with the original verified artifacts](portable-build.md#发布目录). Every source gate, tagged commit and immutable artifact identity is checked again without moving the tag or mixing rebuilt downloads. Dependency inventories and license records remain inside packages.

[Changelog](../CHANGELOG.md)

Score export preserves the selected grid and note durations, restores all source tempo events and writes explicit triplets across meter changes. Overlapping same-pitch sustains use independent voices and additional staves when needed. Tab checks simultaneous strings, sustains, ties and range; impossible parts retain full standard notation and include a bilingual report with exact locations instead of conflicting fingerings. See [notation details](midi-timing-export.md#english). Cached scores are versioned so an upgrade regenerates notation with these fixes.

Failed desktop MIDI or stereo WAV downloads report the cause and log the full traceback while keeping the conversion result available. Correct the destination, file lock or permissions and retry. Logs use `~/.music-to-midi/logs/`; portable applications prefer `runtime/logs/` next to the application.

MIDI result editors start with every instrument visible and audible. Solo supports multiple instruments while preserving manual mutes. Export all instruments together, only the audible instruments together, or every instrument in a separate MIDI inside one ZIP. Space plays/pauses; Shift+Space stops and rewinds without intercepting text or numeric input. Drag the lower edge of the roll to resize it. The page scrolls to accommodate the extra height, and the beat ruler stays visible while browsing pitches. The piano keyboard stays fixed on the left as time scrolls and shows which pitches are pressed during playback. The desktop piano roll also has a Tsumugi-Chords chord lane recognized from source audio, aligned with the bar grid, with clickable SoundFont audition. Playback follow, zoom and scrolling update the chord lane in the same frame as the piano roll. Standalone Web/API result downloads support instrument MIDI ZIPs too. See the [result editor guide](soundfont-and-sheet-music.md).

The desktop chord lane offers **Chords follow song** and an independent **0–200% chord volume**. Initial defaults are follow off and volume 100%; both preferences persist. With follow off, clicking a chord still auditions it. At 0%, both click auditions and accompaniment are muted. Chords share the song's audio clock for pause, seek, project BPM and speed changes. Native intervals govern playback, so bar splits never retrigger a sustained chord and N/X stays silent. Loudness calibration, smooth gain changes and peak protection affect monitoring only; MIDI and audio exports are unchanged. Portable and executable Apps share this implementation. Space, Colab, standalone Web/API, Docker and portable Web currently have no chord lane.

Chord colors identify roots and the current interval follows the playhead. Short intervals keep full labels in staggered callouts anchored to their true timing. Desktop, Space and Colab highlight MIDI notes at the playhead and show pitch, instrument, velocity and timing on hover. Muted instruments do not receive playback highlights; editing selections remain independent.
Chord analysis decodes native FLAC with a declared frame count to lossless PCM32, verifying the complete frame count and the embedded sample MD5 when present. Complete audio with trailing tags is supported. Damaged frames, truncation and checksum mismatches fail explicitly without skipping audio or inserting silence. Other formats and FLAC with an unknown declared length retain strict FFmpeg decoding.
The desktop app adjusts the chord analysis memory limit to the GPU's capacity. If the GPU still runs out of memory, your transcribed MIDI remains available. Hover over the chord lane for details, close other applications that use GPU memory, then click the lane to retry.
When you reopen a result with a damaged chord cache, the app analyzes the source audio again. A standalone chord MIDI export stays saved if the preview fails to load. The result tab reports the preview error separately.

<p align="center">
  <a href="../README.md">中文</a> | English
</p>

Music to MIDI is a local-first AI audio-to-MIDI converter for music producers, transcription hobbyists, piano learners, sampling workflows, and automatic music transcription (AMT) experiments. Drop in an `MP3`, `WAV`, `FLAC`, `OGG`, or `M4A` file, then generate editable MIDI from the PyQt6 desktop app, the Gradio Web interface, or the Google Colab notebook.

Six modes cover full-mix transcription with MuScriptor or Dettato and four dedicated piano models.

All six modes use Beat This final0 for timing.

Note quantization is explicit and disabled by default. The desktop, Space, and Colab result editors expose `1/4`, `1/8`, `1/16`, `1/32`, and `1/64`; their scope defaults to All tracks and can be changed to Selected notes. Changing either selector does not alter notes until Quantize is pressed. The standalone Web/API, including Docker deployment, exposes the same grids behind an all-tracks Quantize notes checkbox. That post-write pass snaps paired note starts and durations once while verifying that tempo, meter, controller, and other non-note events retain their absolute ticks.

Download MIDI, listen to the result or generate sheet music from a completed transcription.

Two piano voices that stay in separate registers use a grand staff. For a simpler [printed score](soundfont-and-sheet-music.md), try a `1/16` grid at 100% strength. Lower strength preserves more performance detail and can produce shorter rests and more ties.

The Standard MIDI tempo, meter, and every non-tempo event are verified after publication. Correct interpretation in a DAW depends on tempo-map import being enabled. MuseScore 3/4 may classify an unquantized performance MIDI as human performance, run its own beat tracker, and replace the tempo shown on the notation page. That displayed value is produced by MuseScore's MIDI importer; the project does not quantize or move model notes merely to force a notation application to display the file tempo.

## Online tools and practical guides

To hear model examples or process files in a browser, try [TelkNet](https://telknet.cc/en/tools), maintained by the same author. Tool information, guides and demos are public; submitting server processing tasks on the website requires sign-in.

- [Audio to MIDI guide](https://telknet.cc/en/solutions/audio-to-midi): choose a route for a full mix, piano or vocals, then check the transcribed notes.
- [MIDI text encoding repair](https://telknet.cc/en/solutions/midi-encoding-converter): repair garbled lyrics and track names in your browser while preserving notes and timing.

Available website models and parameters are described on each tool page. For this repository's installation, desktop features and local model setup, follow the documentation below.

## Command Line and Batch Processing

The native CLI uses the same `InferenceEngine` and core pipeline as the standalone Web API. The shortest command needs only an input file; output defaults to `MidiOutput/CLI` beside the project or portable package:

```powershell
# Windows source checkout; run install.ps1 once, then the selected route validates its GPU and models
.\cli.ps1 D:\Audio\song.wav

# Windows portable package
.\MusicToMidiCLI.exe D:\Audio\song.wav

# Sequential recursive batch
.\MusicToMidiCLI.exe batch D:\Audio --recursive -o D:\MidiOutput
```

```bash
# Linux / WSL2 source checkout
bash cli.sh /data/audio/song.wav

# Linux portable package
./MusicToMidiCLI batch /data/audio --recursive -o /data/midi
```

Common commands:

```text
MusicToMidiCLI song.wav --mode dettato
MusicToMidiCLI song.wav --mode piano-transkun-v2-aug
MusicToMidiCLI song.wav --backend muscriptor --muscriptor-model medium --instrument acoustic_piano,voice
MusicToMidiCLI song.wav --quantize 1/32
MusicToMidiCLI routes
MusicToMidiCLI track-to-midi piano.wav --route piano_transkun --tempo-source song.wav
MusicToMidiCLI batch /data/audio --recursive --json
```

Each input receives a separate non-overwriting directory with `music-to-midi-job.json`; each invocation writes `batch-run-*.json`. Resume is enabled by default and skips an item only after its source SHA-256, complete options, and every artifact SHA-256 match. `--rerun` creates a new numbered directory. Independent items continue after an error, but the final exit code is `1`; `--fail-fast` stops at the first error, `Ctrl+C` returns `130`, and invalid input/options return `2`. `--dry-run` loads no model and creates no output.

The source launchers call the repository's isolated environment directly (`venv` for Windows NVIDIA and Linux/WSL2 NVIDIA, `venv-xpu` for Windows Intel) instead of running the desktop GUI's all-model preflight. Consequently, `--help`, `--version`, `routes`, and `--dry-run` return immediately, while conversion validates the selected route's accelerator, model, and artifacts during execution. A missing isolated environment exits with an installation command; it never switches to global Python, another GPU, or CPU. In `--json` mode, stdout contains JSON Lines only, while diagnostics and third-party logs remain on stderr.

The track-to-midi command accepts a standalone recording and uses its own timing unless you provide --tempo-source.

Unreadable recursive directories fail preflight. Invalid resume manifests are reported and preserved; only verified manifests can skip conversion. A batch-summary write failure stops the run while preserving committed per-job results. If the JSON consumer closes its output pipe, the CLI exits `1` and reports the error on stderr.

## Standalone Web API And Browser Frontend

The standalone Web API and browser frontend call the same `MusicToMidiPipeline` and provide the same six modes as the desktop application. The Windows release contains three purpose-specific folders:

| Package | Executable | Purpose |
|---------|------------|---------|
| `MusicToMidi-App` | `MusicToMidi.exe` | Local desktop application; it does not host the Web service |
| `MusicToMidi-WebBackend` | `MusicToMidiBackend.exe` | GPU inference, job queue, output files, and API |
| `MusicToMidi-WebFrontend` | `MusicToMidiFrontend.exe` | Browser UI and static assets; no inference models |

Run the source Web application from the repository root with one command:

```powershell
.\venv\Scripts\python.exe -m src.web
```

The entry point detects the server computer's primary LAN IPv4 address, starts WebBackend followed by WebFrontend, verifies that both are ready, and opens an Edge app window. The terminal prints the frontend address that other computers on the same LAN can use. `Ctrl+C` or closing the Edge app window stops both processes. On a multi-adapter or VPN host, pass the concrete address explicitly, for example `--host 192.168.1.50`. See [web/README.md](../web/README.md) for all options and the scoped firewall configuration.

For packaged use, the startup order is `MusicToMidiBackend.exe` from WebBackend followed by `MusicToMidiFrontend.exe` from WebFrontend. Defaults work on one computer. For LAN use, `MusicToMidiBackend.json` and `MusicToMidiFrontend.json`, created next to their executables on first launch, hold the network settings used after restart. Client computers need only a browser. The health endpoint is `http://<backend-address>:8765/api/v1/health`; OpenAPI documentation is at `http://<backend-address>:8765/docs`.

The browser uploads audio using multipart requests and supports progress, cancellation, retry, MIDI download and score generation.

The standalone Web deployment is intentionally limited to a trusted LAN and does not include authentication, authorization, or TLS. Exposing ports `5173` or `8765` to the Internet would publish an unauthenticated service. See [web/README.md](../web/README.md) for complete JSON examples, scoped firewall commands, connectivity checks, shutdown instructions, and split-host deployment.

Docker self-hosting uses `http://127.0.0.1:7860` by default. Both environment templates in this source tree enable Dettato and TransKun with `MUSIC_TO_MIDI_ENABLED_PROFILES=dettato,piano_transkun`. Existing installations keep their own `.env`. Before enabling Dettato, make sure the backend image includes its runtime. The selected models live in a persistent volume, and the inference container stays offline. See the [Docker self-host guide](docker-deployment.en.md) for all eight profiles, installation, upgrades and troubleshooting.

## Unified Interface Gallery

The screenshots show audio import, instrument grouping, live transcription and MIDI editing.

During MuScriptor transcription the piano roll shows notes from completed segments. The browser progress panel shows the latest 16 seconds and cumulative note count.

### 1. Main interface and full-mix transcription

![Main interface and full-mix transcription](../resources/screenshots/01-main-interface-en.png)

### 2. Automatic instrument grouping with Dettato

Select **Multi-instrument (Dettato)** under **Processing Mode**. No instrument selection is required. Use a recording captured at 40 kHz or higher to include drums.

![Dettato processing settings](../resources/screenshots/02-dettato-en.png)

### 3. MuScriptor progressive transcription and MIDI preview

![MuScriptor chunked transcription, playable progress, and piano-roll preview](../resources/screenshots/04-muscriptor-progressive-midi-preview.png)

### 4. MIDI result editor

![MIDI result editor](../resources/screenshots/05-midi-editor.png)

## Current capabilities

Choose MuScriptor Large, Medium or Small for a full mix. The instrument list is optional. A blank list enables automatic detection. For solo piano, select one of the four dedicated models below.

[Dettato 2.0.1](https://github.com/kobimusic/dettato) detects and refines notes, assigns instruments automatically and identifies percussion. Below 40 kHz it reports that drum detection was skipped and still transcribes pitched instruments. Run `python download_dettato_model.py` in the installed environment to prepare the four stages under `~/.music-to-midi/models/dettato`. Set `DETTATO_WEIGHTS` to use another directory containing the four model folders. All eight files are checked by size and SHA-256 before offline inference.

Desktop, standalone Web, Space and Colab share the six modes. The standalone API accepts audio at `POST /api/v1/jobs`. The CLI and `POST /api/v1/manual-jobs` also accept independently recorded files.

```mermaid
flowchart LR
    A[Audio] --> B[Beat This final0]
    B --> C{Mode}
    C -->|SMART| D[MuScriptor]
    C -->|Piano| E[TransKun / V2 Aug / Aria-AMT / ByteDance Pedal]
    C -->|DETTATO| J[Dettato]
    D --> F[MIDI]
    J --> F
    E --> F
    F --> G[Edit / Listen]
    F --> H[MIDI / WAV / Score]
    A --> I[Tsumugi-Chords]
    I --> G
```

In projects, different recordings with the same filename remain separate. Reopening the same audio reuses its verified project entry. Standalone Web restores each song’s saved quantization and score settings. Save changes before switching songs.

## Processing Modes

| Mode | Processing Flow | Main Output | Notes |
|------|-----------------|-------------|-------|
| `SMART` | Full mix → MuScriptor | `song.mid` | Large by default, Medium or Small optional |
| `DETTATO` | Full mix → Dettato | `song_dettato.mid` | Automatic instruments and drums (source ≥ 40 kHz) |
| `PIANO_TRANSKUN` | Audio -> TransKun default V2 model -> MIDI | `<song>_piano_transkun.mid` | Pure-piano route using the checkpoint resources bundled with the PyPI package. |
| `PIANO_TRANSKUN_V2_AUG` | Audio -> official TransKun V2 Aug checkpoint -> MIDI | `<song>_piano_transkun_v2_aug.mid` | Independent mode with a separately downloaded and verified checkpoint; it is not a fallback for default V2. |
| `PIANO_ARIA_AMT` | Audio -> Aria-AMT piano model -> MIDI | `<song>_piano_aria.mid` | Pure-piano route, available when the Aria-AMT checkpoint is bundled or present in the model directory. |
| `PIANO_BYTEDANCE_PEDAL` | Audio -> ByteDance pedal-aware piano model -> MIDI | `<song>_piano_bytedance_pedal.mid` | Pure-piano route that retains sustain-pedal CC64, available when the ByteDance Piano checkpoint is bundled or present in the model directory. |

## Output Files

The desktop app writes to:

```text
MidiOutput/<audio-file-name>/
```

If the folder already exists, the app chooses `<audio-file-name>_2`, `<audio-file-name>_3`, and so on.

Common outputs:

```text
song.mid
song_dettato.mid
song_piano_transkun.mid
song_piano_transkun_v2_aug.mid
song_piano_aria.mid
song_piano_bytedance_pedal.mid
```

## Backends

### MuScriptor Large / Medium / Small

Runtime logs now report the onset correction, bar offset and net time shift actually used by the official MIDI writer. Timing stays pending until writing completes, instead of incorrectly claiming disabled correction or zero offset. This fix preserves MIDI bytes and adds no inference or note-analysis pass. See the [background verification and release checks](muscriptor-model.md#2026-10-12-时间轴日志修正与发布前核验).

The project pins the unmodified upstream `v0.4.0` commit `8a1ef88672cc23c26619adaff37ec48d82c0b906` and validates seven runtime source files by SHA-256. The single project-wide Beat This `final0` analysis passes the complete grid, BPM, reliable meter, and first downbeat into the official v0.4.0 BeatGrid. Official onset-phase correction is applied only when its sample-count and concentration thresholds are met; otherwise a zero correction is recorded explicitly. No second beat detector or placeholder 120 BPM is accepted. Normalized tempo metadata is repeated on every note-bearing track for MuseScore compatibility, and desktop, Space, and Colab render the same beat, downbeat, and alternating-bar piano-roll grid.

The three gated checkpoints are pinned independently: [`muscriptor-large`](https://huggingface.co/MuScriptor/muscriptor-large) revision `8809fdfbed2affa7ade94a7059e746e3880720e7`, [`muscriptor-medium`](https://huggingface.co/MuScriptor/muscriptor-medium) revision `f32236969308476e01fd3aae67357de5feb05a2d`, and [`muscriptor-small`](https://huggingface.co/MuScriptor/muscriptor-small) revision `8c127f603b807520fa465c838e9bfee8a91ada4e`. All use CC BY-NC 4.0 with additional lawful-use terms. Valid access comes from one Hugging Face account accepting all three repository conditions in a browser and then authenticating the CLI. `hf auth login` cannot accept the web terms on the user's behalf, and source installs, Colab sessions, and self-hosted Spaces cannot download these weights anonymously:

```bash
hf auth login
python download_muscriptor_model.py --size all
```

Select a model tier before conversion. If that model cannot run, the task reports an error. Large prioritizes quality, Medium trades speed against quality, and Small has the fewest parameters. Every tier uses the official 5-second window, prelude forcing, and single-generation path. Large is a decoder-only Transformer with roughly 1.3B parameters (the current code README rounds it to 1.4B), 48 layers, and hidden dimension 1536. It consumes 5-second 16 kHz mono chunks and emits MT3-style onset, offset, pitch, and 36-group instrument events. Training combines about 1.45 million MIDI files for synthetic pretraining, 170,000 real recordings / about 11,000 hours for fine-tuning, and 300 curated tracks for RL post-training.

The official model card reports the following scores on the authors' 372-track real multi-instrument `D_Test` set, using the full training pipeline and CFG=2:

| Model | Onset F1 | Frame F1 | Offset F1 | Drums F1 | Multi F1 |
|---|---:|---:|---:|---:|---:|
| MuScriptor Large | **60.4** | **72.4** | **48.6** | **49.6** | **47.8** |

This is strong evidence that MuScriptor is a leading public full-mix candidate, but not proof of universal SOTA: `D_Test` is an author-held set without a public download path, and MuScriptor wins Multi F1 on six of the paper's eight public cross-domain datasets while losing on RWC-C and RWC-R. It also does not emit velocity, uses a fixed 36-group instrument taxonomy, and the weights are non-commercial.

The release chronology is also explicit: the [Hugging Face API](https://huggingface.co/api/models/MuScriptor/muscriptor-large) records repository creation on 2026-06-30; the [paper](https://arxiv.org/abs/2607.08168) and [Mirelo article](https://mirelo.ai/blog/turning-audio-to-midi) were published on 2026-07-09; the current public weight revisions were updated on 2026-07-10; and official source `v0.4.0` was released on 2026-10-20. Repository timestamps are publishing metadata, not model-training dates.

Mirelo separately says that Studio hosts a more accurate version trained on more data. No public checkpoint, revision, parameter count, or comparable score has been published for that service model, so it is not the same verifiable artifact as any public MuScriptor checkpoint and is not integrated here. Full ablations, all eight public-dataset comparisons, scale results, conditioning gains, and the frontier watchlist are documented in [the MuScriptor research note](muscriptor-model.md).

### TransKun Default V2

TransKun default V2 is a dedicated piano transcription backend for pure or piano-forward audio. The project calls the pretrained resources bundled with the `transkun` PyPI package through `src/core/transkun_transcriber.py`:

```bash
python -m pip install "transkun==2.0.1"
```

Availability checks confirm that `transkun.transcribe`, `pretrained/2.0.pt`, and `pretrained/2.0.conf` exist. Missing packaged resources correspond to this repair command:

```bash
python -m pip install --force-reinstall --no-deps "transkun==2.0.1"
python -m pip check
```

### TransKun V2 Aug

For piano performances with long pauses or gradual tempo changes, select “Follow source tempo changes”. The shared beat tracker checks local timing within continuous phrases and builds a tempo map from the validated grid. Beats interpolated across pauses do not count as observations.

`PIANO_TRANSKUN_V2_AUG` is a separate route backed by the official `checkpointTransformerAug.zip` archive. The downloader verifies the archive and loads `checkpointMSimplerAug/checkpoint.pt` with `model.conf`; V2 Aug and default V2 are separate options in the mode selector.

```bash
python download_transkun_v2_aug_model.py
```

Default search roots include:

```text
~/.cache/music_ai_models/transkun_v2_aug
models/transkun_v2_aug
```

### Aria-AMT

Aria preprocessing follows the official duration branches: short audio is averaged before torchaudio resampling; long audio is resampled to float32 in its original channels with the existing FFmpeg executable, then averaged. Window stitching follows official recovery: the next scheduled overlapping window regenerates an invalid sequence. Consecutive or final failures that leave an unrecovered interval stop output and report its timestamps. Model, weights, precision, decoding and MIDI writing remain official, without token edits or extra inference retries. The MIDI dependency is pinned to official ariautils revision `7c815755c6889a784b6a1b3343e9e8daa3e7d128`, including upstream same-start and zero-duration note fixes, with runtime installation-source validation. Sparse-piano BPM fitting pools real intervals across short phrases without treating long silence as evidence. See [piano transcription investigation](piano-transcription.md#english) for comparisons, measured overhead and platform validation limits.

Aria-AMT is another dedicated piano backend. The wrapper in `src/core/aria_amt_transcriber.py` uses the shared single-file adapter around official inference and the MIDI writer. Linux source installations execute it in a dedicated `src.core.aria_amt_worker` process, so model failures return to the project queue without nested upstream batch workers. Docker and portable builds prepare the three directories read by the official AudioTransform before installation files become read-only. The default checkpoint is:

```text
piano-medium-double-1.0.safetensors
```

Backend installation:

```bash
python -m src.utils.install_inference --only aria-amt --repair
```

Prepare the checkpoint:

```bash
python download_aria_amt_model.py
```

Default search roots include:

```text
~/.cache/music_ai_models/aria_amt
models/aria_amt
```

### ByteDance Pedal

ByteDance Pedal is a dedicated pedal-aware piano transcription backend for solo piano or clean piano recordings. It comes from ByteDance's High-Resolution Piano Transcription with Pedals system. This project wraps it through `piano-transcription-inference` and preserves sustain pedal `CC64` events from the upstream MIDI output.

Dependencies:

```bash
python -m pip install "piano-transcription-inference==0.0.6" "audioread==3.1.0" "torchlibrosa>=0.1.0,<0.2" "matplotlib>=3.7.0,<4"
```

Prepare the checkpoint:

```bash
python download_bytedance_piano_model.py
```

Default search roots include:

```text
~/.cache/music_ai_models/bytedance_piano
models/bytedance_piano
```

## Piano Backend Selection Guide

All four piano routes are piano-specialized models. They do not perform full-mix multi-instrument recognition. The target determines the route:

| Goal | Recommended Mode | Notes |
|------|------------------|-------|
| Project-default TransKun route | `PIANO_TRANSKUN` | Uses the V2 resources bundled with the PyPI package. |
| Compare the official augmented checkpoint explicitly | `PIANO_TRANSKUN_V2_AUG` | Separately downloaded and verified V2 Aug assets. |
| Alternative modern piano AMT backend | `PIANO_ARIA_AMT` | Suitable for A/B testing on the same pure-piano inputs. |
| Output needs sustain pedal CC64, especially classical, lyrical, or legato-heavy piano | `PIANO_BYTEDANCE_PEDAL` | Preserves sustain pedal control events. The upstream ByteDance repository is archived, so validate it once in the target runtime. |

## Models and Public Comparisons

Compare scores within each benchmark and task.

#### Integrated Backend Overview

| Backend / Model | Type | Project Entry | Public Quality Signal | Selection Notes |
|-----------------|------|---------------|-----------------------|-----------------|
| MuScriptor Large | Multi-instrument AMT | SMART default | D_Test 60.4 / 72.4 / 48.6 / 49.6 / 47.8 | Select instruments or use automatic detection. |
| Dettato 2.0.1 | Multi-instrument AMT | `DETTATO` | No score under the same protocol | Automatic instrument grouping. Drum detection requires a source sample rate of at least 40 kHz. |
| TransKun default V2 | Piano-specialized | `PIANO_TRANSKUN` | The V2 / pip checkpoints publish MAESTRO V3 F1 values | Project default TransKun route with package-bundled resources. |
| TransKun V2 Aug | Piano-specialized | `PIANO_TRANSKUN_V2_AUG` | Official augmented checkpoint; scores depend on the checkpoint used | Separate route using a pinned checkpoint for comparison with default V2. |
| Aria-AMT | Piano-specialized | `PIANO_ARIA_AMT` | Public checkpoint; no published F1 score under the same protocol | Integrated pure-piano A/B option. |
| ByteDance Pedal | Piano-specialized / pedal-aware | `PIANO_BYTEDANCE_PEDAL` | MAESTRO note onset F1 / pedal onset F1 = 96.72% / 91.86% | Prefer when the output needs sustain pedal CC64. |
MuScriptor is a multi-instrument backend. See the dedicated piano benchmarks below for solo piano.

#### MuScriptor and Frontier Watchlist (verified 2026-08-08)

| Model / Direction | Public Evidence | Status | Project Decision |
|---|---|---|---|
| MuScriptor Small / Medium | Official 103M / 307M weights; `D_Real`-only Multi F1 38.2 / 39.7, versus Large 40.5 in the same scale ablation | Integrated | Pinned independent selectors for lower VRAM and faster inference. Select each tier separately and compare quality, speed, latency, and memory on the same input and hardware. |
| Mirelo Studio improved model | Mirelo says it uses more training data and is more accurate | Private service | Watch only. No public weights, revision, license mapping, or comparable score; it cannot be relabeled as `muscriptor-large`. |

#### Piano Model Quality Comparison

| Model | Current Project Entry | Same-Type Quality Protocol | Public Result | How To Read It |
|-------|-----------------------|----------------------------|---------------|----------------|
| TransKun V2 | Research checkpoint | MAESTRO V3 `note onset F1 / onset+offset F1 / onset+offset+velocity F1` | **0.9832 / 0.9349 / 0.9296** | Strong public piano AMT reference. |
| TransKun pip checkpoint (No Ext) | `PIANO_TRANSKUN` | MAESTRO V3 No Ext, same three metrics | **0.9833 / 0.8149 / 0.8109** | Project default route; upstream documents it as `without pedal extension of notes`. |
| TransKun V2 Aug | `PIANO_TRANSKUN_V2_AUG` | Official augmented checkpoint; metrics from other V2 checkpoints are not copied here | No F1 score for this checkpoint listed | Compare default V2 and V2 Aug on the same local piano set. |
| Aria-AMT | `PIANO_ARIA_AMT` | Public checkpoint, but no fully matching published TransKun-style benchmark table | No unified F1 written here | Compare with local A/B audio. |
| ByteDance Pedal | `PIANO_BYTEDANCE_PEDAL` | MAESTRO `note onset F1 / pedal onset F1` | **96.72% / 91.86%** | Its same-type advantage is pedal output; generated MIDI preserves sustain pedal `CC64`. |

## Default Processing Strategy

MuScriptor uses its official v0.4.0 writer and 5-second windows. The default chain follows the official segmentation. Sustain across segments joins held notes across window boundaries. Neither option quantizes notes by default.

## Requirements

| Item | Requirement |
|------|-------------|
| Python | 3.11–3.12; the Windows installer prefers 3.11-3.12 |
| PyTorch | NVIDIA uses `torch/torchaudio==2.7.0` and `torchvision==0.22.0`. Intel XPU uses `torch/torchaudio==2.11.0+xpu` and `torchvision==0.26.0+xpu`. |
| Git | Required for source installation; installers stop explicitly when Git is unavailable |
| FFmpeg | Required for reliable MP3/M4A/FLAC/OGG handling |
| GPU | Windows and Linux/WSL2 use NVIDIA CUDA 12.8. Windows also has a separate Intel XPU installer and local build. Run the hardware checks on the target Intel device. Unsupported GPUs do not fall back to CPU. |
| Disk | Allow at least 40 GB for a full source installation. Budget separately for cached wheels, staging and portable output. Hard-linked files share space on the same volume. |
| OS | Windows 10/11, Linux, WSL2 |

Each platform has its own pinned compatibility envelope; cross-platform NumPy/Torch replacement is outside the supported combinations:

| Platform | Python / Torch | NumPy and GPU runtime | Release status |
|----------|----------------|-----------------------|----------------|
| Windows / NVIDIA desktop and portable target | Python 3.11-3.12; Torch 2.7.0 / torchaudio 2.7.0 / torchvision 0.22.0 | NumPy 1.26.4; CUDA 12.8 wheels | Source launchers verify this combination; `release.yml` revalidates the closed third-party inventory, exact model identities, and finished portable smoke tests before publishing |
| Windows / Intel XPU | Python 3.11–3.12, Torch and torchaudio 2.11.0, torchvision 0.26.0 | NumPy 1.26.4, Intel XPU | Separate venv-xpu for local builds |
| Linux / NVIDIA source | Python 3.11–3.12; Torch 2.7.0 / torchaudio 2.7.0 / torchvision 0.22.0 | NumPy 1.26.4; NVIDIA driver compatible with CUDA 12.8; `cu128` only | `install.sh` / `run.sh` verify the complete six-mode runtime; `build.yml` performs source, test, and packaging checks only |
| Linux / AMD/ROCm | No complete six-mode compatibility runtime | This replacement does not extend the validated hardware range | Currently unsupported; the installer stops with a compatibility error |
| Hugging Face Space | Python 3.12.12; Torch 2.8.0 / torchaudio 2.8.0 / torchvision 0.23.0 | NumPy `>=2,<2.5`; ZeroGPU | Uses `space/requirements.txt`; the desktop NumPy 1.26 pin is not part of the Space compatibility set |
| Google Colab | Current Colab Python and preinstalled Torch | Keeps preinstalled Torch; installs only pinned Web/runtime dependencies | Avoids replacing Torch and breaking its CUDA runtime |

The supported Windows source location is a local-disk, plain-ASCII path with no spaces:

```text
C:\MusicToMidi
D:\Projects\music-to-midi
```

Paths containing non-ASCII characters, spaces, or parentheses can cause PyTorch DLL loading failures. Mapped drives and UNC/SMB paths have not passed the source-environment checks and can make the path recorded by `venv` differ from the launch path; a local NTFS directory is the currently supported source location.

## Quick Start

### MuScriptor gated authorization

The full one-click source installers check access to all three MuScriptor repositories before downloading the other large models, even if you intend to use only Dettato. A new Docker installation uses the enabled profiles and defaults to Dettato and TransKun.

MuScriptor Small, Medium, and Large are Hugging Face gated models and cannot be downloaded anonymously. Source installation is available when one Hugging Face account has accepted the browser terms for [Small](https://huggingface.co/MuScriptor/muscriptor-small), [Medium](https://huggingface.co/MuScriptor/muscriptor-medium), and [Large](https://huggingface.co/MuScriptor/muscriptor-large), and that approved account authenticates from the repository's isolated environment:

```powershell
# Windows bootstrap without venv: minimal environment with the official HF CLI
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

Authentication uses a personal token with read access to all three gated repositories. The repository, README, command-line arguments, and logs are not supported token locations; unattended environments use a protected `HF_TOKEN` secret. Before any other large model download, the aggregate downloader performs three metadata-only permission checks and stops immediately if one repository is not accepted or the account is not authenticated. A complete portable release already contains identity-verified weights and does not download them from the Hub at startup; the CC BY-NC 4.0 license and additional terms still apply.

### Windows

```powershell
powershell -ExecutionPolicy Bypass -File .\run.ps1
```

You can also double-click run.bat. The launcher validates the virtual environment, models and playback assets.

An Intel GPU uses the isolated native XPU environment:

```powershell
powershell -ExecutionPolicy Bypass -File .\install_xpu.ps1
powershell -ExecutionPolicy Bypass -File .\run_xpu.ps1
```

The XPU gate runs matrix, FFT, STFT and BF16 convolution checks.

### Linux / WSL2

```bash
chmod +x run.sh
./run.sh
```

The Linux launcher validates the environment, models and playback assets before starting.

### Direct Source Run

Use the repository's isolated `venv` for NVIDIA or `venv-xpu` for Windows Intel XPU. Before importing GUI or model dependencies, the entry point strictly validates the interpreter path, `include-system-site-packages=false`, the MuScriptor package location and version, and all seven pinned source SHA-256 hashes. A bare global `python -m src.main` invocation is rejected.

```powershell
# Windows desktop app
.\venv\Scripts\python.exe -m src.main

# Windows Web backend and frontend; detects LAN IPv4 and opens the frontend
.\venv\Scripts\python.exe -m src.web
```

```bash
# Linux / WSL2 desktop app
./venv/bin/python -m src.main

# Linux / WSL2 Web backend and frontend; open the printed URL manually
./venv/bin/python -m src.web --no-window
```

## Manual Setup

### 1. Create a Virtual Environment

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

### 2. Install PyTorch

CUDA 12.8 (the supported complete six-mode runtime, checked strictly by the launchers):

```bash
pip install torch==2.7.0 torchaudio==2.7.0 torchvision==0.22.0 --index-url https://download.pytorch.org/whl/cu128
```

`cu118` / CUDA 11 is outside the current one-click launcher and complete six-mode acceptance contract; launchers stop and request a runtime update.

On Windows, install_xpu.ps1 uses requirements-xpu.txt and the separate venv-xpu environment.

Intel XPU has no project-level compatibility number directly equivalent to NVIDIA `sm_XX`. The stack discovers devices through oneAPI/Level Zero, and the normal JIT path lets the Intel Graphics Compiler generate code for the detected hardware. The real support boundary is therefore the pinned PyTorch release's hardware matrix plus its OS/driver requirements and this project's launch-time operator probes; an arbitrary Intel GPU is not automatically compatible.

On XPU, the 5.1 GiB MuScriptor Large checkpoint is read with the official `pread` backend from `safetensors==0.8.0`, in file-offset order and one tensor at a time. The lazy `pread` file handle is opened before allocating the roughly 5.50 GiB unified-memory model, avoiding the Windows `os error 1455` observed when the checkpoint was opened only after model allocation consumed system commit. This does not expose the complete checkpoint as a PyTorch memory mapping or change the official weights, precision, or writer. A read failure stops loading and reports the error.

The Intel XPU Web backend runs each job in a fresh worker process.

`torchaudio` 2.11 delegates `load/save` to TorchCodec, whose Windows wheels require full-shared FFmpeg DLLs. The project does not hide missing DLLs behind a fallback: public inputs are first converted to WAV by the bundled FFmpeg, then a pinned libsndfile PCM reader creates channels-first float32 tensors; resampling and inference remain on the validated XPU route.

AMD/ROCm has not completed hardware acceptance for the full six-mode workflow, so the installer still stops with a compatibility error.

Official releases use CUDA 12.8. Intel XPU packages can be built locally.

### 3. Install Project Dependencies

```bash
pip install -r requirements.txt
python -m src.utils.install_inference
python -m pip check
python -m src.utils.source_runtime
```

The installer checks the upstream ZIP hashes and builds local wheels with the `+mtm.1` version suffix. Aria-AMT requires the installed matching Torch and torchaudio pair. MuScriptor accepts NumPy 1.26.4 through 2.4.x. Inference code stays unchanged.

Use the NVIDIA manual steps only in a CUDA environment. Windows Intel users should run `install_xpu.ps1`. To repair an existing environment, activate its interpreter and run these commands. The installer verifies the upstream archives and the selected dependency set before reinstalling the two wheels.

```bash
python -m src.utils.install_inference --repair
python -m pip check
```

### 4. Prepare and validate all models

```bash
python download_sota_models.py
```

The default cache location is:

```text
~/.music-to-midi/models/beat_this
~/.music-to-midi/models/dettato
~/.cache/music_ai_models/tsumugi-chords
~/.cache/music_ai_models/transkun_v2_aug
~/.cache/music_ai_models/aria_amt
~/.cache/music_ai_models/bytedance_piano
~/.cache/music_ai_models/fluidsynth/2.5.6
${HF_HOME:-~/.cache/huggingface}/hub  # three MuScriptor tiers and MuseScore SoundFont
```

On Windows, `~` means `%USERPROFILE%`. Source runs use the repository's accelerator-specific virtual environment: `venv` for NVIDIA CUDA and `venv-xpu` for Windows Intel XPU, selected by `run.ps1` or `run_xpu.ps1`. Desktop output defaults to `MidiOutput\<audio-file-name>` inside the repository, and logs are written to `%USERPROFILE%\.music-to-midi\logs`. Default TransKun V2 resources live inside the selected environment's `transkun==2.0.1` package. Portable builds instead read their packaged `models`, `runtime`, and `tools` directories and do not depend on these source caches.

Default TransKun V2 resources are bundled with `transkun==2.0.1`. Missing or mismatched `PIANO_TRANSKUN` resources correspond to `python -m pip install --force-reinstall --no-deps "transkun==2.0.1"`. `PIANO_TRANSKUN_V2_AUG` uses a separate cache prepared by `python download_transkun_v2_aug_model.py`.

### 5. Launch

```powershell
# Windows
.\venv\Scripts\python.exe -m src.main
```

```bash
# Linux / WSL2
./venv/bin/python -m src.main
```

## Google Colab

The notebook checks out `origin/master`. Verify the printed commit before testing. A local source change will reach Colab only after it is available on that branch.

Notebook entry:

```text
colab_notebook.ipynb
```

Steps:

1. Open the notebook.
2. Select a GPU runtime.
3. To use MuScriptor, first accept all three gated repository terms, store the token as the private Colab secret `HF_TOKEN`, and enable `ENABLE_MUSCRIPTOR` in code cell 3; that cell verifies all three permissions before launch.
4. Run the remaining cells in order.
5. The final cell launches Gradio and prints a public URL.

The Colab setup preserves the preinstalled PyTorch package to avoid CUDA runtime conflicts.

## Gradio Space

The limits below are upper bounds per file. Remaining GPU quota can be lower. Very short clips may contain too few beats or no complete notes. If that happens, use a longer excerpt on a local GPU or in Colab. For known instrumentation, try selecting only those instruments in MuScriptor.

Space entry:

```text
space/app.py
```

Local launch:

```bash
cd space
python app.py
```

The Colab notebook and Space use the same Gradio interface. ZeroGPU is for short excerpts. Admission limits are 5 s for MuScriptor Large, 8 s for Medium, 10 s for Small, 20 s for Dettato and 10 s for each piano model. Use an excerpt with at least eight detectable beats. Use a local GPU or Colab for longer audio.

Failed Space requests delete their request directory immediately. Successful outputs remain available for Gradio download and become eligible for expiration cleanup after 24 hours by default; they are removed on a later cleanup pass or normal Space process exit. Colab also removes failed request directories immediately and retains successful outputs until that runtime exits; its Gradio cache makes files eligible for cleanup after 24 hours.

## Portable Build

The Windows CUDA package command produces the desktop App, Web backend, and Web frontend:

The build validates all 25 components in [the license inventory](../THIRD_PARTY_NOTICES.md).

```powershell
powershell -ExecutionPolicy Bypass -File .\build_web_executables.ps1
```

For a local Intel XPU package, run the following in the separate `venv-xpu` environment on the target hardware.

```powershell
powershell -ExecutionPolicy Bypass -File .\build_portable_xpu.ps1
```

CUDA outputs `dist\MusicToMidi-App`, `dist\MusicToMidi-WebBackend`, and `dist\MusicToMidi-WebFrontend`. XPU outputs `dist\MusicToMidi-XPU-App`, `dist\MusicToMidi-XPU-WebBackend`, and the same accelerator-neutral `dist\MusicToMidi-WebFrontend`. Each `_internal` directory belongs to its corresponding role.

The complete XPU package exceeds 20 GB. When the repository volume is too small, both roots can use another NTFS volume with enough free space; missing models or an incomplete package fail packaged-file validation:

```powershell
powershell -ExecutionPolicy Bypass -File .\build_portable_xpu.ps1 `
  -BuildRoot C:\MusicToMidi-XPU-build `
  -DistRoot C:\MusicToMidi-XPU-dist
```

The XPU wrapper hard-links staged assets only when source and staging are on the same volume; cross-volume assets are copied. Staged and packaged SHA-256/manifest validation runs in both cases. A hard-link error stops the build without falling back to copying. Valid `BuildRoot` and `DistRoot` values are disjoint ordinary directories; drive roots and the project root are rejected by argument validation.

Explicit Python or FFmpeg paths:

```powershell
powershell -ExecutionPolicy Bypass -File .\build_web_executables.ps1 `
  -PythonExe .\venv\Scripts\python.exe `
  -FfmpegDir C:\ffmpeg\bin
```

The build script requires and strictly validates every resource below. Missing assets or mismatched size, SHA256, source manifest, or runtime-package identity stop the build before PyInstaller runs:

```text
MuScriptor Small / Medium / Large + MuseScore SoundFont + FluidSynth
Dettato + dettato-evidence + dettato-grouper + dettato-drums -> models/dettato
Beat This final0 + Tsumugi-Chords + MuseScore Studio
transkun==2.0.1 package and its bundled default V2 resources
TransKun V2 Aug model cache -> models/transkun_v2_aug
Aria-AMT model cache -> models/aria_amt
ByteDance Piano model cache -> models/bytedance_piano
ffmpeg.exe / ffprobe.exe
```

Portable asset source priority:

```text
MUSIC_TO_MIDI_BUNDLE_MUSCRIPTOR_SMALL_DIR
MUSIC_TO_MIDI_BUNDLE_MUSCRIPTOR_MEDIUM_DIR
MUSIC_TO_MIDI_BUNDLE_MUSCRIPTOR_LARGE_DIR
MUSIC_TO_MIDI_BUNDLE_BEAT_THIS_DIR
MUSIC_TO_MIDI_BUNDLE_TRANSKUN_V2_AUG_DIR or ~/.cache/music_ai_models/transkun_v2_aug or checkpoints/transkun_v2_aug
MUSIC_TO_MIDI_BUNDLE_ARIA_AMT_DIR or ~/.cache/music_ai_models/aria_amt or checkpoints/aria_amt
MUSIC_TO_MIDI_BUNDLE_BYTEDANCE_PIANO_DIR or ~/.cache/music_ai_models/bytedance_piano or checkpoints/bytedance_piano
MUSIC_TO_MIDI_BUNDLE_FFMPEG_DIR or tools/ffmpeg / ffmpeg
```

Complete output directories:

```text
dist/MusicToMidi-App/
dist/MusicToMidi-WebBackend/
dist/MusicToMidi-WebFrontend/
```

Each directory is the complete unit for its role. Desktop users use the App folder; Web users use both WebBackend and WebFrontend.

## Project Structure

```text
src/
  core/
    pipeline.py              # Main processing pipeline
    muscriptor_transcriber.py
    dettato_transcriber.py
    transkun_transcriber.py  # TransKun default V2 piano backend
    transkun_v2_aug_transcriber.py # TransKun V2 Aug piano backend
    aria_amt_transcriber.py  # Aria-AMT piano backend
    bytedance_piano_transcriber.py # ByteDance Pedal piano backend
    midi_generator.py        # MIDI generation and post-processing
    beat_detector.py         # BPM/beat detection
  gui/
    main_window.py           # PyQt6 main window
    widgets/track_panel.py   # Mode, backend, and layout selector
    workers/processing_worker.py
  models/
    data_models.py           # Config, ProcessingResult, NoteEvent, etc.
    gm_instruments.py        # GM 128 instrument mapping
  utils/
    runtime_paths.py         # Runtime resource paths

space/app.py                 # Gradio Web UI
colab_notebook.ipynb         # Colab entry
download_sota_models.py      # MuScriptor, Dettato, piano models and shared assets
download_dettato_model.py    # Download, verify and repair all four Dettato stages
download_transkun_v2_aug_model.py # TransKun V2 Aug download and validation
download_aria_amt_model.py   # Aria-AMT model download
download_bytedance_piano_model.py # ByteDance Pedal model download
MusicToMidi.spec             # PyInstaller configuration
```

## Development Commands

These commands use the repository's activated `venv`.

```bash
pytest
pytest tests/test_pipeline_removed_modes.py -v
black src/
isort src/
flake8 src/
mypy src/
pyinstaller MusicToMidi.spec
```

Useful self-checks:

```bash
python -m src.main --self-test
python -c "from src.utils.gpu_utils import print_gpu_diagnosis; print_gpu_diagnosis()"
```

## Troubleshooting

### PyTorch DLL Loading Fails

Check:

- Whether the project path contains non-ASCII characters, spaces, or parentheses.
- Whether Visual C++ Redistributable 2022 x64 is installed.
- Whether PyTorch, torchaudio, and torchvision versions match.

On Windows, rerun:

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

### FFmpeg Is Unavailable

The Windows installer can install FFmpeg automatically, or you can install it manually and add it to PATH. Linux:

```bash
sudo apt-get update
sudo apt-get install -y ffmpeg
```

### Dedicated Piano Transcription Is Unavailable

Default TransKun V2 mode needs the `transkun` package and its bundled pretrained resources:

```bash
python -m pip install --force-reinstall --no-deps "transkun==2.0.1"
python -m pip check
```

TransKun V2 Aug mode uses a separate, fixed-asset checkpoint:

```bash
python download_transkun_v2_aug_model.py
```

Aria-AMT mode needs the `aria-amt` package and checkpoint:

```bash
python -m src.utils.install_inference --only aria-amt --repair
python download_aria_amt_model.py
```

ByteDance Pedal mode needs `piano-transcription-inference`, `audioread`, `torchlibrosa`, `matplotlib`, and the ByteDance Piano checkpoint:

```bash
python -m pip install "piano-transcription-inference==0.0.6" "audioread==3.1.0" "torchlibrosa>=0.1.0,<0.2" "matplotlib>=3.7.0,<4"
python download_bytedance_piano_model.py
```

## License

This project uses the MIT License. Third-party models, datasets, and upstream repositories remain governed by their own licenses and terms; see [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md) for adapted-code notices and full license text.
