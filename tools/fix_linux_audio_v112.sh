#!/usr/bin/env bash
# Offline maintenance for the original v1.12.0 Linux App and WebBackend only.
set -euo pipefail
umask 077
ulimit -c 0 || true
interactive=0
if [[ $# == 0 && -t 0 ]]; then interactive=1; fi
root=$(cd -P -- "$(dirname -- "$0")" && pwd -P)
mode=fix
yes=0
log=
declare -a sources=() targets=() runtimes=()
started=0

say() {
    printf '%s\n' "$*"
    if [[ -n $log ]]; then printf '%s\n' "$*" >>"$log" || true; fi
}
die() { say "$*" >&2; exit 1; }
finish() {
    local rc=$? i
    trap - EXIT INT TERM HUP
    set +e
    if (( rc != 0 && rc != 2 )); then
        if (( started )); then
            say "正在撤销本次改动 / Reverting this run"
            for ((i=${#targets[@]}-1; i>=0; i--)); do
                if [[ -f ${targets[i]} && ! -L ${targets[i]} && ! -e ${sources[i]} && ! -L ${sources[i]} ]]; then
                    mv -nT -- "${targets[i]}" "${sources[i]}" || say "请检查 / Check ${targets[i]}"
                fi
            done
        fi
        say "操作未完成。请保留原文件，检查上方路径和权限后重试。 / Check the paths and permissions above. Keep the files and retry."
    fi
    if [[ -n $log ]]; then say "日志 / Log  $log"; fi
    if (( interactive )); then read -r -p '按回车键关闭 / Press Enter to close ' _ || true; fi
    exit "$rc"
}
trap finish EXIT
trap 'exit 1' INT TERM HUP
while (( $# )); do
    case "$1" in
        --root) [[ $# -ge 2 && -n $2 ]] || die '缺少目录 / Missing directory'; root=$2; shift ;;
        --check|--restore)
            [[ $mode == fix ]] || die '请选择一项操作 / Choose only one operation'
            mode=${1#--} ;;
        --yes) yes=1 ;;
        *) die '用法 / Usage  bash fix_linux_audio_v112.sh [--root DIR] [--check | --restore] [--yes]' ;;
    esac
    shift
done
log=$(mktemp -t MusicToMidi-audio-v112.XXXXXXXX.log) || die '无法创建日志，请检查 TMPDIR / Cannot create log. Check TMPDIR.'
[[ -d $root && ! -L $root ]] || die "无效目录 / Invalid directory  $root"
root=$(cd -P -- "$root" && pwd -P)
say "Music to MIDI v1.12.0  Linux  $mode  $root"
cd -- "$root"
[[ -d MusicToMidi-Linux-GPU-App || -d MusicToMidi-Linux-GPU-WebBackend ]] || die "请指定 App 或 WebBackend 的上级目录 / Use --root with the parent of App or WebBackend  $root"
[[ ! -e .MusicToMidi-update && ! -L .MusicToMidi-update ]] || die '先运行原升级包完成恢复 / Finish the original update first.'
lock=.MusicToMidi-update.lock
[[ ! -L $lock && ( ! -e $lock || -f $lock ) ]] || die "锁文件异常 / Invalid lock  $root/$lock"
exec 9>>"$lock" || die "无写入权限 / Cannot write  $root"
flock -n 9 || die '请等待其他升级操作结束，并确认已安装 flock / Close other updaters and check that flock is installed.'
verify() {
    local file=$1 checksum=$2 value
    [[ -f $file && ! -L $file ]] || die "文件缺失或为链接 / Missing file or symlink  $file"
    value=$(sha256sum <"$file")
    [[ ${value%% *} == "$checksum" ]] || die "文件与正式版不符 / File differs from v1.12.0  $file"
}
plan() {
    local original=$1 saved=$1.mtm-v112
    if [[ -e $original || -L $original ]]; then
        [[ ! -e $saved && ! -L $saved ]] || die "两个文件同时存在 / Both paths exist  $original  $saved"
        verify "$original" "$2"
        if [[ $mode != restore ]]; then sources+=("$original"); targets+=("$saved"); fi
    else
        verify "$saved" "$2"
        if [[ $mode == restore ]]; then sources+=("$saved"); targets+=("$original"); fi
    fi
}
for role in MusicToMidi-Linux-GPU-App MusicToMidi-Linux-GPU-WebBackend; do
    if [[ ! -e $role && ! -L $role ]]; then continue; fi
    runtime=$root/$role/_internal/resources/fluidsynth
    for dir in "$runtime"/{lib,bin}; do
        [[ -d $dir && $(realpath -e -- "$dir") == "$dir" ]] || die "目录异常 / Missing or linked directory  $dir"
    done
    for proc in /proc/[0-9]*/exe; do
        path=$(readlink -- "$proc" 2>/dev/null) || continue
        [[ $path != "$root/$role/"* ]] || die "请先关闭程序 / Close the running program  $proc  $path"
    done
    verify "$role/MusicToMidiCLI" 384f67ca6c9200d361b616623d19ed4916782959b9430a66754f232b844f6fa6
    verify "$runtime/bin/fluidsynth" 25f4a2b3ef44e14191e1bcab09d7f36baf63aba6229761b4cd431848b65498ad
    [[ -x $runtime/bin/fluidsynth ]] || die "缺少执行权限 / Execute permission missing  $runtime/bin/fluidsynth"
    probe=$(mktemp "$runtime/lib/.mtm-write.XXXXXXXX") || die "无写入权限 / Cannot write  $runtime/lib"
    rm -- "$probe"
    runtimes+=("$runtime")
    plan "$runtime/lib/libc.so.6" fd9f181227edf8dbfa188b23bb67266f54af7682955073d019144609f41a6536
    plan "$runtime/lib/libm.so.6" 5bbeccf498b31c0713a88328f042c34edc2a0f4763d9641d577c97ce7a5c969c
    plan "$runtime/lib/libpthread.so.0" fbed9505adacada2abb37c6b43be2df6de81e742712c6025694ba48de62c7e78
done
say "待改名文件数 / Files to rename  ${#sources[@]}"
if [[ $mode == check ]]; then say '检查通过，未改动程序 / Checks passed. No program files changed.'; exit 0; fi
if (( ${#sources[@]} && ! yes )); then
    read -r -p '只改名包内文件，不改系统。输入 Y 确认 / Rename bundled files only. Enter Y to continue  ' answer || exit 2
    [[ $answer == [Yy] ]] || { say '已取消 / Cancelled'; exit 2; }
fi
started=1
for i in "${!sources[@]}"; do
    say "${sources[i]} -> ${targets[i]}"
    mv -nT -- "${sources[i]}" "${targets[i]}"
    [[ ! -e ${sources[i]} && -f ${targets[i]} ]] || die "改名失败 / Rename failed  ${sources[i]}"
done
if [[ $mode == restore ]]; then
    say '已恢复原版文件名 / Original filenames restored.'
else
    for runtime in "${runtimes[@]}"; do
        LD_LIBRARY_PATH="$runtime/lib:$runtime/../..${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" \
            "$runtime/bin/fluidsynth" --version >>"$log" 2>&1 || die "试听组件启动失败 / FluidSynth failed to start  $runtime"
    done
    say '检查通过，可以重新启动程序试听。 / FluidSynth is ready. Restart the app to play audio.'
fi
