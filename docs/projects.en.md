# Projects, workflows and resuming

Projects store audio, model settings and verified MIDI outputs. Use `workflow.json` for reusable settings, `music-to-midi-project.json` for project state and `.mtmproject` for a portable archive.

## Desktop and standalone Web

Select or drop multiple files. The desktop's ordinary file input uses `Projects/Library` under the output directory; use **New project** for a separate folder. Web projects live under `projects` in the API data directory.

Choose a transcription mode and, for MuScriptor, a model size. Apply the settings to the current song or all songs. Click **Continue project** to process the queue.

Reopen the project or add the same source to resume. Matching MIDI files are checked before reuse. Open a song’s result to edit or export it.

Before upgrading, export a `.mtmproject` archive and keep the recordings and MIDI files. For workflows using retired modes, create a new project with the original audio.

Opening an empty project clears the previous input and result in the desktop and Web apps. Use the song number to distinguish recordings that have the same name. Uploading identical audio under a new filename reselects the existing song with its original name.

Standalone Web restores saved grid, strength, triplet, automatic quantization, tempo, meter, downbeat, beat scale, gap filling, bar trimming and tempo smoothing settings when selecting a song or reopening a project. Choose the scope and apply changes before switching songs.

## Space and Colab

Use **Projects and batch** at the top of the page: create a project, add multiple files, save the mode and model settings, then continue. **Open project** restores the browser's saved project identifier. Archives can be imported in another session. Completed MIDI opens in the shared playback/editor/export workspace.

Cloud session storage may be deleted when the runtime ends. Browser storage only holds the identifier, not the audio: export the project archive before leaving and import it next time. Projects do not bypass ZeroGPU duration or quota limits. The existing single-file quick conversion remains available; use the project section for persistent or batch work.

## CLI

For automatic instrument grouping, use the following commands. The mode selects the Dettato backend. Omit MuScriptor model options. ZeroGPU checks each song separately in a batch.

```sh
python -m src.cli project create ./dettato-project song.wav --mode dettato
python -m src.cli project run ./dettato-project
```

For MuScriptor and piano workflows, use the following example.

```text
python -m src.cli project create ./project song1.wav song2.wav --mode smart --muscriptor-model medium
python -m src.cli project run ./project
python -m src.cli project status ./project --json
python -m src.cli project configure ./project --mode piano_aria_amt --save-profile workflow.json
python -m src.cli project export ./project project.mtmproject
python -m src.cli project import ./restored project.mtmproject
```

Use `--profile` to import a workflow, `--song` to target song IDs, and `--fail-fast` to stop the queue on its first failure. Otherwise independent songs continue and the final status and exit code still report failure. Ctrl+C preserves successful steps. Existing `batch --resume` remains supported.

Resume checkpoints cover one song transcription, not intermediate neural inference frames. A cancelled or interrupted step restarts; completed matching steps are reused. Source SHA-256 deduplicates songs within a project. Model changes invalidate the affected transcription while retaining earlier outputs. Missing or changed assets fail explicitly.

Atomic JSON commits and OS locks coordinate readers and writers. The archive validates its exact manifest, hashes and relative paths and rejects symlinks. Move the whole project or use its archive, not the JSON alone. Persist the API data volume in Docker, and preserve projects when updating a portable installation.

Contract tests cover the supported interfaces and packaging paths. Actual cloud runtimes, Linux GPU, Intel XPU and newly built portable executables require separate acceptance; local NVIDIA validation does not establish those results.
