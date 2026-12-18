#!/usr/bin/env python3
"""Interactive Linux setup; never copy private notes, credentials or accounts."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import platform
import re
import selectors
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

REPO = Path(__file__).resolve().parent
HOME = Path.home()
APP = HOME / ".local/share/zarzor-ai-brain"
CFG = HOME / ".config"
BIN = HOME / ".local/bin"
PROFILE = HOME / ".hermes/profiles/zarzor-obsidian"
NAME = "zarzor-obsidian"
MODEL = "hermes-instruct:8b"  # compatibility name used by the compiler and prefetch
RECOMMENDED = "qwen3-vl:8b-instruct"
CTX = 65536
URL = "http://127.0.0.1:11434"
PY = "/usr/bin/python3"
MARKER = "GPT MEMORY SHARED CONTEXT V1"
os.environ["PATH"] = str(BIN) + os.pathsep + os.environ.get("PATH", "")
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"


def need(ok, message):
    if not ok:
        raise RuntimeError(message)


def run(*args, capture=False, timeout=None, env=None):
    return subprocess.run([str(x) for x in args], check=True, text=True,
                          stdout=subprocess.PIPE if capture else None,
                          stderr=subprocess.PIPE if capture else None,
                          timeout=timeout, env=env).stdout


def ask(prompt, default=""):
    value = input(prompt + (f" [{default}]" if default else "") + ": ").strip()
    return value or default


def confirm(prompt, default=True):
    while True:
        value = ask(prompt + (" [Y/n]" if default else " [y/N]"))
        if not value:
            return default
        if value.lower() in ("y", "yes", "n", "no"):
            return value.lower() in ("y", "yes")
        print("Please answer yes or no.")


def executable(name):
    return shutil.which(name)


def packages(arch, deb, fedora):
    for manager, command in (
        ("pacman", ["sudo", "pacman", "-S", "--needed", *arch]),
        ("apt-get", ["sudo", "apt-get", "install", *deb]),
        ("dnf", ["sudo", "dnf", "install", *fedora]),
    ):
        if executable(manager):
            need(executable("sudo"), "sudo is required for native package installation")
            need(confirm("Run " + " ".join(command) + "?"), "Package installation declined")
            run(*command)
            return
    raise RuntimeError("Unsupported package manager; install the missing dependencies manually")


def safe_path(path):
    path = Path(os.path.abspath(path))
    need(not any(p.is_symlink() for p in (path, *path.parents)), f"Symlink refused: {path}")
    return path


def atomic(path, data, mode=0o600):
    path = safe_path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, tmp = tempfile.mkstemp(prefix=".gpt-memory-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            os.fchmod(f.fileno(), mode)
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def put_missing(path, data, mode=0o600):
    path = safe_path(path)
    if path.exists():
        need(path.is_file(), f"Not a regular file: {path}")
        return False
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    return True


def download(url, destination):
    need(url.startswith("https://"), "HTTPS download required")
    run("curl", "-fLsS", "--retry", "2", "--proto", "=https", "--proto-redir", "=https",
        url, "-o", destination)


def upstream_install(name, url, shell, *args):
    need(confirm(f"Download and run the official {name} installer from {url}?"),
         f"{name} installation declined")
    with tempfile.TemporaryDirectory(prefix="gpt-memory-upstream-") as tmp:
        script = Path(tmp) / "install.sh"
        download(url, script)
        run(shell, script, *args)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def ollama(path, data=None, timeout=12):
    body = None if data is None else json.dumps(data).encode()
    request = urllib.request.Request(URL + path, data=body, headers={"Content-Type": "application/json"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    with opener.open(request, timeout=timeout) as response:
        return json.load(response)


def tags():
    return ollama("/api/tags")["models"]


def ollama_env():
    env = os.environ.copy()
    env["OLLAMA_HOST"] = URL
    env["NO_PROXY"] = env["no_proxy"] = "localhost,127.0.0.1,::1"
    return env


def ensure_ollama():
    if not executable("ollama"):
        upstream_install("Ollama", "https://ollama.com/install.sh", "sh")
    need(executable("ollama"), "Ollama executable not found")
    try:
        tags()
        print("Ollama: existing local server reachable")
        return
    except (OSError, ValueError):
        pass
    need(confirm("Start Ollama's system service now?"), "Start Ollama locally, then rerun")
    run("sudo", "systemctl", "enable", "--now", "ollama.service")
    for _ in range(15):
        try:
            tags()
            return
        except (OSError, ValueError):
            time.sleep(1)
    raise RuntimeError("Ollama is not reachable at http://127.0.0.1:11434")


def model_name(value):
    need(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_./:-]{0,250}", value)
         and ".." not in value.split("/") and not re.search(r"(?:[:/-]cloud)(?:$|[-:])", value, re.I),
         "Choose a valid local model tag, not a cloud model")
    return value if ':' in value.rsplit('/',1)[-1] else value+':latest'


def model_info(name, row=None):
    data = ollama("/api/show", {"model": model_name(name)})
    details = data.get("details") or {}
    metadata = data.get("model_info") or {}
    sizes = [v for k, v in metadata.items() if k.endswith(".context_length") and type(v) is int]
    length = details.get("context_length") or ((row or {}).get("details") or {}).get("context_length") or max(sizes, default=0)
    caps = data.get("capabilities") or (row or {}).get("capabilities", [])
    need(not data.get("remote_model") and not data.get("remote_host")
         and not (row or {}).get("remote_model") and str(details.get("format", "")).lower() != "cloud",
         "Remote Ollama models are not supported by the local brain")
    need("completion" in caps and "tools" in caps, "Model must advertise completion and tool calling")
    need(isinstance(length, int) and length >= CTX, "The current memory runtime requires native 65,536-token context")
    return data


def configured_context(data):
    return bool(re.search(r"^\s*num_ctx\s+65536\s*$", data.get("parameters", ""), re.M))


def choose_model():
    rows = tags()
    for item in rows:
        if item.get("name") == MODEL:
            need(configured_context(model_info(MODEL, item)), "Existing compatibility alias does not have 64K context; review it manually")
            print(f"Reusing {MODEL}; existing alias will not be overwritten.")
            return MODEL
    print("\nDownloaded models (must support tools and native 64K context):")
    for i, row in enumerate(rows, 1):
        print(f"  {i}. {row['name']} ({row.get('size', 0)/1e9:.1f} GB)")
    print(f"  D. Download/reuse recommended model: {RECOMMENDED}\n  P. Enter another Ollama model tag")
    while True:
        choice = ask("Choose model", "D")
        if choice.upper() == "D":
            source = RECOMMENDED
        elif choice.upper() == "P":
            source = ask("Local Ollama model tag")
        elif choice.isdigit() and 1 <= int(choice) <= len(rows):
            source = rows[int(choice)-1]["name"]
        else:
            print("Choose a listed number, D or P.")
            continue
        try:
            source = model_name(source)
            if source not in [x["name"] for x in tags()]:
                if not confirm(f"Pull {source} from Ollama? This may download several GB"):
                    continue
                run("ollama", "pull", source, env=ollama_env())
            current = next((x for x in tags() if x["name"] == source), None)
            need(current is not None, "Model not found after download; use its full tag including :latest")
            model_info(source, current)
        except (RuntimeError, OSError, subprocess.CalledProcessError) as exc:
            print("Model not selected:", exc)
            continue
        break
    print(f"The memory runtime uses the alias {MODEL} (backed by {source}). 64K context can require substantial RAM/VRAM.")
    need(confirm("Create the local compatibility alias?"), "Alias creation declined")
    need(not any(x["name"] == MODEL for x in tags()), "Alias appeared during setup; refusing to overwrite")
    with tempfile.TemporaryDirectory(prefix="gpt-memory-model-") as tmp:
        path = Path(tmp) / "Modelfile"
        path.write_text(f"FROM {source}\nPARAMETER num_ctx {CTX}\nPARAMETER temperature 0.3\n")
        run("ollama", "create", MODEL, "-f", path, env=ollama_env())
    need(configured_context(model_info(MODEL)), "Alias context verification failed")
    return MODEL


def choose_vault():
    existing = APP / "config.json"
    if existing.exists():
        vault = safe_path(json.loads(safe_path(existing).read_text())["vault"])
        need(vault.is_dir(), "Configured vault is unavailable; mount the original drive")
        if vault.is_relative_to(Path("/mnt/hdd")):
            need(os.path.ismount("/mnt/hdd"), "Mount the original HDD before continuing")
        print("Reusing configured vault:", vault)
        return vault
    candidates = set()
    registry = CFG / "obsidian/obsidian.json"
    if registry.is_file() and not registry.is_symlink():
        try:
            for item in json.loads(registry.read_text()).get("vaults", {}).values():
                path = Path(item.get("path", ""))
                if path.is_absolute() and path.is_dir():
                    candidates.add(path)
        except (OSError, ValueError, AttributeError):
            pass
    for path in (HOME/"Obsidian", HOME/"Documents/Obsidian", Path("/mnt/hdd/Computer/Obsidian")):
        if path.is_dir():
            candidates.add(path)
    choices = sorted(candidates)
    print("\nSelect your vault (the script only initializes AI-Brain inside it):")
    for i, path in enumerate(choices, 1):
        print(f"  {i}. {path}")
    print("  N. Create a vault on a drive you choose\n  P. Enter an existing vault path")
    if executable("lsblk"):
        print("Available block devices and mounted drives:")
        run("lsblk", "-o", "NAME,SIZE,FSTYPE,MOUNTPOINTS")
    while True:
        option = ask("Choose vault", "1" if choices else "N").upper()
        if option.isdigit() and 1 <= int(option) <= len(choices):
            path = choices[int(option)-1]
        elif option in ("N", "P"):
            path = Path(ask("Absolute vault folder path", str(HOME/"Documents/Obsidian") if option=="N" else "")).expanduser()
            if not path.is_absolute():
                print("Enter an absolute path.")
                continue
        else:
            continue
        path = safe_path(path)
        need(path != Path("/") and path != HOME and path != APP and not path.is_relative_to(APP),
             "Choose a dedicated vault folder, not the entire home, root or application directory")
        if path.is_relative_to(Path("/mnt")) or path.is_relative_to(Path("/media")) or path.is_relative_to(Path("/run/media")):
            need(any(p not in (Path("/"), Path("/mnt"), Path("/media"), Path("/run"), Path("/run/media")) and os.path.ismount(p)
                     for p in (path, *path.parents)), "No mounted drive found at the selected path")
        if option == "P" and not path.is_dir():
            print("Folder does not exist.")
            continue
        if not path.exists():
            need(confirm(f"Create {path}?"), "Vault creation declined")
            path.mkdir(parents=True, mode=0o700)
        need(path.is_dir(), "Vault is not a directory")
        return path


def hermes(*args, profile=NAME, capture=False, timeout=None):
    env = os.environ.copy()
    env.pop("HERMES_HOME", None)
    return run("hermes", "-p", profile, *args, capture=capture, timeout=timeout, env=env)


def yaml_config(path):
    import yaml
    config = yaml.safe_load(safe_path(path).read_text()) or {}
    need(isinstance(config, dict), "Invalid Hermes YAML config")
    return config


def write_config(path, config):
    import yaml
    atomic(path, yaml.safe_dump(config, sort_keys=False, allow_unicode=True).encode())


def route_ok(config):
    path = REPO/"integrations/hermes/zarzor-context-prefetch/__init__.py"
    spec = importlib.util.spec_from_file_location("gpt_memory_prefetch_guard", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.local_route(MODEL, config, os.environ)


def new_local_config(config):
    config["model"] = {"default": MODEL, "provider": "custom", "base_url": URL + "/v1",
                       "api_key": "no-key", "api_mode": "chat_completions", "context_length": CTX}
    config["fallback_providers"] = []
    config.pop("fallback_model", None)
    # New profile only: auxiliary inference follows main rather than remote auto-routing.
    auxiliary = config.get("auxiliary") or {}
    need(isinstance(auxiliary, dict), "Unexpected auxiliary settings")
    for task in ("vision", "approval", "compression", "title_generation", "mcp", "background_review", "curator", "triage_specifier"):
        auxiliary[task] = {"provider": "main", "model": "", "base_url": "", "api_key": "", "fallback_chain": []}
    config["auxiliary"] = auxiliary
    config["mcp_servers"] = {}
    return config


def ensure_hermes():
    fresh = not (HOME/".hermes").exists() and not executable("hermes")
    if not executable("hermes"):
        upstream_install("Hermes Agent", "https://hermesagent.com/install.sh", "bash", "--non-interactive")
    need(executable("hermes"), "Hermes executable not found; reopen terminal or check ~/.local/bin")
    # Captured ACP launcher explicitly uses this standard installation path.
    need((BIN/"hermes").is_file() and os.access(BIN/"hermes", os.X_OK),
         "ACP launcher expects an executable ~/.local/bin/hermes; install Hermes with its official user installer")
    run("hermes", "--version")
    config = PROFILE/"config.yaml"
    created = not PROFILE.exists()
    if created:
        hermes("profile", "create", NAME, "--no-credentials", profile="default")
        need(config.is_file(), "Profile creation did not produce config.yaml")
        write_config(config, new_local_config(yaml_config(config)))
    need(config.is_file(), "Existing profile is incomplete")
    need(route_ok(yaml_config(config)), "Existing Hermes profile is not configured for the local compatibility alias; refusing to replace it. See setup guide.")
    if fresh:
        default_cfg = HOME/".hermes/config.yaml"
        if default_cfg.is_file():
            write_config(default_cfg, new_local_config(yaml_config(default_cfg)))
        else:
            write_config(default_cfg, new_local_config({}))
    print("Hermes: dedicated local profile ready")
    return created, fresh


def mcp_config(config_path, servers, profile=NAME, new=False):
    config = yaml_config(config_path)
    existing = config.setdefault("mcp_servers", {})
    need(isinstance(existing, dict), "MCP settings must be a mapping")
    for name, script in servers.items():
        args = [str(APP/script), "--serve"]
        if name in existing:
            entry = existing[name]
            need(isinstance(entry, dict) and entry.get("command") in (PY, "python3")
                 and entry.get("args") == args and entry.get("enabled", True) is not False,
                 f"Existing MCP server {name} differs or is disabled; review manually")
            continue
        if new:
            existing[name] = {"command": PY, "args": args, "enabled": True}
        else:
            # Hermes owns changes to a pre-existing config; keep unrelated settings/filters.
            hermes("mcp", "add", name, "--command", PY, "--args", *args, profile=profile, timeout=120)
            entry = yaml_config(config_path).get("mcp_servers", {}).get(name, {})
            need(entry.get("args") == args and entry.get("enabled", True) is not False,
                 f"MCP registration declined or incomplete: {name}")
    if new:
        write_config(config_path, config)
    for name in servers:
        hermes("mcp", "test", name, profile=profile, timeout=90)


def guidance(path, skill_root):
    data = (REPO/"examples/agent-instructions.md").read_text()
    path = safe_path(path)
    original = path.read_bytes() if path.exists() else b""
    if MARKER.encode() not in original:
        put_missing(path.with_name(path.name+".gpt-memory-original"), original)
        block = ("\n\n<!-- "+MARKER+" -->\n"+data+"\n<!-- END "+MARKER+" -->\n").encode()
        # Do not overwrite an existing persona; append only the managed block.
        with path.open("ab") as handle:
            handle.write(block)
    skill = skill_root/"gpt-memory/SKILL.md"
    if not put_missing(skill, (REPO/"skills/gpt-memory/SKILL.md").read_bytes()):
        print("Preserved existing skill:", skill)


def codex_setup():
    if not executable("codex"):
        print("Codex not installed; optional. Install it separately and rerun.")
        return
    if not confirm("Connect installed Codex to shared memory?"):
        return
    data = json.loads(run("codex", "mcp", "list", "--json", capture=True, timeout=60))
    need(isinstance(data, list), "Unexpected Codex MCP listing; configure manually")
    names = {item["name"]: item for item in data if isinstance(item, dict) and "name" in item}
    servers = {"zarzor-obsidian-memory":"brain.py", "zarzor-knowledge-search":"knowledge-search.py"}
    for name, script in servers.items():
        args = [str(APP/script), "--serve"]
        if name in names:
            transport = names[name].get("transport", {})
            need(transport.get("command") in (PY, "python3") and transport.get("args")==args
                 and names[name].get("enabled", True) is not False, f"Existing Codex MCP {name} differs; review manually")
        else:
            run("codex", "mcp", "add", name, "--", PY, *args)
    guidance(HOME/".codex/AGENTS.md", HOME/".agents/skills")
    print("Codex configured; restart it before using the tools.")


def github_release(repo):
    with urllib.request.urlopen("https://api.github.com/repos/"+repo+"/releases/latest", timeout=30) as r:
        body = json.load(r)
    need(not body.get("draft") and not body.get("prerelease"), "Expected stable release")
    return {a["name"]: a["browser_download_url"] for a in body["assets"]}


def select_obsidian_asset(assets, arch, prefer_deb):
    """Choose exactly one official asset for this architecture.

    Debian/Ubuntu can use an AppImage when that release has no matching deb.
    A failed or ambiguous deb install is not a reason to silently switch.
    """
    arch = {"amd64": "x86_64", "arm64": "aarch64"}.get(arch, arch)
    need(arch in ("x86_64", "aarch64"),
         "Unsupported desktop architecture for automatic Obsidian install")
    suffix = "amd64" if arch == "x86_64" else "arm64"
    if prefer_deb:
        candidates = [(n, u) for n, u in assets.items()
                      if re.fullmatch(r"obsidian_[0-9]+(?:\.[0-9]+)+_" + suffix + r"\.deb", n, re.I)]
        need(len(candidates) <= 1, "Ambiguous official Obsidian .deb; install manually")
        if candidates:
            return "deb", *candidates[0]

    # Upstream's unsuffixed AppImage is x86_64; ARM64 has an explicit suffix.
    # Do not assume an arbitrary non-ARM64 AppImage is x86_64.
    variant = (r"(?:[-_](?:amd64|x86_64|x64))?" if arch == "x86_64"
               else r"[-_](?:arm64|aarch64)")
    candidates = [(n, u) for n, u in assets.items()
                  if re.fullmatch(r"Obsidian-[0-9]+(?:\.[0-9]+)+" + variant + r"\.AppImage", n, re.I)]
    need(len(candidates) == 1,
         f"Could not identify exactly one official Obsidian AppImage for {arch}; "
         "install manually from https://obsidian.md/download")
    return "appimage", *candidates[0]


def ensure_obsidian():
    if executable("obsidian"):
        print("Obsidian: installed native executable")
        if executable("flatpak"):
            result = subprocess.run(["flatpak","info","md.obsidian.Obsidian"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if result.returncode == 0:
                print("Native and Flatpak coexist; use native for ACP.")
        return True
    if executable("flatpak") and subprocess.run(["flatpak","info","md.obsidian.Obsidian"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0:
        print("Flatpak Obsidian detected. A native install is recommended for launching host Hermes via ACP.")
    # On Arch use the native distribution package; elsewhere prefer official native .deb or AppImage.
    if executable("pacman"):
        need(confirm("Install native Obsidian with pacman?"), "Obsidian installation declined")
        run("sudo", "pacman", "-S", "--needed", "obsidian")
        return True
    arch = platform.machine()
    arch = {"amd64": "x86_64", "arm64": "aarch64"}.get(arch, arch)
    need(arch in ("x86_64", "aarch64"), "Unsupported desktop architecture for automatic Obsidian install")
    need(confirm("Download official native Obsidian release?"), "Obsidian installation declined")
    assets = github_release("obsidianmd/obsidian-releases")
    prefer_deb = bool(executable("apt-get"))
    kind, filename, url = select_obsidian_asset(assets, arch, prefer_deb)
    if kind == "deb":
        with tempfile.TemporaryDirectory(prefix="gpt-memory-obsidian-") as tmp:
            # apt's sandbox user needs access to the downloaded package.
            os.chmod(tmp,0o755)
            path=Path(tmp)/filename
            download(url,path)
            path.chmod(0o644)
            run("sudo","apt-get","install",path)
    else:
        if prefer_deb:
            print(f"No matching Obsidian .deb for {arch}; using {filename} instead.")
        target=HOME/".local/opt/obsidian/Obsidian.AppImage"
        safe_path(target).parent.mkdir(parents=True,exist_ok=True)
        need(not target.exists(), "AppImage already exists without launcher; review manually")
        with tempfile.TemporaryDirectory(prefix="gpt-memory-obsidian-") as tmp:
            path=Path(tmp)/"Obsidian.AppImage"
            download(url, path)
            put_missing(target,path.read_bytes(),0o700)
        put_missing(BIN/"obsidian", b'#!/bin/sh\nexec "$HOME/.local/opt/obsidian/Obsidian.AppImage" "$@"\n',0o700)
        put_missing(HOME/".local/share/applications/gpt-memory-obsidian.desktop",
                    ("[Desktop Entry]\nType=Application\nName=Obsidian\nExec="+str(BIN/"obsidian")+"\nTerminal=false\nCategories=Office;\n").encode(),0o644)
    return True


def agent_client(vault):
    dest = safe_path(vault/".obsidian/plugins/agent-client")
    if dest.exists():
        print("Agent Client directory already exists; preserved.")
        if not all((dest/f).is_file() for f in ("manifest.json", "main.js")):
            print("WARNING: existing plugin appears incomplete; reinstall via Obsidian Settings.")
        return
    if not confirm("Download the official Agent Client community plugin into your selected vault?"):
        return
    assets=github_release("RAIT-09/obsidian-agent-client")
    with tempfile.TemporaryDirectory(prefix="gpt-memory-agent-client-") as tmp:
        staging=Path(tmp)
        for filename in ("manifest.json","main.js","styles.css"):
            if filename not in assets and filename=="styles.css":
                continue
            need(filename in assets, f"Release is missing {filename}")
            download(assets[filename],staging/filename)
        need(json.loads((staging/"manifest.json").read_text()).get("id")=="agent-client", "Unexpected plugin ID")
        need(not dest.exists(), "Agent Client appeared during download; preserving it")
        for f in staging.iterdir():
            put_missing(dest/f.name, f.read_bytes())
    print("Agent Client files installed. Enable this community plugin yourself in Obsidian.")


def acp_probe(vault):
    """Exercise the actual stdio protocol without inference or file edits."""
    env=os.environ.copy()
    env.pop("HERMES_HOME",None)
    with tempfile.TemporaryFile() as errors:
        proc=subprocess.Popen([str(BIN/"zarzor-obsidian-acp")],stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE,stderr=errors,cwd=vault,env=env)
        selector=selectors.DefaultSelector()
        selector.register(proc.stdout,selectors.EVENT_READ)
        buffer=b""
        def request(ident,method,params):
            nonlocal buffer
            message={"jsonrpc":"2.0","id":ident,"method":method,"params":params}
            proc.stdin.write((json.dumps(message)+"\n").encode())
            proc.stdin.flush()
            until=time.monotonic()+90
            while time.monotonic()<until:
                while b"\n" in buffer:
                    line,buffer=buffer.split(b"\n",1)
                    obj=json.loads(line)
                    if obj.get("id")==ident:
                        need("result" in obj, f"ACP {method} returned an error")
                        return obj["result"]
                if not selector.select(max(0,until-time.monotonic())):
                    break
                chunk=os.read(proc.stdout.fileno(),65536)
                need(chunk,"ACP closed its stdout unexpectedly")
                buffer+=chunk
                need(len(buffer)<=2*1024*1024,"ACP response exceeds diagnostic limit")
            raise RuntimeError(f"ACP {method} timeout")
        try:
            init=request(1,"initialize",{"protocolVersion":1,"clientCapabilities":{},
                                         "clientInfo":{"name":"gpt-memory-setup","version":"1.0"}})
            need(init.get("protocolVersion")==1,"ACP protocol 1 not negotiated")
            session=request(2,"session/new",{"cwd":str(vault),"mcpServers":[]})
            need(session.get("sessionId"),"ACP session not created")
            chosen=(session.get("models") or {}).get("currentModelId")
            if not chosen:
                chosen=next((x.get("currentValue") for x in session.get("configOptions",[]) if x.get("id")=="model"),None)
            need(isinstance(chosen,str) and (chosen==MODEL or chosen.endswith(":"+MODEL)),
                 "ACP did not select the configured local model")
            print("PASS: ACP initialize, session/new and local model selection (no inference)")
        finally:
            selector.close()
            proc.stdin.close()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()


def enable_services(capture):
    if not executable("systemctl"):
        print("systemd unavailable; timers and sync worker were not enabled.")
        return
    # Unit templates already installed by exporter.
    run("systemctl","--user","daemon-reload")
    if confirm("Enable daily wiki ingestion, backups and weekly integrity/synthesis timers?"):
        run("systemctl","--user","enable","--now",*[f"zarzor-brain-{job}.timer" for job in ("ingest","backup","weekly")])
    if capture and confirm("Start the local ChatGPT archive worker now?"):
        run("systemctl","--user","enable","--now","zarzor-chatgpt-sync.service")
    run("systemctl","--user","list-timers","zarzor-brain-*","--no-pager")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check",action="store_true",help="Verify repository and show setup requirements without installation")
    args=parser.parse_args()
    os.umask(0o077)
    run(PY,"-B",REPO/"gpt-memory-export.py","--verify","--repo",REPO)
    if args.check:
        print("Repository verified. Interactive installation requires native Linux, Python 3, Git, curl, and a local desktop session.")
        return
    need(os.geteuid()!=0 and platform.system()=="Linux","Run as your normal Linux desktop user")
    need(sys.version_info >= (3,10),"Python 3.10+ required")
    need(Path(os.environ.get("XDG_DATA_HOME",str(APP.parent)))==APP.parent and
         Path(os.environ.get("XDG_CONFIG_HOME",str(CFG)))==CFG,
         "This snapshot's CLI launchers require standard ~/.local/share and ~/.config paths")
    print("\nGPT MEMORY | Local-first shared AI brain\nExisting files, credentials and memory are preserved; no cloud account is linked automatically.")
    if importlib.util.find_spec("yaml") is None:
        packages(["python-yaml"],["python3-yaml"],["python3-pyyaml"])
    vault=choose_vault()
    ensure_ollama()
    choose_model()
    created, fresh = ensure_hermes()
    capture=confirm("Opt in to local ChatGPT browser capture? Rendered messages are stored in a private local SQLite archive",False)
    command=[PY,"-B",REPO/"gpt-memory-export.py","--install-runtime","--repo",REPO,"--vault",vault]
    if capture:
        command.append("--browser-hosts")
    run(*command)
    safe_path(HOME/".local/state/zarzor-ai-brain").mkdir(parents=True,exist_ok=True,mode=0o700)
    servers={"zarzor-hermes-memory":"hermes-memory-adapter.py","zarzor-knowledge-search":"knowledge-search.py"}
    if capture:
        run(PY,APP/"chatgpt-sync/sync.py","--status")
        servers["zarzor-chatgpt-archive"]="sync-tools.py"
    mcp_config(PROFILE/"config.yaml",servers,new=created)
    guidance(PROFILE/"SOUL.md", PROFILE/"skills")
    hermes("plugins","enable","zarzor-context-prefetch",timeout=90)
    hermes("acp","--check",timeout=90)
    if confirm("Verify the actual ACP handshake and local session creation (no inference)?"):
        acp_probe(vault)
    # Existing default profile is not silently changed or given raw archives.
    default_cfg=HOME/".hermes/config.yaml"
    if default_cfg.is_file() and route_ok(yaml_config(default_cfg)):
        if fresh or confirm("Also link the existing local default Hermes profile (for the model-selector CLI)?"):
            mcp_config(default_cfg,{k:v for k,v in servers.items() if k!="zarzor-chatgpt-archive"},profile="default",new=fresh)
            guidance(HOME/".hermes/SOUL.md",HOME/".hermes/skills")
    codex_setup()
    ensure_obsidian()
    agent_client(vault)
    enable_services(capture)
    run(PY,APP/"maintenance/compiler.py","--self-test")
    if confirm("Run a real local 64K-context model smoke test? This loads the model into RAM/VRAM",False):
        response=ollama("/api/chat",{"model":MODEL,"messages":[{"role":"user","content":"Reply with only READY."}],"stream":False,"keep_alive":0,"options":{"num_ctx":CTX,"num_predict":32}},timeout=300)
        need(response.get("message",{}).get("content","").strip()=="READY","Model did not return READY; investigate before trusting inference")
        print("PASS: Ollama inference")
    print("\nSetup components installed and MCP/ACP checks completed.")
    print("Vault:",vault)
    print("Open Obsidian -> Open folder as vault -> select the path above.")
    print("Settings -> Community plugins -> trust/enable Agent Client (install via Browse if not downloaded).")
    print("In Agent Client add a custom agent named GPT Memory, executable:",BIN/"zarzor-obsidian-acp")
    print("Leave arguments empty, keep edit approvals on Default, start a new chat and select",MODEL)
    if capture:
        print("Chrome/Chromium/Brave: Extensions -> Developer mode -> Load unpacked:",APP/"chatgpt-sync/extension")
        print("Keep the browser open on a conversation to capture rendered text.")
    print("CLI: hermes -p zarzor-obsidian   |   Optional cloud: hermes-select (separate OAuth profile)")
    print("If a running Hermes gateway predates these changes, restart it when idle; then start a fresh chat.")
    print("Manual finish and limitations: https://github.com/zarzorr69/gpt-memory/blob/main/examples/SETUP.md")
    if confirm("Launch Obsidian now?",False):
        subprocess.Popen(["obsidian"],start_new_session=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)


if __name__=="__main__":
    try:
        main()
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError, KeyboardInterrupt, EOFError) as exc:
        print("\nSTOP:",str(exc) or type(exc).__name__,file=sys.stderr)
        print("Completed steps are retained. Resolve the issue and rerun; existing files will not be silently overwritten.",file=sys.stderr)
        sys.exit(1)
