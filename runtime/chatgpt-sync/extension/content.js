// Rendered conversation text only. No internal API, cookie, or remote access.
(()=>{
'use strict';
const VERSION='1.2.0';
const route=()=>location.pathname.match(/(?:^|\/)c\/([a-zA-Z0-9-]{8,100})(?:\/|$)/)?.[1];
const hash=async s=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(s))),x=>x.toString(16).padStart(2,'0')).join('');
const attr=(el,k)=>el?.getAttribute(k)||'';
const roles=['user','assistant'];
const forbidden='form,[contenteditable="true"],[data-chatgpt-composer],[data-markdown-copy="exclude"],nav,aside,[hidden],[aria-hidden="true"]';
const usable=n=>n?.isConnected&&!n.closest(forbidden);
const selector='[data-chatgpt-conversation-selection-target],[data-rail-chat-transcript="true"]';
const turnSelector='[data-turn-key],[data-content-search-turn-key],[data-virtualized-turn]';
function collect(cid){
 const roots=[...document.querySelectorAll(selector)].filter(n=>usable(n)&&(!attr(n,'data-chatgpt-conversation-selection-target')||attr(n,'data-chatgpt-conversation-selection-target')===cid));
 const root=roots.find(n=>attr(n,'data-chatgpt-conversation-selection-target')===cid)||roots[0]||document.querySelector('main');
 if(!root)return {mode:'no-transcript',items:[],turns:0,unknown:0};
 const keyed=[...root.querySelectorAll('[data-turn-key]')];
 const ord=new Map(keyed.map((n,i)=>[n,i]));
 const items=[],ids=new Set(); let unknown=0;
 function add(body,role,mid,unit){
  if(!roles.includes(role)||!usable(body))return false;
  const owner=body.closest('[data-chatgpt-selection-conversation-id]');
  if(owner&&attr(owner,'data-chatgpt-selection-conversation-id')!==cid)return false;
  const turn=body.closest(turnSelector)||unit||body;
  const keyedTurn=body.closest('[data-turn-key]');
  const state=body.closest('[data-talvt-turn-state]')||turn.querySelector('[data-talvt-turn-state]');
  if(role==='assistant'&&state&&attr(state,'data-talvt-turn-state')!=='complete')return false;
  const id=mid||attr(body,'data-message-id')||attr(body,'data-chatgpt-selection-message-id')||attr(body.closest('[data-chatgpt-selection-message-id]'),'data-chatgpt-selection-message-id')||attr(body,'data-dil-message-id')||attr(body,'data-dil-source-message-id')||attr(keyedTurn,'data-turn-key')||attr(turn,'data-content-search-turn-key');
  // Never invent an author or merge unrelated messages without a stable identity.
  if(!id||id.length>256)return false;
  const key=role+'|'+id;
  if(ids.has(key))return true;
  const text=body.innerText?.trim(); if(!text)return false;
  ids.add(key);items.push({body,role,mid:id,text,ordinal:ord.get(keyedTurn)??items.length});return true;
 }
 // Current interface: one response body per assistant message (not nested render blocks).
 for(const n of root.querySelectorAll('[data-response-body]')){
  if(n.parentElement?.closest('[data-response-body]'))continue;
  const unit=n.closest('[data-chatgpt-assistant-response]');
  if(!unit&&!n.querySelector('[data-markdown-text-style="assistant-message"]'))continue;
  add(n,'assistant',attr(n,'data-response-body'),unit);
 }
 // Current confirmed user wrappers, including mixed user/assistant turn containers.
 const userWrapper='[data-accepted-prompt-id], [class~="group/user-message"][data-chatgpt-search-message-ids]';
 const covered=new Set();
 for(const n of root.querySelectorAll(userWrapper)){
  if(n.parentElement?.closest(userWrapper)||!usable(n))continue;
  const turn=n.closest('[data-turn-key]');
  const unitKey=attr(n,'data-chatgpt-search-unit-key');
  const heading=n.parentElement?.querySelector('[data-conversation-role="user"]');
  if(!(n.classList.contains('group/user-message')||/(^|:)user$/.test(unitKey)||heading))continue;
  if(n.closest('[data-chatgpt-assistant-response],[data-response-body]')||n.querySelector('[data-chatgpt-assistant-response],[data-response-body],[data-conversation-role="assistant"]'))continue;
  if(turn)covered.add(turn);
  const mid=attr(n,'data-chatgpt-search-message-ids').split(/\s+/).filter(Boolean)[0]||attr(n,'data-accepted-prompt-id');
  const body=n.querySelector('[data-markdown-text-style="user-message"],[data-message-author-role="user"]')||n;
  // Attachment-only wrappers have no rendered message text; don't invent a message.
  if(!body.innerText?.trim())continue;
  if(!add(body,'user',mid,n))unknown++;
 }
 // Explicit user role markers only. Prefer actual user content over entire turn wrappers.
 for(const turn of keyed.length?keyed:root.querySelectorAll('[data-content-search-turn-key],[data-virtualized-turn]')){
  if(covered.has(turn))continue;
  const roleMarkers=[...turn.querySelectorAll('[data-conversation-role]')].map(n=>attr(n,'data-conversation-role'));
  const units=[...turn.querySelectorAll('[data-chatgpt-search-unit-key],[data-content-search-unit-key]')];
  const explicit=units.find(n=>/(^|:)user$/.test(attr(n,'data-chatgpt-search-unit-key')||attr(n,'data-content-search-unit-key')));
  const userStyle=turn.querySelector('[data-markdown-text-style="user-message"]');
  const userNode=turn.querySelector('[data-chatgpt-user-message],[data-chatgpt-user-query],[data-message-author-role="user"]');
  if(!explicit&&!userStyle&&!userNode&&!roleMarkers.includes('user'))continue;
  if(!explicit&&!userStyle&&!userNode&&roleMarkers.includes('assistant')){unknown++;continue;}
  const scope=explicit||userNode||turn;
  let body=userStyle&&scope.contains(userStyle)?userStyle:null;
  body=body||scope.querySelector('[data-markdown-text-style="user-message"],[data-message-author-role="user"]');
  body=body||scope.querySelector('[data-chatgpt-selection-message-id] [data-markdown-copy="contents"],[data-markdown-copy="contents"]');
  body=body||scope.querySelector('[data-chatgpt-selection-message-id]');
  if(!body&&userNode&&scope.contains(userNode))body=userNode;
  if(!body){
   const heading=scope.querySelector('[data-conversation-role="user"]');
   const siblings=heading?[...heading.parentElement.children].filter(n=>n!==heading&&usable(n)&&!n.matches('button,[role="button"],.turn-action-controls')&&n.innerText?.trim()):[];
   if(siblings.length===1&&!siblings[0].querySelector('[data-conversation-role="assistant"],[data-response-body]'))body=siblings[0];
  }
  // No whole-turn fallback: would capture controls or non-message text.
  if(!body){unknown++;continue;}
  const mid=attr(body.closest('[data-chatgpt-selection-message-id]'),'data-chatgpt-selection-message-id')||attr(body,'data-message-id')||attr(scope,'data-chatgpt-search-message-ids').split(/\s+/).filter(Boolean)[0]||attr(turn,'data-turn-key');
  add(body,'user',mid,scope);
 }
 // Legacy interface, plus explicit role/style fallbacks within a conversation root.
 for(const n of root.querySelectorAll('[data-message-author-role],[data-markdown-text-style="assistant-message"],[data-markdown-text-style="user-message"]')){
  if(n.closest('[data-response-body]'))continue;
  if(items.some(i=>i.body.contains(n)||n.contains(i.body)))continue;
  const role=attr(n,'data-message-author-role')||attr(n,'data-markdown-text-style').replace(/-message$/,'');
  if(!roles.includes(role))continue;
  add(n,role,'',n);
 }
 items.sort((a,b)=>a.body===b.body?0:(a.body.compareDocumentPosition(b.body)&Node.DOCUMENT_POSITION_FOLLOWING?-1:1));
 // Preserve current rendered ordering for layouts that lack stable turn wrappers.
 if(!keyed.length)items.forEach((n,i)=>n.ordinal=i);
 return {mode:roots.length?'semantic-transcript':'legacy-main',items,turns:keyed.length,unknown};
}
let lastCID='',seen=new Set(),busy=false,lastReport='',lastReportAt=0;
async function report(data){
 const key=JSON.stringify(data);if(key===lastReport&&Date.now()-lastReportAt<60000)return;
 lastReport=key;lastReportAt=Date.now();
 console.info('Zarzor Sync',data);
 try{await chrome.runtime.sendMessage({type:'capture-diagnostics',diagnostic:data});}catch(_){}
}
async function scan(){
 if(busy)return;const cid=route();if(!cid||location.search.includes('temporary-chat=true'))return;
 busy=true;
 try{
  if(lastCID!==cid){seen.clear();lastCID=cid;lastReport='';}
  const found=collect(cid);let queued=0,failed=0,skipped=0;
  const streaming=!!document.querySelector('[data-testid="stop-button"],button[aria-label="Stop generating"]');
  for(const item of found.items){
   if(route()!==cid)break;
   if(streaming&&item.role==='assistant'&&item===found.items.at(-1)){skipped++;continue;}
   const digest=await hash(item.text);
   if(route()!==cid||!item.body.isConnected||item.body.innerText?.trim()!==item.text)continue;
   const key=item.role+'|'+item.mid+'|'+digest;
   if(seen.has(key))continue;
   const result=await chrome.runtime.sendMessage({type:'capture',event:{cid,mid:item.mid,role:item.role,text:item.text,title:document.title.slice(0,4096),ordinal:item.ordinal,url:location.origin+'/c/'+cid}});
   if(!result?.ok){failed++;continue;}
   seen.add(key);queued++;
  }
  await report({version:VERSION,mode:found.mode,turns:found.turns,user:found.items.filter(n=>n.role==='user').length,assistant:found.items.filter(n=>n.role==='assistant').length,unresolvedUser:found.unknown,queued,failed,streamingSkipped:skipped});
 }catch(e){await report({version:VERSION,mode:'capture-error',error:String(e?.name||'Error')});}
 finally{busy=false;}
}
let timer;const schedule=()=>{clearTimeout(timer);timer=setTimeout(scan,2500);};
new MutationObserver(schedule).observe(document.documentElement,{subtree:true,childList:true,characterData:true,attributes:true,attributeFilter:['data-talvt-turn-state','data-response-body','data-turn-key']});
setInterval(scan,15000);window.addEventListener('pageshow',scan);window.addEventListener('scroll',schedule,true);scan();
})();
