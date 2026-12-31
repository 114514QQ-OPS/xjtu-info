const nativeApp=location.origin==='https://appassets.androidplatform.net'
const standalone=location.protocol==='file:'
const embedded=nativeApp||standalone
const remote='https://114514qq-ops.github.io/xjtu-info/'
const originRoot=embedded?remote:new URL('./',location.href).href
const apkUrl=originRoot+'app/xjtu-info.apk'
const cacheKey='xjtu.feed.v3'
const currentCN=()=>new Date(Date.now()+28800000).toISOString().slice(0,10)
const timeCN=()=>new Date(Date.now()+28800000).toISOString().slice(11,16)
const fresher=(a,b)=>a.date>b.date||a.date===b.date&&(a.generated_at||'')>(b.generated_at||'')
const isDay=v=>typeof v==='string'&&/^\d{4}-\d\d-\d\d$/.test(v)&&Number.isFinite(Date.parse(v))
function validateFeed(d){
 if(d?.schema!==3||!isDay(d.date)||!Array.isArray(d.schools)||!d.schools.length||!d.notices||typeof d.notices!=='object'||!Array.isArray(d.sources))throw Error('incomplete')
 const groups=[d.exam,d.contest,d.grad,d.jobs,d.projects,d.follow_up||[]]
 const codes=new Set()
 for(const x of d.schools){
  if(typeof x.code!=='string'||!/^[a-zA-Z0-9_-]{1,40}$/.test(x.code)||!validID(x.code)||codes.has(x.code)||typeof x.name!=='string')throw Error('school')
  codes.add(x.code)
  groups.push(d.notices[x.code]??=[])
 }
 for(const rows of groups){
  if(!Array.isArray(rows))throw Error('list')
  for(const x of rows){
   if(!validID(x?.id)||typeof x.title!=='string'||!Array.isArray(x.events)||x.events.some(e=>!Array.isArray(e)||e.length<3||!e.every(v=>typeof v==='string')||!isDay(e[0])))throw Error('item')
   for(const k of ['cities','tags','grades','prefer','audience','atts','res'])if(x[k]!=null&&!Array.isArray(x[k]))throw Error(k)
  }
 }
 return d
}
function validID(id){return typeof id==='string'&&/^[a-zA-Z0-9_-]{1,120}$/.test(id)&&!(id in Object.prototype)}
function stored(k){try{return localStorage.getItem(k)}catch{return null}}
let initial=validateFeed(@@DATA@@)
try{
 const cached=validateFeed(JSON.parse(stored(cacheKey)))
 if(fresher(cached,initial))initial=cached
}catch{}
let rawFeed=JSON.stringify(initial),snapshot=initial.date,D=initial
D.date=currentCN()
let legacy={}
if(nativeApp&&!load('xjtu.workspace.v1',{}).migrated){
 try{
  const row=await fetch('/legacy.json',{cache:'no-store'}).then(r=>r.json())
  legacy={school:row.school,favs:JSON.parse(row.favs||'{}'),ready:row.ready}
 }catch{legacy={ready:false}}
}
const buildInfo=nativeApp&&navigator.userAgent.match(/CampusAndroid\/([\d.]+)\/(\d+)/)
const appVersion=buildInfo?.[1]||'@@VERSION@@',appCode=Number(buildInfo?.[2])||@@CODE@@,uiVersion=@@UI@@
let feedStatus='数据版本 '+snapshot,appStatus='',pendingFeed=null,busy=false,checkedAt=0
let androidUpdate=false,uiReady=false
function updateSummary(){
 return [nativeApp?'安卓 '+appVersion:standalone?'离线版 '+appVersion:'网页版 '+appVersion,feedStatus,appStatus].filter(Boolean).join(' · ')
}
function updateButtons(){
 return '<div class="exports"><button class="secondary" data-check '+(busy?'disabled':'')+'>'+(busy?'正在检查…':'检查更新')+'</button>'+
 (uiReady?'<button class="primary" data-restart>启用新版界面</button>':'')+
 (!nativeApp||androidUpdate?ext(apkUrl,androidUpdate?'下载新版安装包':'下载安卓版','link'):'')+'</div>'
}
function updateControls(){
 const summary=$('#updateSummary'),buttons=$('#updateActions')
 if(summary)summary.textContent=updateSummary()
 if(buttons)buttons.innerHTML=updateButtons()
 $('.settings')?.classList.toggle('has-update',uiReady||androidUpdate)
}
function refreshSection(){
 return '<section><h3>版本与更新</h3><p id="updateSummary" role="status">'+esc(updateSummary())+'</p><div id="updateActions">'+updateButtons()+'</div></section>'
}
