#!/usr/bin/env bash
# tvosroot-card-gpu.sh: install or remove the GPU clear daemon on the SD card of the bench.
#
#   scripts/tvosroot-card-gpu.sh [--program FILE] [--color RRGGBB] [--remove] [--dry-run]
#
# Run as the plain user (no sudo: macOS mounts the card with its owners ignored, so a plain user
# can write it).  Copies the tvOS arm64 Mach-O executable to /Volumes/TVOS/usr/local/bin/dtv-v3d-clear,
# signs the copy ad hoc, registers the com.darwintv.v3d-clear launchd job in
# /Volumes/TVOS/System/Library/xpc/launchd.plist, syncs, and prints what is now on the card.
# With --remove, removes the job from the cache and deletes the program from the card.
#
# Every external command is bounded in time by a perl alarm: the card reader of the bench once
# froze and hung the Mac.  This script never unmounts or ejects the card.
#
#   --program FILE  Mach-O arm64 executable to copy (default: build/gpu/dtv-v3d-clear)
#   --color RRGGBB  hex colour argument passed to the program (default: 3080ff)
#   --remove        remove the job from the cache and delete the program from the card
#   --dry-run       say what would be done and write nothing
#   --help          print this usage and exit 0
#
# macOS only (file, codesign, shasum, stat, perl).  Exit 2 on a usage error or a refusal,
# 1 on a failure, 0 otherwise.

set -euo pipefail

name=${0##*/}

usage() {
	echo "usage: $name [--program FILE] [--color RRGGBB] [--remove] [--dry-run]" >&2
	exit 2
}

print_usage() {
	cat <<EOF
usage: $name [--program FILE] [--color RRGGBB] [--remove] [--dry-run]

Install (or remove) the DarwinTV GPU clear daemon on the SD card of the HIL bench
(/Volumes/TVOS) as a plain user.  Never unmounts or ejects the card.

  --program FILE  Mach-O arm64 executable (default: build/gpu/dtv-v3d-clear)
  --color RRGGBB  hex colour argument passed to the daemon (default: 3080ff)
  --remove        remove the launchd job and delete the program from the card
  --dry-run       print what would be done without writing anything
  --help          print this usage and exit 0
EOF
}

program=
color=3080ff
remove=0
dry_run=0

while [ $# -gt 0 ]; do
	case "$1" in
	--help)
		print_usage
		exit 0
		;;
	--program)
		[ $# -ge 2 ] || usage
		program=$2
		shift 2
		;;
	--color)
		[ $# -ge 2 ] || usage
		color=$2
		shift 2
		;;
	--remove)
		remove=1
		shift
		;;
	--dry-run)
		dry_run=1
		shift
		;;
	*)
		usage
		;;
	esac
done

refuse() {
	echo "$name: $*" >&2
	exit 2
}

fail() {
	echo "$name: $*" >&2
	exit 1
}

# bounded SECONDS cmd...: run cmd, but no longer than SECONDS.  The alarm stays armed across
# the exec, so the command itself is killed when the time is up.
bounded() {
	local seconds=$1
	shift
	/usr/bin/perl -e 'alarm shift; exec @ARGV' "$seconds" "$@"
}

if [ "$remove" -eq 0 ]; then
	if [[ ! "$color" =~ ^[0-9a-fA-F]{6}$ ]]; then
		refuse "--color $color: expected 6 hex digits (RRGGBB)"
	fi
fi

