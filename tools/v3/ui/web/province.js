let pickerMode='notice'
let opportunitySchool=''
let schoolSearchLevel=''
let campusOptions=[]

// A new download or a successful homepage request does not re-verify a notice.
function retained(x){
 if(x.stale)return true
 if(x.type==='school'||x.verified_at!==undefined)return !x.verified_at||x.verified_at!==D.date
 return false
}
function verificationText(x){
 if(!retained(x))return ''
 return x.verified_at?'上次核验 '+x.verified_at:'上次资料，核验日期未知'
}
function noticeCounts(s){
 const rows=D.notices[s.code]||[],cached=rows.filter(retained).length
 return {count:rows.length,cached,verified:rows.length-cached}
}
function statusOf(s){
 const status=String(s.source_status||'')
 const {count,cached}=noticeCounts(s)
 if(count&&count===cached)return 'stale'
 if(s.stale||['stale','cached','retained'].includes(status))return 'stale'
 if(['failed','error','unreachable','blocked','unavailable'].includes(status))return 'failed'
 if(['pending','unknown','unverified','not_connected'].includes(status))return 'pending'
 if(['ready','ok','verified','empty','live','active'].includes(status)||s.ok)return 'ready'
 return 'pending'
}
function sourceLabel(s){
 const {count,cached}=noticeCounts(s)
 if(s.archive_only)return '仅有历史资料 · '+count+' 条'
 return {ready:cached?count+' 条 · '+cached+' 条沿用':count+' 条通知',stale:'沿用 '+count+' 条',failed:'暂未读到栏目',pending:'待核实栏目'}[statusOf(s)]
}
function sourceDate(s){return String(s.fetched||'').slice(0,10)}
function schoolLevel(s){
 if(/本科/.test(s.level||''))return '本科'
 if(/专科|高职/.test(s.level||''))return '高职专科'
 return s.level||''
}
function campusTitle(code){
 if(code==='shared')return '共享招聘'
 if(code==='external')return '校外公开项目'
 return D.schools.find(s=>s.code===code)?.name||'全部院校'
}
function offerSchool(x){return x.school_code||x.sc||'shared'}
function schoolScopeButton(){
 const label=opportunitySchool?campusTitle(opportunitySchool):'全部院校'
 return '<button class="scope-button" data-pick="offer" title="按发布院校筛选机会">'+icon('campus',16)+'<span>'+esc(label)+'</span>'+icon('down',14)+'</button>'
}
function buildCampusOptions(){
 const counts=new Map()
 for(const x of offers)counts.set(offerSchool(x),(counts.get(offerSchool(x))||0)+1)
 return D.schools.map(s=>({code:s.code,name:s.name,city:s.city||'',level:schoolLevel(s),search:[s.name,s.short,s.city,s.code,s.py].filter(Boolean).join(' ').toLowerCase(),count:pickerMode==='offer'?(counts.get(s.code)||0):(D.notices[s.code]||[]).length,label:pickerMode==='offer'?(counts.get(s.code)||0)+' 项机会':sourceLabel(s)}))
}
function campusOption(code,name,meta,note,current){
 return '<button class="school-option" data-school="'+esc(code)+'"'+(current?' aria-current="true"':'')+'><span><b>'+esc(name)+'</b><small>'+esc(meta)+'</small></span><span class="school-note">'+esc(note)+(current?icon('check',15):'')+'</span></button>'
}
function filterSchools(){
 const input=panel.querySelector('#schoolSearch')
 if(!input)return
 const term=input.value.trim().toLowerCase()
 const words=term.split(/\s+/).filter(Boolean)
 const selected=pickerMode==='offer'?opportunitySchool:school.code
 const options=campusOptions.filter(s=>(!schoolSearchLevel||s.level===schoolSearchLevel)&&words.every(w=>s.search.includes(w)))
 let defaultRows=''
 if(pickerMode==='offer'&&!schoolSearchLevel){
  if(!term)defaultRows+=campusOption('','全部院校','全部收录来源',offers.length+' 项',!selected)
  for(const [code,desc] of [['external','省外高校或其他公开项目'],['shared','跨校共享的招聘来源']]){
   const count=offers.filter(x=>offerSchool(x)===code).length
   if(count&&words.every(w=>(campusTitle(code)+desc).includes(w)))defaultRows+=campusOption(code,campusTitle(code),desc,count+' 项',selected===code)
  }
 }
 const sorted=[...options].sort((a,b)=>Number(b.code===selected)-Number(a.code===selected)||Number(!!b.count)-Number(!!a.count))
 panel.querySelector('.school-result').textContent='匹配 '+options.length+' 所院校'
 panel.querySelector('.school-options').innerHTML=defaultRows+sorted.map(s=>campusOption(s.code,s.name,[s.level,s.city].filter(Boolean).join(' · '),s.label,s.code===selected)).join('')||'<p class="quiet no-schools">未找到匹配院校。可输入校名中的两个字或所在城市。</p>'
 for(const b of panel.querySelectorAll('[data-school-level]'))b.setAttribute('aria-pressed',b.dataset.schoolLevel===schoolSearchLevel)
}
function pick(mode='notice'){
 pickerMode=mode==='offer'?'offer':'notice'
 schoolSearchLevel=''
 campusOptions=buildCampusOptions()
 show(topLine(pickerMode==='offer'?'机会中心':'学生通知')+'<h2 id="paneltitle">'+(pickerMode==='offer'?'选择发布院校':'选择通知院校')+'</h2>'+
 '<label class="school-search">'+icon('search',18)+'<input id="schoolSearch" type="search" aria-label="搜索学校名称或城市" placeholder="输入校名、简称或城市" autocomplete="off"></label>'+
 '<div class="school-level">'+[['','全部'],['本科','本科'],['高职专科','高职专科']].map(([k,v])=>'<button data-school-level="'+k+'">'+v+'</button>').join('')+'<small class="school-result" role="status"></small></div><div class="school-options"></div>','selectschool')
 filterSchools();panel.querySelector('#schoolSearch').focus({preventScroll:true})
}
panel.addEventListener('input',e=>{if(e.target.id==='schoolSearch')filterSchools()})
panel.addEventListener('click',e=>{
 const b=e.target.closest('[data-school-level]')
 if(b){schoolSearchLevel=b.dataset.schoolLevel;filterSchools()}
})
function chooseSchool(code){
 if(pickerMode==='offer'&&page==='opps'){
  opportunitySchool=code;limit=30;panel.close();render();window.scrollTo(0,0)
  return
 }
 const selected=D.schools.find(s=>s.code===code)
 if(!selected)return
 school=selected;state.school=school.code;save()
 if(!embedded)history.replaceState(null,'',location.pathname+'?school='+encodeURIComponent(code))
 go('school')
}
function renderNotices(root){
 const items=current(),stage=statusOf(school),when=sourceDate(school)
 const channels=(school.sources||[]).filter(s=>s.status==='ok'||s.status==='verified')
 const column=channels.find(s=>s.url!==school.site&&/通知|教务|学生|学工|团委/.test(s.name)&&!/官网|登录/.test(s.name))
 const schoolLinks=column?ext(column.url,'校方来源','link'):school.site?ext(school.site,'学校官网','link'):''
 const heading='<section class="notice-scope"><div class="school-emblem">'+icon('campus',23)+'</div><div class="school-current"><h2>'+esc(school.name)+'</h2><small>'+esc([schoolLevel(school),school.city].filter(Boolean).join(' · '))+'</small></div><button class="scope-button" data-pick="notice">切换院校'+icon('down',15)+'</button></section>'
 const {verified,cached}=noticeCounts(school)
 const detail=stage==='ready'?(verified?'今日核验 '+verified+' 条'+(cached?' · 沿用 '+cached+' 条':''):'已读取学校公开页面'):stage==='stale'?'沿用上次资料'+(when?' · 最近核验 '+when:''):stage==='failed'?'本次未能读取栏目':'通知栏目待核实'
 const line='<div class="source-health"><span class="health-dot '+stage+'"></span><span>'+esc(detail)+'</span>'+schoolLinks+'</div>'
 if(!items.length){
  const emptyText=stage==='ready'?'本次未收录符合学生条件的通知。':stage==='stale'?'上次快照没有已收录的学生通知。':esc(school.source_note||'此校的学生通知暂时没有可展示的记录。')
  root.innerHTML=heading+line+'<div class="empty"><b>暂无已收录通知</b><p>'+emptyText+'</p><button class="secondary" data-pick="notice">选择其他院校</button></div>'
  return
 }
 const words=q.value.trim().toLowerCase().split(/\s+/).filter(Boolean)
 const order=filter.order==='日程优先'?compareDay:filter.order==='最新发布'?byNewest:(a,b)=>Number(retained(a))-Number(retained(b))||byNewest(a,b)
 const filtered=items.filter(x=>words.every(w=>x.index.includes(w))&&(!filter.category||x.category===filter.category)&&(!filter.read||!state.reads[x.id])).sort(order)
 const controls='<div class="filters notice-filters">'+dropdown('category','全部类别',items.map(x=>x.category))+dropdown('order','已核验优先',['最新发布','日程优先'])+tabs({'':'全部',unread:'未读'},filter.read||'','read')+'<small>'+filtered.length+' 条</small></div>'
 const records=controls+results(filtered)
 root.innerHTML=heading+line+(school.archive_only?'<p class="archive-note">近半年暂无收录。可展开查看过去一年发布的校方资料。</p><details class="archive-list"><summary>历史资料（'+items.length+' 条）</summary>'+records+'</details>':records)
}
