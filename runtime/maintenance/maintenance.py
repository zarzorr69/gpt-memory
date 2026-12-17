#!/usr/bin/env python3
"""Audit Zarzor wiki imports and optionally schedule local ingestion and backups."""
import argparse, contextlib, datetime as dt, fcntl, hashlib, importlib.util, json, os, pathlib, shutil, subprocess, sys, tarfile, tempfile
P=pathlib.Path
APP=P(os.environ.get('XDG_DATA_HOME',P.home()/'.local/share'))/'zarzor-ai-brain'
EXPECTED='ChatGPT-Context-2026-12-08'
NAMES=['01-working-preferences','02-desktop-environment','03-desktop-troubleshooting','04-homelab','05-homelab-reliability','06-zarzysseus-workflow','07-zarzysseus-acceptance','08-odysseus-runtime','09-formaforge','10-quickswitch','11-self-hosted-apps','12-ai-brain-current','13-windows-gaming']

def need(ok,msg):
    if not ok: raise RuntimeError(msg)

def load(path):
    spec=importlib.util.spec_from_file_location('zarzor_compiler',path)
    need(spec is not None and spec.loader is not None,'Cannot load compiler')
    mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    for key in ('safe','paths','read','sources','SECRET','run','MODEL'):
        need(hasattr(mod,key),f'Incompatible compiler: missing {key}')
    need(mod.MODEL=='hermes-instruct:8b','Unexpected compiler model; review before use')
    return mod

def roots(mod):
    v=P(json.loads((APP/'config.json').read_text())['vault']); b=v/'AI-Brain'; w=b/'08-Wiki'
    need(v.is_absolute() and v.is_dir(),'Vault unavailable')
    if v.is_relative_to(P('/mnt/hdd')): need(os.path.ismount('/mnt/hdd'),'/mnt/hdd is not mounted')
    for p in (b/'06-System/System-Map.md',w/'index.md'):
        need(mod.safe(v,p).is_file(),f'Missing {p}')
    return v,b,w

def audit(mod,v,b,w):
    ok=0
    for name in NAMES:
        p=b/'00-Inbox'/EXPECTED/(name+'.md')
        try:
            body=mod.read(v,p); raw,page,_=mod.paths(v,w,p,body)
            if not page.exists(): print('PENDING',name); continue
            need(mod.read(v,raw).endswith('\n---\n'+body),'Snapshot content mismatch')
            summary=mod.read(v,page)
            need(mod.link(v,raw) in summary,'Summary missing source link')
            print('COMPILED',name); ok+=1
        except (RuntimeError,OSError,ValueError) as e: print('REVIEW',name,str(e))
    print(f'Historical export verified: {ok}/{len(NAMES)}')
    return ok==len(NAMES)

@contextlib.contextmanager
def lock():
    with (APP/'wiki.lock').open('a') as f:
        fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield

def ingest(mod,v,b,w):
    # The original compiler provides filtering, local endpoint and versioned snapshots.
    with lock():
        return mod.run(v,b,w,argparse.Namespace(ingest=True,include_inbox=False,limit=20))

