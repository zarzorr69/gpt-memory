#!/usr/bin/env python3
"""Install a dedicated, identity-bound Hermes MCP entry point for Zarzor AI Brain."""
import argparse, copy, datetime, hashlib, io, json, os, pathlib, shlex, shutil, stat, subprocess, sys, tempfile
from collections.abc import MutableMapping
P=pathlib.Path
OLD='zarzor-obsidian-memory'; NEW='zarzor-hermes-memory'; TOOL='remember_hermes'
PYTHON='/usr/bin/python3'

def require(ok,msg):
    if not ok: raise RuntimeError(msg)
def read(p):
    require(p.is_file() and not p.is_symlink(),f'Expected regular file: {p}')
    return p.read_bytes()
def atomic(p,b,mode=0o600):
    fd,tmp=tempfile.mkstemp(prefix='.zarzor-adapter-',dir=p.parent)
    try:
        with os.fdopen(fd,'wb') as f:
            os.fchmod(f.fileno(),mode); f.write(b); f.flush(); os.fsync(f.fileno())
        os.replace(tmp,p)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)
def backend(app):
    p=app/'brain.py'; source=read(p)
    # Read and compile the exact source at every launch; never load a cached .pyc.
    ns={'__name__':'zarzor_backend_adapter','__file__':str(p)}
    exec(compile(source,str(p),'exec'),ns)
    require(all(k in ns for k in ('TOOLS','FUNCS','serve','get_config','remember','valid_root')),'Unexpected backend interface')
    schema=next(t for t in ns['TOOLS'] if t['name']=='remember')['inputSchema']
    require('hermes' in schema['properties']['agent']['enum'],'Backend does not advertise Hermes; run previous memory repair first.')
    conf=ns['get_config'](); vault,_=ns['valid_root'](conf)
    if vault.is_relative_to(P('/mnt/hdd')): require(os.path.ismount('/mnt/hdd'),'/mnt/hdd is not mounted; refusing fallback.')
    return ns,conf,hashlib.sha256(source).hexdigest()

def audit(app,event,**fields):
    # Only routing metadata; never log note bodies, prompts or credentials.
    p=app/'hermes-adapter-audit.jsonl'
    try:
        fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_APPEND|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
        try:
            if stat.S_ISREG(os.fstat(fd).st_mode):
                os.write(fd,(json.dumps(dict(time=datetime.datetime.now(datetime.timezone.utc).isoformat(),pid=os.getpid(),event=event,**fields))+'\n').encode())
        finally: os.close(fd)
    except OSError: pass

def serve(app):
    ns,conf,digest=backend(app)
    audit(app,'start',backend=str(app/'brain.py'),sha256=digest,server=NEW)
    t=next(t for t in ns['TOOLS'] if t['name']=='remember')
    t['name']=TOOL; t['description']='Save a concise durable fact or project handoff as Hermes. Identity is assigned by the server; do not supply an agent field. Required: title, content, project. Optional: kind.'
    t['inputSchema']['properties'].pop('agent'); t['inputSchema']['required'].remove('agent')
    original=ns['FUNCS'].pop('remember')
    def remember_hermes(c,title,content,project,kind='fact'):
        # Recheck mount availability on every write. Existing backend safety and dedupe stay in force.
        vault,_=ns['valid_root'](c)
        if vault.is_relative_to(P('/mnt/hdd')) and not os.path.ismount('/mnt/hdd'):
            raise ValueError('/mnt/hdd unavailable; no fallback vault used')
        try: result=original(c,title=title,content=content,project=project,agent='hermes',kind=kind)
        except (OSError,ValueError,TypeError):
            audit(app,'write_failed',tool=TOOL); raise
        audit(app,'write_ok',tool=TOOL,created=result['created'],path=result['path'],agent='hermes')
        # Deduplication is cross-agent; an existing identical note may have a different author.
        result['agent_requested_by_adapter']='hermes'
        return result
    ns['FUNCS'][TOOL]=remember_hermes
    # Distinct server identity in initialize response; retain original protocol implementation.
    ns['NAME']=NEW
    ns['serve'](conf)

