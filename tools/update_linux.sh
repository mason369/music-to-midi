#!/usr/bin/env bash
set -u
finish() {
    rc=$?
    if [[ $rc != 0 && $rc != 2 ]]; then
        printf '%s\n' '升级失败。请检查是否完整解压，目录是否可写，磁盘和临时目录是否允许执行程序。' \
            'Update failed. Check extraction, write access and noexec mounts, including the temporary directory.' >&2
    fi
    if [[ $interactive == yes && -t 0 ]]; then
        read -r -p '按回车键关闭 / Press Enter to close ' _ || true
    fi
    exit "$rc"
}
interactive=no
if [[ $# == 0 ]]; then interactive=yes; fi
trap finish EXIT
folder=$(cd -- "$(dirname -- "$0")" && pwd -P) || exit 1
if [[ ! -x "$folder/PortableUpdate" || ! -f "$folder/payload.zip" ]]; then
    echo '缺少文件或执行权限，请用 tar -xzf 解压。 / Missing files or execute permission. Extract with tar -xzf.' >&2
    exit 1
fi
"$folder/PortableUpdate" "$@"
