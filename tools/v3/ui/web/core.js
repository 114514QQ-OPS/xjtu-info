const $=s=>document.querySelector(s),panel=$('#panel'),q=$('#query')
const paths={
 home:'M3 3h7v8H3z M14 3h7v5h-7z M14 12h7v9h-7z M3 15h7v6H3z',
 announce:'M3 9h5l12-5v15L8 14H3a1 1 0 0 1-1-1v-3q0-1 1-1 M8 9v5M5 14l2 6h3l-1.5-5',
 jobs:'M4 7h16q2 0 2 2v10q0 2-2 2H4q-2 0-2-2V9q0-2 2-2 M8 7V4q0-1 1-1h6q1 0 1 1v3M2 12q10 4 20 0M12 13v3',
 save:'M5 21V5q0-2 2-2h10q2 0 2 2v16l-7-4.5z',
 cal:'M5 5h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V7q0-2 2-2 M7 2v5m10-5v5M3 10h18M8 14h.1M12 14h.1M16 14h.1M8 17h.1M12 17h.1',
 doc:'M6 2h8l5 5v13q0 2-2 2H6q-2 0-2-2V4q0-2 2-2zM13 2v6h6M8 12h7M8 16h5',
 inbox:'M3 13 6 4h12l3 9v6q0 1-1 1H4q-1 0-1-1z M3 13h5l2 3h4l2-3h5',
 search:'M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0M16 16l5 5',
 campus:'M2 8 12 2l10 6v1H2zM5 12v6M10 12v6M14 12v6M19 12v6M2 21h20',
 left:'M15 6l-6 6 6 6',right:'M9 6l6 6-6 6',down:'M6 9l6 6 6-6',close:'M5 5l14 14M19 5 5 19',out:'M6 18 19 5M6 5h13v13',
 clock:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M12 6v6l4 2',
 contest:'M6 3h12v5q0 7-6 7T6 8zM6 5H2v2q0 5 6 5m10-7h4v2q0 5-6 5M12 15v4m-5 2h10M10 19h4',
 grad:'M2 9 12 4l10 5-10 5zM5 11v5q7 6 14 0v-5M22 9v7',
 exam:'M8 4H5q-1 0-1 1v15q0 1 1 1h14q1 0 1-1V5q0-1-1-1h-3M9 2h6v4H9z M8 14l3 3 5-6',
 check:'M4 12l5 5L20 6',list:'M4 5h16M4 12h16M4 19h16'
}
const icon=(k,n=20)=>`<svg aria-hidden="true" width="${n}" height="${n}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[k]}"/></svg>`
const logo='<svg aria-hidden="true" width="30" height="30" viewBox="0 0 34 34"><path fill="#2F60DE" d="M1 5l14 6v21L1 26z"/><path fill="#709AFF" d="M17 11l16-7v21l-16 7z"/><path fill="#204ECC" d="M17 10l10-9v21L17 32z"/></svg>'
const esc=v=>String(v??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const pages={opps:'机会中心',soon:'近三天日程',tasks:'我的追踪',school:'学生通知',jobs:'招聘岗位',agenda:'日程日历',saved:'我的收藏',latest:'最新发布',find:'搜索结果',links:'常用入口'}
const categories={exam:'考试报名',contest:'学科竞赛',grad:'升学深造'}

Object.assign(paths,{
 compass:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M16.5 7.5l-2.9 6.1-6.1 2.9 2.9-6.1z',
 settings:'M3 6h4m4 0h10M3 17h11m4 0h3M11 6a2 2 0 1 1-4 0 2 2 0 1 1 4 0m7 11a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
 tasks:'M4 6l2 2 3-4m3 2h9M4 16l2 2 3-4m3 2h9',
 copy:'M9 8h12v13H9zM5 16H3V3h12v2',
 sort:'M4 6h16M6 12h12m-9 6h6'
})
const personal=()=>tasks().filter(x=>x.type==='personal')
const statusName={todo:'待处理',applied:'已报名',sent:'已投递',done:'已完成'}
const aliasKeys=new Map()
const keysFor=x=>aliasKeys.get(x.id)||[x.id]
const stable=x=>keysFor(x)[0]
function uniqueRecords(items){
 const seen=new Set()
 return items.filter(x=>{const key=stable(x);if(seen.has(key))return false;seen.add(key);return true})
}
const storeKey='xjtu.workspace.v1'
let temporary=false
function load(k,f){
 try{return JSON.parse(localStorage.getItem(k)||'null')??f}catch{return f}
}
let state=load(storeKey,{})
if(!state||typeof state!=='object'||Array.isArray(state))state={}
for(const key of ['tracks','snap','reads','pref','filters'])if(!state[key]||typeof state[key]!=='object')state[key]={}
if(!Array.isArray(state.history))state.history=[]
if(!state.migrated&&(!nativeApp||legacy.ready)){
 const old=nativeApp?legacy.favs:load('xjtu.favs.v1',{})
 for(const [id,v] of Object.entries(old||{})){
  if(!validID(id)||v?.id!==id||!v.title||typeof v.title!=='string')continue
  if(!state.snap[id]){
   const item={id,title:v.title,fav:true,events:isDay(v.deadline)?[[v.deadline,'','相关日期']]:[]}
   for(const k of ['url','summary','salary','require','jobcat','source','category','group'])if(typeof v[k]==='string')item[k]=v[k]
   item.audience=Array.isArray(v.audience)?v.audience.filter(x=>typeof x==='string'):[]
   state.snap[id]=item
  }else state.snap[id].fav=true
 }
 state.school=state.school||(nativeApp?legacy.school:stored('xjtu-info.school'))||'xjtu'
 state.migrated=true
 try{localStorage.setItem(storeKey,JSON.stringify(state))}catch{temporary=true}
}
function save(){
 try{localStorage.setItem(storeKey,JSON.stringify(state));temporary=false}
 catch{temporary=true;toast('浏览器未能保存，请导出备份')}
}
const schoolQuery=new URLSearchParams(location.search)
let school=D.schools.find(s=>s.code===(schoolQuery.get('school')||schoolQuery.get('s')||state.school||'xjtu')) || D.schools[0]
let page=schoolQuery.has('school')||schoolQuery.has('s')?'school':'opps',filter={},limit=30,latestTab='',month=D.date.slice(0,7),selected='',all=[],byId=new Map()
const savedIds=()=>[...new Set(Object.keys(state.snap).filter(k=>state.snap[k].fav).map(k=>aliasKeys.get(k)?.[0]||k))]
const fav=x=>keysFor(x).some(k=>state.snap[k]?.fav)
const status=x=>keysFor(x).map(k=>state.tracks[k]).find(Boolean)||''
const done=x=>status(x)==='done'
const tasks=()=>uniqueRecords(Object.keys(state.tracks).map(id=>byId.get(id)).filter(Boolean))
const activeTasks=()=>tasks().filter(x=>!done(x))
const current=()=>D.notices[school.code]||[]
let dirs=[...D.exam,...D.contest,...D.grad]
function capture(x){
 let {uid,index,event,detailEvent,archived,...v}=x
 if(!state.snap[x.id])state.snap[x.id]={...v,fav:false}
}
function prune(x){
 for(const id of keysFor(x))if(!state.snap[id]?.fav&&!state.tracks[id])delete state.snap[id]
}
function add(items,type,sc=''){
 for(const x of items){
  const original=byId.get(x.id)
  // Keep notice attachments and editorial opportunity details in their own views.
  // Both rows still reference the same stable ID for personal state.
  if(original&&!(type==='project'&&original.type==='school')){x.uid=original.uid;continue}
  x.type=type;x.sc=sc||x.school_code||'';x.uid=all.length
  x.index=[x.title,x.short,x.firm,x.source,x.jobcat,x.subcat,x.category,x.py,x.kind,...(x.cities||[]),categories[type],x.group,x.brief,x.require,x.summary,schoolName(x),x.opptype,x.opp_title,x.line,x.mini,x.keywords,x.who,...(x.tags||[])].filter(Boolean).join(' ').toLowerCase()
  x.events=x.events||[];x.cities=x.cities||[]
  all.push(x);byId.set(x.id,x)
 }
}
function loadSaved(){
 for(const [id,v] of Object.entries(state.snap)){
  if(byId.has(id)||!v.title)continue
  const type=v.type||({'就业':'jobs','考试':'exam','竞赛':'contest','升学':'grad'})[v.group]||'school'
  add([{...v,id,archived:type!=='personal'}],type,v.sc||'')
 }
}
function indexData(){
for(const s of D.schools)add(D.notices[s.code]||[],'school',s.code)
for(const k of ['jobs',...Object.keys(categories)])add(D[k],k)
add([...D.projects,...(D.follow_up||[])],'project')
D.projects=D.projects.map(x=>byId.get(x.id))
loadSaved()
aliasKeys.clear()
const urls=new Map()
for(const x of all){
 if(!['project','school'].includes(x.type)||!x.url)continue
 const original=x.related_project_id?byId.get(x.related_project_id):null
 const key=(original?.school_code||original?.sc||x.school_code||x.sc||'')+'\n'+(original?.url||x.url).trim()
 const group=urls.get(key)||[]
 group.push(x);urls.set(key,group)
}
for(const group of urls.values()){
 if(group.length<2||!group.some(x=>x.type==='project'))continue
 const ids=[...new Set(group.map(x=>x.id))]
 for(const id of ids)aliasKeys.set(id,ids)
}
}
indexData()
const byNewest=(a,b)=>(b.published_at||'').localeCompare(a.published_at||'')
const liveJobs=()=>D.jobs.filter(x=>!closed(x))
const latest=()=>[...current(),...liveJobs()].filter(x=>x.published_at&&!retained(x)).sort(byNewest)
const short=d=>d?d.slice(5).replace('-','.'):'' 
const day=d=>Number(d.slice(5,7))+'月'+Number(d.slice(8))+'日'
const week=d=>'周'+'日一二三四五六'[new Date(d).getUTCDay()]
const diff=d=>Math.round((Date.parse(d)-Date.parse(D.date))/86400000)
const published=d=>!d?'未注明':diff(d)===0?'今天':diff(d)===-1?'昨天':short(d)
const title=x=>x.short||x.title.replace(/^关于(.+)的通知$/,'$1')
function schoolName(x){return D.schools.find(s=>s.code===(x.school_code||x.sc))?.name||''}
const source=x=>x.firm||x.source||x.category||x.group
const view=()=>!['opps','school'].includes(page)&&q.value.trim()?'find':page
function drawSide(){
 const counts={jobs:liveJobs().length,tasks:activeTasks().length||'',saved:savedIds().length||''}
 const brand=`<button class="brand" data-go="opps">${logo}大学生信息网</button>`
 const picker='<span class="edition">陕西高校</span>'
 const nav=['opps','school','jobs','agenda','tasks','saved'].map((k,i)=>`<button data-go="${k}" class="${view()===k?'active':''}">${icon(['compass','announce','jobs','cal','tasks','save'][i],19)}<span class="wide">${pages[k]}</span><span class="compact">${['机会','通知','岗位','日历','追踪','收藏'][i]}</span><small>${counts[k]??''}</small></button>`).join('')
 const entry=Object.entries(categories).map(([k,n])=>`<button data-book="${k}" class="${view()==='links'&&filter.type===k?'active':''}">${icon(k,19)}${n}</button>`).join('')
 $('#side').innerHTML=`<div class="identity">${brand}${picker}</div><nav>${nav}</nav><div class="resources"><button class="section-link" data-go="links">常用入口 ${icon('right',14)}</button>${entry}</div>`
 $('.stamp').innerHTML=icon('clock',15)+'数据 '+snapshot.replaceAll('-','.')+(!embedded?'<a class="link apk" href="app/xjtu-info.apk" download>安卓版</a>':'')
}
const bar=(title,go,label,extra='')=>`<div class="bar"><h2>${icon(go==='agenda'?'cal':'inbox',21)}${title}</h2>${extra}<button class="link" data-go="${go}">${label}${icon('right',16)}</button></div>`
function tabs(map,v,key){return '<div class="tabs">'+Object.entries(map).map(([k,n])=>`<button class="${k===v?'on':''}" aria-pressed="${k===v}" data-tab="${key}" data-val="${k}">${n}</button>`).join('')+'</div>'}
function dropdown(key,label,items){
 return `<select aria-label="${label}" data-select="${key}"><option value="">${label}</option>${[...new Set(items.filter(Boolean))].map(s=>`<option ${filter[key]===s?'selected':''} value="${esc(s)}">${esc(s)}</option>`).join('')}</select>`
}
const empty=(title,more='')=>`<div class="empty"><b>${title}</b><p>${more}</p><button class="secondary" data-go="opps">返回机会中心</button></div>`
function show(html,dialogType="detail"){
 panel.className=dialogType
 document.body.append($('#feedback'));$('#feedback').classList.remove('show');panel.innerHTML=html
 const title=panel.querySelector('h2')
 if(title)title.innerHTML='<span>'+esc(title.textContent)+'</span>'
 if(!panel.open){panel.showModal();panel.querySelector('[data-close]').focus()}
 panel.scrollTop=0
}
const topLine=label=>`<div class="head"><small>${esc(label)}</small><button aria-label="关闭" data-close>${icon('close')}</button></div>`
function ext(url,name,cl=''){
 if(!/^https?:\/\//i.test(url||''))return ''
 return `<a class="${cl}" href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(name)}${icon('out',16)}</a>`
}