def backup(mod,v,b,w,dest):
    dest=dest.expanduser().resolve()
    need(not dest.is_relative_to(v.resolve()),'Backup must be outside vault')
    if v.is_relative_to(P('/mnt/hdd')): need(not dest.is_relative_to(P('/mnt/hdd')),'Backup must be on another drive')
    dest.mkdir(mode=0o700,parents=True,exist_ok=True); os.chmod(dest,0o700)
    stamp=dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    final=dest/f'ai-brain-{stamp}.tar.gz'
    fd,tmp=tempfile.mkstemp(prefix='.incomplete-',dir=dest); os.close(fd)
    try:
        with lock():
            roots(mod)
            def filt(info):
                need(not info.issym() and not info.islnk(),f'Symlink/hardlink in backup: {info.name}')
                need(info.isdir() or info.isfile(),f'Non-regular backup item: {info.name}')
                return info
            with tarfile.open(tmp,'w:gz') as t: t.add(b,arcname='AI-Brain',filter=filt)
            with tarfile.open(tmp,'r:gz') as t:
                names=set()
                for m in t:
                    names.add(m.name)
                    if m.isfile():
                        with t.extractfile(m) as f:
                            while f.read(1024*1024): pass
                need('AI-Brain/06-System/System-Map.md' in names,'Backup marker missing')
            with open(tmp,'rb') as f: os.fsync(f.fileno())
            os.replace(tmp,final)
        old=sorted((p for p in dest.glob('ai-brain-*.tar.gz') if p.is_file() and not p.is_symlink()),reverse=True)
        for p in old[14:]: p.unlink()
        print('Backup:',final)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def atomic(path,data):
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix='.zarzor-')
    try:
        with os.fdopen(fd,'wb') as f: f.write(data)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def install(compiler,dest):
    need(shutil.which('systemctl'),'systemctl not available')
    subprocess.run(['systemctl','--user','show-environment'],stdout=subprocess.DEVNULL,check=True)
    units=P.home()/'.config/systemd/user'; units.mkdir(parents=True,exist_ok=True)
    stable=APP/'maintenance'; stable.mkdir(mode=0o700,exist_ok=True)
    py=stable/'maintenance.py'; co=stable/'compiler.py'
    def esc(s): return '"'+str(s).replace('\\','\\\\').replace('"','\\"').replace('%','%%').replace('$','$$')+'"'
    cmd=' '.join(map(esc,[sys.executable,py,'--compiler',co,'--backup-dir',dest]))
    files={py:P(__file__).read_bytes(),co:compiler.read_bytes()}
    for name,action,cal in [('ingest','--ingest','*-*-* 21:00:00'),('backup','--backup','*-*-* 23:00:00')]:
        base='zarzor-brain-'+name
        files[units/(base+'.service')]=f'[Unit]\nDescription=Zarzor AI Brain {name}\n\n[Service]\nType=oneshot\nExecStart={cmd} {action}\nNice=10\nUMask=0077\nTimeoutStartSec=45min\n'.encode()
        files[units/(base+'.timer')]=f'[Unit]\nDescription=Daily Zarzor AI Brain {name}\n\n[Timer]\nOnCalendar={cal}\nPersistent=false\n\n[Install]\nWantedBy=timers.target\n'.encode()
    # Refuse to replace unrelated or locally modified units. Stable scripts may be refreshed.
    for p,data in files.items():
        if p.parent==units and p.exists(): need(p.read_bytes()==data,f'Existing different unit: {p}; inspect manually')
    for p,data in files.items():
        if not p.exists() or p.read_bytes()!=data: atomic(p,data)
    subprocess.run(['systemctl','--user','daemon-reload'],check=True)
    subprocess.run(['systemctl','--user','enable','--now','zarzor-brain-ingest.timer','zarzor-brain-backup.timer'],check=True)
    print('Enabled daily ingestion 21:00 and backup 23:00 (system local time; no missed-run catch-up).')

def main():
    a=argparse.ArgumentParser(description=__doc__); g=a.add_mutually_exclusive_group(required=True)
    for name in ('audit','ingest','backup','install'): g.add_argument('--'+name,action='store_true')
    a.add_argument('--compiler',type=P,default=P.home()/'Downloads/zarzor-llm-wiki.py'); a.add_argument('--backup-dir',type=P,default=APP/'vault-backups'); args=a.parse_args()
    need(os.geteuid()!=0,'Run without sudo')
    compiler=args.compiler.expanduser().resolve(); mod=load(compiler); v,b,w=roots(mod)
    if args.audit: return 0 if audit(mod,v,b,w) else 1
    if args.ingest: return 1 if ingest(mod,v,b,w) else 0
    if args.backup: backup(mod,v,b,w,args.backup_dir); return 0
    need(audit(mod,v,b,w),'Complete historical import audit before enabling timers')
    install(compiler,args.backup_dir.expanduser().resolve()); return 0
if __name__=='__main__':
    try: sys.exit(main())
    except (RuntimeError,OSError,ValueError,subprocess.CalledProcessError) as e: print('ERROR:',e,file=sys.stderr); sys.exit(1)
