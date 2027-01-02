// A dialog can refer to a numeric row index. Never rebuild the index under it.
function applyPending(){
 if(!pendingFeed||panel.open)return
 const saved=rawFeed,schoolCode=school.code
 function replaceFeed(json){
  D=JSON.parse(json);snapshot=D.date;D.date=currentCN()
  school=D.schools.find(s=>s.code===schoolCode)||D.schools[0]
  all=[];byId.clear();indexData()
  dirs=[...D.exam,...D.contest,...D.grad]
  offers=offerList()
  render()
 }
 try{
  replaceFeed(pendingFeed);rawFeed=pendingFeed
  feedStatus='已同步数据版本 '+snapshot
  try{localStorage.setItem(cacheKey,rawFeed)}catch{feedStatus+='，本次更新未能缓存'}
 }catch{
  replaceFeed(saved);feedStatus='更新异常，沿用 '+snapshot
 }finally{pendingFeed=null;updateControls()}
}
panel.addEventListener('close',applyPending)
async function readPublic(file,manual){
 const c=new AbortController(),timer=setTimeout(()=>c.abort(),12000)
 try{
  const url=originRoot+file+(manual?'?check='+Date.now():'')
  const r=await fetch(url,{cache:'no-store',credentials:'omit',signal:c.signal,redirect:'error'})
  if(!r.ok)throw Error('unavailable')
  return await r.json()
 }finally{clearTimeout(timer)}
}
async function syncFeed(manual){
 try{
  const d=validateFeed(await readPublic('data/workspace-v3.json',manual))
  if(fresher({date:snapshot,generated_at:D.generated_at},d)){feedStatus='沿用较新的本机数据 '+snapshot;return}
  const json=JSON.stringify(d)
  if(json===rawFeed){feedStatus='数据版本 '+snapshot;return}
  pendingFeed=json
  if(panel.open)feedStatus='关闭弹窗后更新至 '+d.date
  applyPending()
 }catch{feedStatus='连接失败，沿用 '+snapshot}
 finally{finishInitialLink?.()}
}
let versionReply
window.campusUpdate=(code,ready)=>{
 if(!versionReply)return
 const done=versionReply;versionReply=null
 done({code,ready})
}
function checkNative(){
 return new Promise((resolve,reject)=>{
  const t=setTimeout(()=>{versionReply=null;reject()},25000)
  versionReply=v=>{clearTimeout(t);resolve(v)}
  if(prompt('campus:check','')!=='ok'){clearTimeout(t);versionReply=null;reject()}
 })
}
async function syncVersion(manual){
 try{
  if(nativeApp){
   const r=await checkNative()
   if(!Number.isInteger(r.code)||r.code<1)throw Error('version')
   androidUpdate=r.code>appCode
   uiReady=r.ready
   appStatus=androidUpdate?'有新版安装包':uiReady?'新版界面已验证':'应用已是最新版本'
  }else if(!standalone){
   const v=await readPublic('app/version.json',manual)
   if(!Number.isInteger(v.uiVersion))throw Error('version')
   uiReady=v.uiVersion>uiVersion
   appStatus=uiReady?'新版界面可用':'页面已是最新版本'
  }else appStatus='可从网站下载新版'
  if(androidUpdate||uiReady)toast(androidUpdate?'已有新版安装包，请在设置中下载':'新版界面已就绪，可在设置中启用')
 }catch{appStatus='暂时无法检查版本'}
}
async function sync(manual=false){
 if((standalone&&!manual)||busy||(!manual&&Date.now()-checkedAt<900000))return
 checkedAt=Date.now();busy=true;updateControls()
 await Promise.all([syncFeed(manual),syncVersion(manual)])
 busy=false;updateControls()
}
window.campusBack=()=>{
 if(panel.open){panel.close();return true}
 if(q.value){q.value='';search();return true}
 if(page!=='opps'){go('opps');return true}
 return false
}
document.addEventListener('visibilitychange',()=>{if(!document.hidden)sync()})
window.addEventListener('online',()=>{checkedAt=0;sync()})
sync()
