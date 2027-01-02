let timer,preSearch
function toast(message){
 const el=$('#feedback')
 if(panel.open)panel.append(el);else document.body.append(el)
 el.textContent=message;el.classList.add('show')
 clearTimeout(timer);timer=setTimeout(()=>el.classList.remove('show'),1900)
}
function recordQuery(){
 const term=q.value.trim().slice(0,100)
 if(term){state.history=[term,...state.history.filter(v=>v!==term)].slice(0,8);save()}
 $('#history').innerHTML=state.history.map(v=>'<option value="'+esc(v)+'"></option>').join('')
}
function updateItem(x,progress){
 if(progress===undefined){
  if(fav(x)){
   for(const id of keysFor(x))if(state.snap[id])state.snap[id].fav=false
  }else{capture(x);state.snap[x.id].fav=true}
 }else if(progress){
  for(const id of keysFor(x))delete state.tracks[id]
  capture(x);state.tracks[x.id]=progress
 }else for(const id of keysFor(x))delete state.tracks[id]
 prune(x);save();render()
 if(panel.open){
  const top=panel.scrollTop,opened=panel.querySelector('details[open]')
  detail(x)
  if(opened&&panel.querySelector('details'))panel.querySelector('details').open=true
  panel.scrollTop=top
  panel.querySelector(progress===undefined?'[data-save]':'[data-track="'+(progress||'todo')+'"]')?.focus({preventScroll:true})
 }else{
  document.querySelector('.mark[data-save="'+x.uid+'"]')?.focus({preventScroll:true})
  if(!temporary)toast(fav(x)?'已加入我的收藏':'已取消收藏')
 }
}
document.addEventListener('click',e=>{
 const b=e.target.closest('button');if(!b)return
 const a=b.dataset
 if('month' in a||'day' in a||'reset' in a)return handleCalendar(a)
 if('openDay' in a){go('agenda',a.calendarProject?{calendarProject:a.calendarProject}:{});month=a.openDay.slice(0,7);selected=a.openDay;render()}
 if('go' in a)go(a.go,a.go==='latest'&&latestTab?{type:latestTab}:undefined)
 if('quick' in a){
  if(a.quick==='opps')go('opps',hasProfile()?{mode:'mine'}:{})
  if(a.quick==='today')go('latest',{today:'1'})
  if(a.quick==='soon')go('soon')
  if(a.quick==='tasks')go('tasks',{status:'todo'})
 }
 if('pick' in a)pick(a.pick)
 if('new' in a)personalForm()
 if('edit' in a)personalForm(all[a.edit])
 if('delete' in a&&confirm('确认删除这条本机待办？')){
   const x=all[a.delete]
   if(x?.type==='personal'){
    delete state.tracks[x.id];delete state.snap[x.id];byId.delete(x.id);save();go('tasks')
   }
 }
 if('school' in a){chooseSchool(a.school);return}
 if('id' in a){
  const x=all[a.id]
  if(!x)return
  recordQuery()
  if(!embedded&&!panel.open){
   const url=new URL(location.href)
   if(x.type==='school')url.searchParams.set('school',x.school_code||x.sc||school.code)
   url.hash='id='+encodeURIComponent(x.id)
   history.pushState({campusDetail:true},'',url.href)
  }
  detail(x)
 }
 if('opAction' in a)offerAction(a,b)
 if('close' in a)panel.close()
 if('book' in a)go('links',{type:a.book})
 if('tab' in a){
  if(a.tab==='recent')latestTab=a.val;else filter[a.tab]=a.val
  limit=30;render()
 }
 if('load' in a){limit+=30;render()}
 if('save' in a)updateItem(all[a.save])
 if('track' in a)updateItem(all[a.target],a.track)
 if('clear' in a){filter=view()==='jobs'?{kind:'校园'}:{};if(['find','school'].includes(view()))q.value='';limit=30;render()}
 if('pref' in a){
   state.pref=Object.fromEntries(prefKeys.filter(k=>k in filter&&(filter[k]||k==='kind')).map(k=>[k,filter[k]]))
   save();render();if(!temporary)toast('已保存岗位筛选偏好')
 }
 if('restore' in a){filter=jobPref();limit=30;render()}
 if('default' in a){state.pref={};if(page==='jobs')filter=jobPref();save();render();settings();toast('已恢复校招与实习')}
 if('settings' in a)settings()
 if('check' in a)sync(true)
 if('restart' in a)location.reload()
 if('copy' in a)share(all[a.copy])
 if('ics' in a)calendarFile(a.ics)
 if('export' in a)backup()
 if('import' in a)$('#importer').click()
 if('history' in a){state.history=[];$('#history').innerHTML='';save();toast('已清空搜索记录')}
 if('subscribe' in a)copy(new URL((school.root?'':'data/'+school.code+'/')+'deadlines.ics',originRoot).href)
})
document.addEventListener('submit',e=>{
 if(e.target.id==='taskForm'){e.preventDefault();submitTask(e.target)}
})
document.addEventListener('change',async e=>{
 const el=e.target
 if(el.matches('[data-grade]')){proposed.grade=el.value;syncPreferenceControls(el.closest('.op-editor'))}
 if(el.matches('[data-sort-op]')){filter.sortBy=el.value;render();window.scrollTo(0,0)}
 if(el.matches('[data-select]')){
   filter[el.dataset.select]=el.value
   if(el.dataset.select==='jobcat')delete filter.subcat
   limit=30;render()
 }
 if(el.id==='importer'&&el.files[0]){
  try{
   if(el.files[0].size>6000000)throw Error()
   importBackup(JSON.parse(await el.files[0].text()))
  }catch{toast('导入失败，请检查备份格式和本机存储空间')}
  el.value=''
 }
})
function search(){
 if(['opps','school'].includes(page)){limit=30;render();window.scrollTo(0,0);return}
 if(q.value.trim()){
  if(!preSearch)preSearch=filter
  filter={}
 }else{filter=preSearch||filter;preSearch=null}
 limit=30;render();window.scrollTo(0,0)
}
q.addEventListener('input',search)
q.addEventListener('keydown',e=>{
 if(e.key==='Escape'){e.preventDefault();q.value='';q.blur();search()}
 if(e.key==='Enter'&&!e.isComposing){recordQuery();q.blur()}
})
document.addEventListener('keydown',e=>{
 if(e.key==='/'&&e.target!==q&&!panel.open&&!e.metaKey&&!e.ctrlKey){e.preventDefault();q.focus()}
})
panel.addEventListener('click',e=>{
 if(e.target===panel){
  let r=panel.getBoundingClientRect()
  if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)panel.close()
 }
})
panel.addEventListener('close',()=>{
 if(location.hash.startsWith('#id='))try{
  if(history.state?.campusDetail)history.back()
  else history.replaceState(null,'',location.href.split('#')[0])
 }catch{}
 render()
})
// Keep already shared links to notices merged into a single canonical entry.
const mergedNotices=new Map([['sx_c638bef2a0095a306d0b','sx_687d2609cb3600eb89a1']])
function openHash(){
 const key=new URLSearchParams(location.hash.slice(1)).get('id')
 if(!key)return
 const item=(page==='school'&&current().find(x=>x.id===key))||byId.get(key)||byId.get(mergedNotices.get(key))
 if(item)detail(item)
 else toast('当前数据中未找到这条信息')
}
window.addEventListener('hashchange',openHash)
window.addEventListener('popstate',()=>{
 if(panel.open&&!location.hash.startsWith('#id='))panel.close()
})
window.addEventListener('scroll',()=>{
 const strip=$('.op-sticky')
 if(strip)strip.classList.toggle('stuck',strip.getBoundingClientRect().top<1)
},{passive:true})
let clockMinute=timeCN()
function refreshClock(){
 if(document.hidden)return
 const previous=D.date
 D.date=currentCN()
 const now=timeCN()
 if(now===clockMinute&&previous===D.date)return
 const changed=previous!==D.date||clockMinute>now||all.some(x=>x.events.some(e=>e[0]===D.date&&[e[3],e[4],x.deadline_time].some(t=>t&&t>clockMinute&&t<=now)))
 clockMinute=now
 if(!changed)return
 if(!selected&&month===previous.slice(0,7))month=D.date.slice(0,7)
 offers=offerList()
 render()
}
document.addEventListener('visibilitychange',refreshClock)
setInterval(refreshClock,15000)
$('.settings').innerHTML=icon('settings',20)
$('#magnify').innerHTML=icon('search',19)
const shortSearch=matchMedia('(max-width:650px)')
function setSearchLabel(){
 q.placeholder=page==='opps'?(shortSearch.matches?'搜索机会':'搜索项目、单位或方向'):page==='school'?'搜索本校通知':(shortSearch.matches?'搜索通知和岗位':'搜索通知、岗位和考试')
 q.setAttribute('aria-label',q.placeholder)
 q.setAttribute('list',page==='opps'?'op-search-empty':'history')
}
setSearchLabel();shortSearch.addEventListener('change',setSearchLabel)
// Resolve a shared ID against the first checked feed, before a dialog can pin
// an obsolete numeric row. Ordinary visits and local files need no wait.
let finishInitialLink
function startInitialLink(){
 if(standalone||!new URLSearchParams(location.hash.slice(1)).get('id'))return openHash()
 const href=location.href,watch=new AbortController()
 const options={capture:true,signal:watch.signal}
 const loading='正在加载分享的内容…'
 const hint=setTimeout(()=>{toast(loading);clearTimeout(timer)},350)
 function stop(){
  watch.abort();clearTimeout(hint);finishInitialLink=null
  if($('#feedback').textContent===loading)$('#feedback').classList.remove('show')
 }
 function cancel(){
  stop()
  if(location.href===href)history.replaceState(null,'',href.split('#')[0])
 }
 // A later user choice wins, even if the user closes it before sync completes.
 document.addEventListener('click',e=>{
  if(e.target.closest('button,a,input,select,textarea'))cancel()
 },options)
 document.addEventListener('input',cancel,options)
 document.addEventListener('keydown',e=>{if(e.key==='Escape')cancel()},options)
 window.addEventListener('popstate',stop,options)
 window.addEventListener('hashchange',stop,options)
 finishInitialLink=()=>{
  stop()
  if(location.href===href&&!panel.open)openHash()
 }
}
recordQuery();render();startInitialLink()