def rpc(adapter,requests):
    data=[{'jsonrpc':'2.0','id':0,'method':'initialize','params':{'protocolVersion':'2025-03-26','capabilities':{},'clientInfo':{'name':'adapter-test','version':'1'}}},{'jsonrpc':'2.0','method':'notifications/initialized'}]
    data.extend(dict(jsonrpc='2.0',id=i,method=m,params=p) for i,(m,p) in enumerate(requests,1))
    p=subprocess.run([PYTHON,str(adapter),'--serve'],input=''.join(json.dumps(x)+'\n' for x in data),text=True,capture_output=True,timeout=45)
    require(p.returncode==0,'Adapter failed: '+p.stderr.strip()); out={x['id']:x for x in map(json.loads,p.stdout.splitlines())}
    require(out[0]['result']['serverInfo']['name']==NEW,'Wrong server identity')
    return [out[i]['result'] for i in range(1,len(data)-1)]
def call(adapter,name,**args):
    r=rpc(adapter,[('tools/call',{'name':name,'arguments':args})])[0]; result=json.loads(r['content'][0]['text'])
    require(not r.get('isError'),f'{name} failed: {result.get("error")}'); return result
def check(adapter,write=False):
    tools=rpc(adapter,[('tools/list',{})])[0]['tools']; names={t['name'] for t in tools}
    require(names=={'brain_status','recall','read_note',TOOL},f'Unexpected tool list: {names}')
    s=next(t['inputSchema'] for t in tools if t['name']==TOOL)
    require('agent' not in s['properties'] and set(s['required'])=={'title','content','project'},'Incorrect adapter schema')
    status=call(adapter,'brain_status'); print('PASS: dedicated server, four tools, no agent argument; vault:',status['vault'])
    if write:
        fields=dict(title='Hermes identity-bound adapter verification',content='The dedicated Hermes MCP adapter assigned the Hermes identity during direct protocol verification.',project='Zarzor AI Brain',kind='fact')
        a=call(adapter,TOOL,**fields); text=call(adapter,'read_note',path=a['path'])['text']; require('- Saved by: hermes' in text and fields['content'] in text,'Wrong stored identity or content')
        require(not call(adapter,TOOL,**fields)['created'],'Duplicate prevention failed')
        print('PASS: exact note read, Hermes attribution and deduplication:',a['path'])

def yaml_module(home):
    try:
        from ruamel.yaml import YAML
        return YAML
    except ImportError:
        require(os.environ.get('ZARZOR_ADAPTER_REEXEC')!='1','Hermes YAML module unavailable')
        candidates=list(home.glob('installs/*/environments/*/venv/bin/python'))+[home/'hermes-agent/venv/bin/python',home/'hermes-agent/.venv/bin/python']
        for p in candidates:
            if p.is_file() and subprocess.run([str(p),'-c','import ruamel.yaml'],capture_output=True).returncode==0:
                os.execve(str(p),[str(p),str(P(__file__).resolve()),*sys.argv[1:]],dict(os.environ,ZARZOR_ADAPTER_REEXEC='1'))
        raise RuntimeError('Hermes YAML runtime not found; no packages installed.')
def replace_toolset_refs(value):
    if isinstance(value,MutableMapping):
        for k,v in list(value.items()): value[k]=replace_toolset_refs(v)
    elif isinstance(value,list):
        for i,v in enumerate(value): value[i]=replace_toolset_refs(v)
    elif value==f'mcp-{OLD}': return f'mcp-{NEW}'
    return value

