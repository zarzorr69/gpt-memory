const HOST='io.zarzor.chatgpt_sync';
let flushing=false;
const setBadge=(text)=>chrome.action.setBadgeText({text}).catch(()=>{});
const native=(data)=>chrome.runtime.sendNativeMessage(HOST,data);
const hash=async(s)=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(s))),x=>x.toString(16).padStart(2,'0')).join('');
async function flush(){
 if(flushing)return; flushing=true;
 try {
   const all=await chrome.storage.local.get(null);
   for(const [k,event] of Object.entries(all)){
     if(!k.startsWith('queue:'))continue;
     const res=await native({op:'capture',event});
     if(!res?.ok)throw new Error('Local archive refused record');
     await chrome.storage.local.remove(k);
   }
   await setBadge('');
 }catch(e){await setBadge('!');}finally{flushing=false;}
}
chrome.runtime.onMessage.addListener((msg,sender,reply)=>{
 if(msg?.type!=='capture')return false;
 (async()=>{
  try {
   const u=new URL(sender.url||'');const e=msg.event;
   if(u.origin!=='https://chatgpt.com'||sender.frameId!==0||!u.pathname.match(/(?:^|\/)c\/([a-zA-Z0-9-]{8,100})(?:\/|$)/)||u.pathname.match(/(?:^|\/)c\/([a-zA-Z0-9-]{8,100})(?:\/|$)/)[1]!==e.cid)throw Error('Invalid origin');
   const bytes=new TextEncoder().encode(e.text||'').length;
   if(bytes>8*1024*1024)throw Error('Message exceeds 8 MiB; manual archive needed');
   const key='queue:'+await hash(JSON.stringify([e.cid,e.mid,e.role,e.text]));
   await chrome.storage.local.set({[key]:e});
   reply({ok:true}); void flush();
  }catch(e){void setBadge('!');reply({ok:false,error:String(e.message)});}
 })(); return true;
});
chrome.alarms.onAlarm.addListener(a=>{if(a.name==='zarzor-retry')void flush();});
async function start(){await chrome.storage.local.setAccessLevel({accessLevel:'TRUSTED_CONTEXTS'});await chrome.alarms.create('zarzor-retry',{periodInMinutes:1});void flush();}
chrome.runtime.onInstalled.addListener(start);chrome.runtime.onStartup.addListener(start);void start();

// Counts only, never log conversation text or IDs.
chrome.runtime.onMessage.addListener((msg,sender,reply)=>{
 if(msg?.type!=='capture-diagnostics')return false;
 (async()=>{
  try{
   const u=new URL(sender.url||'');
   if(u.origin!=='https://chatgpt.com'||sender.frameId!==0||!/(?:^|\/)c\/[a-zA-Z0-9-]{8,100}(?:\/|$)/.test(u.pathname))throw Error('Invalid diagnostic origin');
   const d=msg.diagnostic||{};const counts={};
   for(const k of ['turns','user','assistant','unresolvedUser','queued','failed','streamingSkipped'])if(Number.isInteger(d[k])&&d[k]>=0)counts[k]=d[k];
   const mode=['semantic-transcript','legacy-main','no-transcript','capture-error'].includes(d.mode)?d.mode:'unknown';
   const all=await chrome.storage.local.get(null);
   const status={version:'1.1.0',mode,...counts,queueDepth:Object.keys(all).filter(k=>k.startsWith('queue:')).length,updated:new Date().toISOString()};
   await chrome.storage.local.set({'capture-status':status});
   console.info('Zarzor capture status',status);reply({ok:true});
  }catch(e){reply({ok:false});}
 })();return true;
});
