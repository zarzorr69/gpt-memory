#!/usr/bin/env bash
# Interactive, user-level bootstrap. Only native package installs use sudo.
set -Eeuo pipefail
umask 077
export PATH="$HOME/.local/bin:$PATH"
export PYTHONDONTWRITEBYTECODE=1
if [[ $EUID == 0 ]]; then echo "Run as your desktop user, not root." >&2; exit 1; fi
if [[ ! -t 0 ]]; then
  exec </dev/tty || { echo "A terminal is required for interactive setup." >&2; exit 1; }
fi
case "$(uname -s)" in Linux) ;; *) echo "Linux desktop only." >&2; exit 1;; esac
src=""
if [[ -f "${BASH_SOURCE[0]}" ]]; then
  src="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
fi
missing=()
command -v git >/dev/null || missing+=(git)
command -v curl >/dev/null || missing+=(curl)
[[ -x /usr/bin/python3 ]] || missing+=(python3)
if (( ${#missing[@]} )); then
  echo "Install required bootstrap dependencies: ${missing[*]}"
  read -r -p "Continue? [Y/n] " answer
  [[ "$answer" == "" || "$answer" =~ ^[Yy]([Ee][Ss])?$ ]] || exit 1
  if command -v pacman >/dev/null; then
    sudo pacman -S --needed git curl python
  elif command -v apt-get >/dev/null; then
    sudo apt-get install git curl python3
  elif command -v dnf >/dev/null; then
    sudo dnf install git curl python3
  else echo "Install Git, curl and Python 3 manually, then rerun." >&2; exit 1
  fi
fi
tmp=""
trap 'if [[ -n "$tmp" ]]; then rm -rf -- "$tmp"; fi' EXIT
if [[ -z "$src" || ! -f "$src/gpt-memory-setup.py" || ! -f "$src/snapshot-manifest.json" ]]; then
  tmp=$(mktemp -d)
  url=https://github.com/zarzorr69/gpt-memory.git
  if command -v gh >/dev/null && gh auth status --hostname github.com >/dev/null 2>&1; then
    git -c credential.helper= -c 'credential.helper=!gh auth git-credential' clone --depth 1 --branch main "$url" "$tmp/source"
  else
    git clone --depth 1 --branch main "$url" "$tmp/source"
  fi
  src="$tmp/source"
fi
/usr/bin/python3 -B "$src/gpt-memory-setup.py" "$@"