def install(args):
    require(os.geteuid()!=0,'Run as desktop user, not sudo')
    home=P(os.environ.get('HERMES_HOME',P.home()/'.hermes')).expanduser().resolve()
    app=P(os.environ.get('XDG_DATA_HOME',P.home()/'.local/share')).expanduser().resolve()/'zarzor-ai-brain'
    ns,conf,digest=backend(app); print('Backend:',app/'brain.py','\nSHA256:',digest,'\nVault:',conf['vault'])
    config=home/'config.yaml'; adapter=app/'hermes-memory-adapter.py'; soul=home/'SOUL.md'
    YAML=yaml_module(home); y=YAML(); y.preserve_quotes=True
    old=read(config); cfg=y.load(old.decode()); require(isinstance(cfg,MutableMapping),'Unexpected Hermes config')
    mcp=cfg.get('mcp_servers'); require(isinstance(mcp,MutableMapping) and OLD in mcp,'Existing Hermes registration not found; no changes made')
    prev=mcp[OLD]; require(isinstance(prev,MutableMapping),'Unexpected old MCP registration')
    print('Old Hermes registration command:',prev.get('command'),'args:',prev.get('args'))
    target={'command':PYTHON,'args':[str(adapter),'--serve'],'enabled':True,'lazy':False}
    if NEW in mcp:
        require(isinstance(mcp[NEW],MutableMapping) and mcp[NEW].get('command')==PYTHON and list(mcp[NEW].get('args',[]))==target['args'],'New server name already used by a different command')
    mcp[NEW]=target; prev['enabled']=False
    for k in ('toolsets','platform_toolsets'):
        if k in cfg: replace_toolset_refs(cfg[k])
    buf=io.StringIO(); y.dump(cfg,buf); new=buf.getvalue().encode()
    # Preserve persona, change only our managed bridge text, if it exists.
    updates={adapter:read(P(__file__).resolve()),config:new}
    if soul.is_file():
        raw=read(soul); text=raw.decode(); start='<!-- zarzor-hermes-bridge:start -->'; end='<!-- zarzor-hermes-bridge:end -->'
        if start in text and end in text:
            i=text.index(start); j=text.index(end,i); b=text[i:j].replace(OLD,NEW).replace('(brain_status, recall, read_note, remember)','(brain_status, recall, read_note, remember_hermes)').replace('using agent=hermes','using remember_hermes (server assigns identity; omit agent)')
            updates[soul]=(text[:i]+b+text[j:]).encode()
    print('New Hermes MCP:',NEW,'\nAdapter:',adapter,'\nOld Hermes MCP will be disabled, Codex untouched.')
    if not args.apply: print('Preview only. Run again with --apply.'); return
    backup=app/'backups'/('hermes-adapter-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')); backup.mkdir(parents=True,mode=0o700)
    records=[]
    for p,data in updates.items():
        existed=p.exists() or p.is_symlink(); original=read(p) if existed else None
        if original==data: continue
        b=backup/p.name; mode=stat.S_IMODE(p.stat().st_mode) if existed else 0o700
        if existed: atomic(b,original)
        records.append((p,b,original,data,mode))
    done=[]
    try:
        for p,b,original,data,mode in records:
            require((read(p) if p.exists() else None)==original,f'Concurrent change: {p}')
            atomic(p,data,mode); done.append((p,b,original,data,mode))
        check(adapter,False)
        # This invokes Hermes's own CLI against the configured registration, rather than just testing Python.
        res=subprocess.run(['hermes','mcp','test',NEW],timeout=60)
        require(res.returncode==0,'Hermes CLI MCP test returned failure')
        if args.verify_write: check(adapter,True)
    except BaseException:
        for p,b,original,data,mode in reversed(done):
            if read(p)==data:
                if original is None: p.unlink()
                else: atomic(p,original,mode)
        raise
    print('Backups:',backup,'\nRollback (close Hermes first):')
    for p,b,original,data,mode in records:
        if original is None: print('  rm -- '+shlex.quote(str(p)))
        else: print('  install -m '+format(mode,'o')+' '+shlex.quote(str(b))+' '+shlex.quote(str(p)))
    print('No provider, gateway, Codex or existing note changes. Start a new Hermes session with mcp-'+NEW+'.')

def main():
    a=argparse.ArgumentParser(description=__doc__); a.add_argument('--serve',action='store_true'); a.add_argument('--apply',action='store_true'); a.add_argument('--verify-write',action='store_true'); args=a.parse_args()
    if args.serve: serve(P(__file__).resolve().parent); return
    require(not args.verify_write or args.apply,'--verify-write requires --apply'); install(args)
if __name__=='__main__':
    try: main()
    except (Exception,KeyboardInterrupt) as e: print('ERROR:',e,file=sys.stderr); sys.exit(1)