case "$0" in
*/*) script_dir=${0%/*} ;;
*) script_dir=. ;;
esac
here=$(cd -- "$script_dir" && pwd)
repo=$(cd -- "$here/.." && pwd)
python=$repo/.venv/bin/python

tvos=/Volumes/TVOS
boot_readme=/Volumes/BOOT/README.txt
cache=$tvos/System/Library/xpc/launchd.plist
label=com.darwintv.v3d-clear
target_rel=/usr/local/bin/dtv-v3d-clear
target=$tvos$target_rel
target_dir=${target%/*}

# 1. Refuse unless the SD card of the bench is in the reader and holds the job cache.
[ -f "$boot_readme" ] || refuse "no $boot_readme: is the SD card of the bench in the reader?"
bounded 30 /usr/bin/grep -qF -- 'DarwinTV — SD card of the HIL bench' "$boot_readme" ||
	refuse "$boot_readme does not name the SD card of the HIL bench"
[ -d "$tvos" ] || refuse "$tvos is not mounted"
[ -f "$cache" ] || refuse "no $cache on $tvos"
[ -x "$python" ] || refuse "no $python (scripts/bootstrap.sh)"

# 2. Check the program unless --remove.
if [ "$remove" -eq 0 ]; then
	if [ -z "$program" ]; then
		program=$repo/build/gpu/dtv-v3d-clear
	fi
	[ -f "$program" ] || refuse "program not found: $program"
	file_desc=$(bounded 30 /usr/bin/file -b -- "$program") ||
		fail "file failed on $program"
	if ! printf '%s\n' "$file_desc" |
		bounded 10 /usr/bin/grep -Eq 'Mach-O.*executable.*arm64($|[^A-Za-z0-9_])'; then
		refuse "$program is not a Mach-O arm64 executable ($file_desc)"
	fi
fi

run_addjob() {
	(cd "$repo" && bounded 60 "$python" -m tools.tvosroot.addjob "$tvos" --label "$label" "$@")
}

read_back_job() {
	(
		cd "$repo" && bounded 30 "$python" - "$cache" "$label" <<'PY'
import json
import plistlib
import sys
from pathlib import Path

from tools.tvosroot.addjob import DAEMONS_SECTION, job_key

cache_path = Path(sys.argv[1])
label = sys.argv[2]
cache = plistlib.loads(cache_path.read_bytes())
daemons = cache.get(DAEMONS_SECTION, {})
key = job_key(daemons, label)
job = daemons.get(key)
if job is None:
    print(f"job: {key} (not present)")
else:
    print(f"job: {key}")
    print(json.dumps(job, indent=2, sort_keys=True))
PY
	)
}

if [ "$remove" -eq 1 ]; then
	if [ "$dry_run" -eq 1 ]; then
		run_addjob --remove --dry-run || fail "addjob --remove --dry-run failed"
		if [ -e "$target" ]; then
			echo "[dry-run] would remove $target"
		else
			echo "[dry-run] $target not present (no change)"
		fi
		exit 0
	fi

	run_addjob --remove || fail "addjob --remove failed"
	if [ -e "$target" ]; then
		bounded 30 /bin/rm -f -- "$target" || fail "rm $target failed"
		echo "removed $target"
	else
		echo "$target: not present"
	fi
else
	if [ "$dry_run" -eq 1 ]; then
		echo "[dry-run] would create $target_dir"
		echo "[dry-run] would copy $program -> $target (mode 0755)"
		echo "[dry-run] would run codesign --force --sign - $target"
		run_addjob --program "$target_rel" --arg "$color" --dry-run ||
			fail "addjob --dry-run failed"
		exit 0
	fi

	bounded 30 /bin/mkdir -p -- "$target_dir" || fail "mkdir -p $target_dir failed"
	bounded 60 /bin/cp -f -- "$program" "$target" || fail "cp $program $target failed"
	bounded 30 /bin/chmod 0755 "$target" || fail "chmod 0755 $target failed"
	bounded 60 /usr/bin/codesign --force --sign - "$target" ||
		fail "codesign failed on $target"
	bounded 30 /usr/bin/codesign -dv "$target" 2>&1 ||
		fail "codesign -dv failed on $target"
	run_addjob --program "$target_rel" --arg "$color" || fail "addjob failed"
fi

bounded 120 /bin/sync || fail "sync failed"

echo "== on the card"
read_back_job || fail "failed to read back $cache"
if [ -f "$target" ]; then
	size=$(bounded 30 /usr/bin/stat -f '%z' "$target") || fail "stat $target failed"
	sha256=$(bounded 60 /usr/bin/shasum -a 256 "$target") || fail "shasum $target failed"
	echo "program: $target ($size bytes)"
	echo "sha256:  $sha256"
else
	echo "program: $target (not present)"
fi
