/* Project state lives on the server. Selection never starts inference. */
class MusicProjects {
  constructor(root) {
    this.root = root;
    this.project = null;
    this.songId = null;
    this.timer = null;
    this.pending = false;
    this.apiBase = state.apiBase;
    this.abort = new AbortController();
  }
  el(selector) {
    return this.root.querySelector(selector);
  }
  async request(path, method = "GET", body) {
    const options = { method };
    if (body instanceof FormData) options.body = body;
    else if (body !== undefined) {
      options.headers = { "Content-Type": "application/json" };
      options.body = JSON.stringify(body);
    }
    return api(`/api/v1/projects${path}`, options);
  }
  async guard(fn) {
    try {
      return await fn();
    } catch (error) {
      this.el(".project-status").textContent =
        `${this.words.error}: ${error.message}`;
      toast(error.message, "error");
    }
  }
  async init() {
    this.allLabels = (await this.request("/capabilities")).labels;
    this.words = this.allLabels[state.language];
    const w = this.words;
    this.root.innerHTML = `<h2>${escapeHtml(w.title)}</h2><p>${escapeHtml(w.empty)}</p>
      <input class="project-name" aria-label="${escapeHtml(w.name)}" value="${escapeHtml(w.title)}">
      <div class="project-toolbar">${["new", "refresh", "import", "export", "add", "profile_load", "profile_save"].map((k) => `<button data-action="${k}" type="button">${escapeHtml(w[k])}</button>`).join("")}</div>
      <select class="project-list" aria-label="${escapeHtml(w.open)}"></select><select class="project-song" aria-label="${escapeHtml(w.song)}"></select>
      <div class="project-toolbar"><select class="project-scope"><option value="selected">${escapeHtml(w.selected)}</option><option value="all">${escapeHtml(w.all)}</option></select>
      ${["apply", "result", "run", "stop"].map((k) => `<button data-action="${k}" type="button">${escapeHtml(w[k])}</button>`).join("")}</div>
      <p class="project-status" aria-live="polite"></p><div class="live-notes" hidden></div><div class="project-song-list"></div>
      <input class="project-audio" type="file" accept="audio/*" multiple hidden><input class="project-import" type="file" accept=".mtmproject" hidden><input class="project-profile" type="file" accept=".json" hidden>`;
    this.el(".project-name").addEventListener("input", () => {
      this.nameEdited = true;
    });
    this.root
      .querySelectorAll("[data-action]")
      .forEach((b) =>
        b.addEventListener("click", () =>
          this.guard(() => this.action(b.dataset.action)),
        ),
      );
    this.el(".project-list").addEventListener("change", () =>
      this.guard(() => this.open(this.el(".project-list").value)),
    );
    this.el(".project-song").addEventListener("change", () => {
      this.songId = this.el(".project-song").value;
      this.loadSettings();
    });
    this.el(".project-audio").addEventListener("change", (e) =>
      this.guard(() => this.addFiles(e.target.files)),
    );
    this.el(".project-import").addEventListener("change", (e) =>
      this.guard(() => this.import(e.target.files[0])),
    );
    this.el(".project-profile").addEventListener("change", (e) =>
      this.guard(async () => {
        const f = e.target.files[0];
        if (f) await this.configure(JSON.parse(await f.text()));
      }),
    );
    await this.refresh();
    this.translate();
    const saved = localStorage.getItem(`musicToMidiProject:${state.apiBase}`);
    if (
      saved &&
      [...this.el(".project-list").options].some((o) => o.value === saved)
    )
      await this.open(saved);
  }
  async refresh() {
    const projects = await this.request("");
    this.projects = projects;
    this.renderProjectList();
    return projects;
  }
  renderProjectList() {
    const select = this.el(".project-list");
    const selected = this.project?.storage_id || select.value;
    select.replaceChildren(new Option(this.words.open, ""));
    for (const p of this.projects || [])
      select.add(
        new Option(`${p.name} · ${this.words[p.status]}`, p.storage_id),
      );
    select.value = selected || "";
  }
  translate() {
    this.words = this.allLabels[state.language];
    const w = this.words;
    this.root.querySelector("h2").textContent = w.title;
    this.root.querySelector("p").textContent = w.empty;
    this.root.setAttribute("aria-label", w.title);
    const name = this.el(".project-name");
    name.setAttribute("aria-label", w.name);
    if (!this.nameEdited) name.value = w.title;
    this.root
      .querySelectorAll("[data-action]")
      .forEach((b) => (b.textContent = w[b.dataset.action]));
    this.el(".project-scope").options[0].text = w.selected;
    this.el(".project-scope").options[1].text = w.all;
    this.el(".project-song").setAttribute("aria-label", w.song);
    this.el(".project-list").setAttribute("aria-label", w.open);
    this.renderProjectList();
    this.render();
  }
  async open(id) {
    if (!id) return;
    this.project = await this.request(`/${encodeURIComponent(id)}`);
    this.el(".project-list").value = id;
    localStorage.setItem(`musicToMidiProject:${state.apiBase}`, id);
    this.render();
    this.loadSettings();
    if (this.project.active) this.poll();
  }
  song() {
    return this.project?.songs.find((s) => s.id === this.songId);
  }
  render() {
    const p = this.project;
    if (!p) return;
    const select = this.el(".project-song");
    select.replaceChildren();
    for (const s of p.songs)
      select.add(new Option(`${s.name} · ${this.words[s.status]}`, s.id));
    if (!p.songs.some((s) => s.id === this.songId))
      this.songId = p.songs[0]?.id || null;
    select.value = this.songId || "";
    const x = p.progress || {};
    renderLiveNotes(this.el(".live-notes"), p.active && x.note_preview);
    this.el(".project-status").textContent =
      `${p.name} · ${this.words[p.status]} · ${p.counts.succeeded}/${p.counts.total}\n${x.index || 0}/${x.total || p.counts.total} · ${x.percent || 0}% ${x.message || ""}\n${p.service_error || p.error || ""}`;
    this.el(".project-song-list").replaceChildren(
      ...p.songs.map((s, i) => {
        const b = document.createElement("button");
        b.type = "button";
        b.textContent = `${i + 1}. ${s.name} · ${this.words[s.status]}`;
        b.addEventListener("click", () => {
          this.songId = s.id;
          select.value = s.id;
          this.loadSettings();
        });
        return b;
      }),
    );
    this.root.querySelectorAll("button,input,select").forEach((c) => {
      c.disabled =
        Boolean(p.active || this.pending) && c.dataset.action !== "stop";
    });
    updateReadyState();
    if (p.active) {
      $("#startButton").disabled = true;
      $("#stopButton").disabled = false;
      $("#readyText").textContent = this.el(".project-status").textContent;
    }
  }
  loadSettings() {
    const workflow = this.song()?.workflow || this.project?.workflow;
    if (!workflow) return;
    const o = workflow.primary;
    state.selectedMode = o.processing_mode;
    renderModes();
    for (const [selector, key] of [
      ["#muscriptorSelect", "muscriptor_model"],
      ["#trackModeSelect", "midi_track_mode"],
      ["#tempoModeSelect", "tempo_mode"],
      ["#muscriptorProcessingChainSelect", "muscriptor_processing_chain"],
      ["#quantizeGridSelect", "quantize_grid"],
    ])
      $(selector).value = o[key];
    $("#customBpm").value = o.custom_bpm || "";
    $("#quantizeNotes").checked = o.quantize_notes;
    $("#quantizeStrength").value = Number(((o.quantize_strength ?? 1) * 100).toFixed(10));
    $("#quantizeTriplet").checked = o.quantize_triplet ?? false;
    $("#quantizeAuto").checked = o.quantize_auto ?? false;
    // Reset every control when a song has no export overrides.
    const grid = o.midi_export ?? {};
    $("#gridBpm").value = grid.bpm ?? "";
    $("#gridMeter").value = grid.beats_per_bar ?? "";
    $("#gridBeatUnit").value = grid.beat_unit ?? 4;
    $("#gridFirstDownbeat").value = grid.first_downbeat ?? "";
    $("#gridBeatScale").value = grid.beat_scale ?? 1;
    $("#gridFillGaps").value = grid.fill_gaps ?? 0;
    $("#gridTrimBars").checked = grid.trim_leading_bars ?? false;
    $("#gridSmoothTempo").checked = grid.smooth_tempo ?? false;
    setSelectedValues(
      $("#muscriptorInstrumentsSelect"),
      o.muscriptor_instruments || [],
    );
    updateConditionalControls();
    updateStartLabel();
    const song = this.song();
    if (!song) {
      clearAudioFile();
      setWorkspacePage("setup");
      $("#resultPageTab").disabled = true;
      return;
    }
    if (state.currentJob && (state.currentJob.project_id !== this.project.storage_id ||
        state.currentJob.project_song_id !== song.id)) {
      prepareNewRequest();
      setWorkspacePage("setup");
      $("#resultPageTab").disabled = true;
    }
    if (state.sourceObjectUrl.startsWith("blob:")) URL.revokeObjectURL(state.sourceObjectUrl);
    state.audioFile = { name: song.name, size: song.source.size };
    state.sourceObjectUrl = artifactUrl(this.fileAsset(song.source));
    $("#fileInspector").hidden = false;
    $("#fileName").textContent = song.name;
    $("#fileMeta").textContent = formatBytes(song.source.size);
    $("#fileInspector .file-icon").textContent = song.name.split(".").pop().slice(0, 4).toUpperCase();
    updateReadyState();
  }
  workflow() {
    return {
      name: this.words.title,
      primary: buildInferenceOptions(),
    };
  }
  async configure(workflow, ids) {
    if (!this.project) throw new Error(this.words.empty);
    const song_ids =
      ids === undefined
        ? this.el(".project-scope").value === "all"
          ? null
          : [this.songId].filter(Boolean)
        : ids;
    this.project = await this.request(
      `/${this.project.storage_id}/workflow`,
      "PUT",
      { workflow, song_ids, revision: this.project.revision },
    );
    this.render();
    this.loadSettings();
  }
  async addFiles(files) {
    const list = [...files];
    if (!list.length) return;
    if (this.project?.active || this.pending)
      throw new Error(this.words.processing_hint);
    if (!this.project)
      this.project = await this.request("", "POST", {
        name: this.el(".project-name").value,
        workflow: this.workflow(),
      });
    this.pending = true;
    this.render();
    try {
      const previousIds = new Set(this.project.songs.map((song) => song.id));
      let firstId;
      for (const file of list) {
        const form = new FormData();
        form.append("file", file, file.name);
        this.project = await this.request(
          `/${this.project.storage_id}/songs`,
          "POST",
          form,
        );
        // A previous backend can still identify a newly added song by ID.
        if (file === list[0]) {
          const songs = this.project.songs;
          const matches = songs.filter((song) => song.name === file.name && song.source.size === file.size);
          firstId = this.project.uploaded_song_id ??
            songs.find((song) => !previousIds.has(song.id))?.id ??
            (matches.length === 1 ? matches[0].id : null);
          if (!firstId) throw new Error(t("error.project_song_identity"));
        }
      }
      localStorage.setItem(
        `musicToMidiProject:${state.apiBase}`,
        this.project.storage_id,
      );
      this.songId = firstId;
      await this.refresh();
      this.loadSettings();
    } finally {
      this.pending = false;
      this.render();
    }
  }
  async start(ids = null) {
    if (!this.project) throw new Error(this.words.empty);
    this.project = await this.request(
      `/${this.project.storage_id}/run`,
      "POST",
      { song_ids: ids },
    );
    this.render();
    this.poll();
  }
  poll() {
    if (this.timer) clearTimeout(this.timer);
    const id = this.project.storage_id;
    this.timer = setTimeout(
      () =>
        this.guard(async () => {
          this.project = await this.request(`/${id}`);
          this.render();
          if (this.project.active) this.poll();
          else {
            this.timer = null;
            if (this.project.service_error)
              throw new Error(this.project.service_error);
            await this.openResult();
          }
        }),
      700,
    );
  }
  fileAsset(a) {
    return {
      ...a,
      name: a.path.split("/").pop(),
      download_url: `/api/v1/projects/${this.project.storage_id}/files/${a.path.split("/").map(encodeURIComponent).join("/")}`,
    };
  }
  job(song, step) {
    return {
      id: `project-${this.project.storage_id}-${song.id}-${step.signature}`,
      status: step.status,
      request: step.options,
      result: step.result,
      artifacts: step.artifacts.map((a) => this.fileAsset(a)),
      original_filename: song.name,
      parent_job_id: null,
      project_id: this.project.storage_id,
      project_song_id: song.id,
    };
  }
  async openResult() {
    const song = this.song(),
      step = song?.checkpoints[song.primary_key];
    if (!step || step.status !== "succeeded") return;
    const job = this.job(song, step);
    state.currentJob = job;
    renderPrimaryResult(job);
    $("#deleteJob").hidden = true;
  }
  async import(file) {
    if (!file) return;
    const form = new FormData();
    form.append("file", file, file.name);
    this.project = await this.request("/import", "POST", form);
    await this.refresh();
    await this.open(this.project.storage_id);
  }
  async action(a) {
    if (a === "new") {
      this.project = await this.request("", "POST", {
        name: this.el(".project-name").value,
        workflow: this.workflow(),
      });
      await this.refresh();
      await this.open(this.project.storage_id);
    } else if (a === "refresh") {
      await this.refresh();
      if (this.project) await this.open(this.project.storage_id);
    } else if (a === "add") this.el(".project-audio").click();
    else if (a === "import") this.el(".project-import").click();
    else if (a === "profile_load") this.el(".project-profile").click();
    else if (a === "apply") await this.configure(this.workflow());
    else if (a === "run") await this.start();
    else if (a === "result") await this.openResult();
    else if (a === "stop" && this.project) {
      this.project = await this.request(
        `/${this.project.storage_id}/cancel`,
        "POST",
      );
      this.render();
    } else if (a === "export" && this.project) {
      const r = await fetch(
        `${state.apiBase}/api/v1/projects/${this.project.storage_id}/archive`,
      );
      if (!r.ok) throw new Error(await r.text());
      this.download(await r.blob(), `${this.project.name}.mtmproject`);
    } else if (a === "profile_save")
      this.download(
        new Blob([JSON.stringify(this.workflow(), null, 2)], {
          type: "application/json",
        }),
        "workflow.json",
      );
  }
  download(blob, name) {
    const url = URL.createObjectURL(blob),
      a = document.createElement("a");
    a.href = url;
    a.download = name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
}
let musicProjects = null;
function resultEndpoint(jobId) {
  return `${jobId.startsWith("project-") ? "/api/v1/project-results" : "/api/v1/jobs"}/${encodeURIComponent(jobId)}`;
}
async function initializeProjects() {
  if (!musicProjects || musicProjects.apiBase !== state.apiBase) {
    if (musicProjects) {
      clearTimeout(musicProjects.timer);
      musicProjects.abort.abort();
    }
    const instance = new MusicProjects(document.querySelector("#projectPanel"));
    await instance.init();
    musicProjects = instance;
  }
}
async function setAudioFiles(files) {
  if (!files.length) return;
  try {
    await initializeProjects();
    await musicProjects.addFiles(files);
    setAudioFile(files[0]);
  } catch (error) {
    toast(error.message, "error");
  }
}
