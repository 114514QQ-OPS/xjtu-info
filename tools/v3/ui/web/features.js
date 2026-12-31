function remaining(d){
 const n=diff(d)
 return n===0?'今天':n<0?'已过 '+(-n)+' 天':'还有 '+n+' 天'
}
function row(x,mode){
 const dir=!!categories[x.type],news=mode==='latest',due=mode==='agenda',full=mode==='full'
 const submitted=x.deadline&&['applied','sent'].includes(status(x))
 const e=due?x.event:(x.type==='project'?offerEvent(x):nextEvent(x))||(submitted?null:x.events.at(-1))
 const cities=x.cities||[],locationText=cities.length>4?cities.slice(0,3).join(' / ')+' 等 '+cities.length+' 城':cities.join(' / ')
 const kind=x.type==='project'?x.category:x.type==='personal'?'待办':dir?x.group:x.sc?'通知':x.kind||'招聘'
 const tone=kind==='实习'?'intern':x.type
 let meta='',heading=title(x),label=''
 if(full){
   meta=x.type==='project'?x.line:x.type==='personal'?'本机待办':x.type==='jobs'?[x.jobcat,x.subcat,locationText||'城市未注明'].filter(Boolean).join(' · '):
    dir?x.window:[schoolName(x),x.category==='其他'?'':x.category,x.published_at&&short(x.published_at)+' 发布',x.atts?.length&&x.atts.length+' 个附件'].filter(Boolean).join(' · ')
   if(x.archived)meta='已存档 · '+(meta||'')
   else if(retained(x))meta=['上次资料',x.verified_at&&short(x.verified_at)+' 核验',meta].filter(Boolean).join(' · ')
   if(e)label=short(e[0])+(eventBefore(e)?' 前 ':' ')+(x.type==='project'?milestone(e):e[2])
   else label=x.type==='project'?scheduleLabel(x):dir?x.category:x.published_at?published(x.published_at)+'发布':'日期未注明'
   if(submitted&&!e)label='暂无后续节点'
   else if(!dir&&x.type!=='personal'&&(closed(x)||['conflict','attachment','pending'].includes(x.date_status))&&!(status(x)&&e&&upcomingEvent(x,e)))label=scheduleLabel(x)
 }else if(due){
   heading=eventName(x)
   if(e[2]==='前办理')heading=title(x)
   if(view()==='agenda')meta=[e[2]==='答疑'||e[1]==='闭卷'||e[1]==='考查或开卷'?'':e[1],eventTime(e),e[5]||x.where].filter(Boolean).join(' · ')
   else if(e[3]&&e[2]!=='答疑')heading+=' '+e[3]
   label=e[2]==='前办理'?(diff(e[0])>0?'提前办理':'请核对原文'):remaining(e[0])
 }else label=published(x.published_at)
 const urgent=!!(e&&!news&&diff(e[0])>=0&&diff(e[0])<=3&&!done(x)&&(!closed(x)||status(x))&&upcomingEvent(x,e))
 const first=due?'<time title="'+esc(e[0])+'">'+short(e[0])+(e[2]==='前办理'?'前':'')+'</time>':'<span class="kind">'+esc(kind)+'</span>'
 const ico=dir?x.type:x.type==='jobs'?'jobs':x.type==='personal'?'tasks':'doc'
 const track=status(x)?'<span class="flag">'+progressText(x)+'</span>':''
 const who=dir?categories[x.type]:source(x)
 const bookmark=fav(x)?'取消收藏':'收藏'
 const action=x.type==='personal'?'<button class="mark" title="编辑待办" aria-label="编辑待办" data-edit="'+x.uid+'">'+icon('settings',17)+'</button>':
 '<button class="mark" title="'+bookmark+'" aria-label="'+bookmark+esc(x.title)+'" aria-pressed="'+fav(x)+'" data-save="'+x.uid+'">'+icon('save',18)+'</button>'
 return '<div class="entry '+tone+(urgent?' urgent':'')+(state.reads[x.id]?' read':'')+'">'+
 '<button class="info" data-id="'+x.uid+'" title="'+esc(x.title)+'">'+
 '<span class="first">'+first+'</span><span class="name">'+(due?'<i>'+icon(ico,17)+'</i>':'')+
 '<span class="headline"><span class="row-title">'+track+esc(heading)+'</span>'+(meta?'<small>'+esc(meta)+'</small>':'')+'</span></span>'+
 '<span class="source" title="'+esc(who)+'">'+esc(who)+'</span><span class="tag">'+esc(label)+'</span></button>'+
 action+'</div>'
}
function list(items,m){
 const labels=m==='agenda'?['日期','事项','来源','提醒']:m==='latest'?['类别','标题','来源','发布日期']:
 view()==='jobs'?['类型','岗位 / 方向与城市','招聘企业','时间']:['类别','标题','来源','时间 / 分类']
 return '<div class="list '+m+'"><div class="columns">'+labels.map(s=>'<span>'+s+'</span>').join('')+'</div>'+items.map(x=>row(x,m)).join('')+'</div>'
}
const typeTabs={'':'全部',school:'通知',jobs:'岗位'}
const recent=()=>latest().filter(x=>x.type==='school'||matchesJob(x,jobPref()))
const uniqueItems=arr=>arr.filter((x,i)=>arr.findIndex(y=>y.id===x.id)===i)
const prefKeys=['kind','city','jobcat','subcat','firm','order']
const jobKinds={'校园':'校招与实习','校招':'校招','实习':'实习','社招':'社招','':'全部'}
const prefText=()=>prefKeys.map(k=>k==='kind'?jobKinds[jobPref()[k]]:state.pref[k]).filter(Boolean).join(' · ')
function recruitment(){
 const jobs=liveJobs()
 let items=jobs.filter(x=>matchesJob(x,filter))
 if(filter.order==='截止优先')items.sort(compareDay)
 else if(filter.order==='本站新收录')items.sort((a,b)=>b.first_seen.localeCompare(a.first_seen)||byNewest(a,b))
 else items.sort(byNewest)
 const sorted=arr=>[...new Set(arr)].filter(Boolean).sort((a,b)=>a.localeCompare(b,'zh'))
 const sub=sorted(jobs.filter(x=>x.jobcat===filter.jobcat).map(x=>x.subcat))
 const tools='<div class="filters jobtabs">'+tabs(jobKinds,filter.kind??'校园','kind')+'<small>'+items.length+' / '+jobs.length+' 个岗位</small></div>'+
 '<div class="filters jobfilters">'+dropdown('jobcat','全部方向',sorted(jobs.map(x=>x.jobcat)))+(sub.length?dropdown('subcat','细分方向',sub):'')+dropdown('city','所有城市',sorted(jobs.flatMap(x=>x.cities)))+dropdown('firm','全部企业',sorted(jobs.map(x=>x.firm)))+dropdown('order','最新发布',['截止优先','本站新收录'])+
 '<button class="link" data-clear>重置</button><button class="secondary" data-pref>'+icon('settings',16)+'保存偏好</button></div>'
 const note=(Object.keys(state.pref).length?'已保存 '+esc(prefText())+'　<button class="link" data-restore>应用</button>　':'')+
 '优先显示截止日，收录时间和任职要求见详情。'
 return tools+'<p class="explain">'+note+'</p>'+results(items)
}
function results(items,mode='full'){
 return items.length?list(items.slice(0,limit),mode)+(items.length>limit?'<button class="secondary more" data-load>加载更多 · 剩余 '+(items.length-limit)+' 条</button>':''):
 '<div class="empty"><b>暂无匹配的内容</b><p>可调整筛选条件或搜索其他关键词。</p><button class="secondary" data-clear>清除筛选</button></div>'
}
function render(){
 const term=q.value.trim().toLowerCase(),v=view(),root=$('#content')
 drawSide()
 document.body.dataset.page=v
 const heading=v==='links'&&filter.type?categories[filter.type]:pages[v]
 $('#heading').textContent=heading
 $('.calendar').innerHTML='<span class="hi">'+(day(D.date)+' '+week(D.date))+'</span>'
 $('.calendar').disabled=false
 $('.calendar').title='打开日程日历'
 setSearchLabel()
 $('#planner').setAttribute('aria-label',v==='opps'?'推荐偏好与近期节点':'日程日历')
 document.title=heading+' · 大学生信息网'
 if(v==='agenda')plan()
 $('footer').innerHTML=('数据版本 '+snapshot)+'　具体安排以原文为准。 <button class="link" data-settings>来源与备份</button>'
 if(v==='opps'){renderOffers(root);return}
 if(v==='soon'){
   const items=uniqueItems(agenda()).filter(x=>diff(x.deadline)<3)
   root.innerHTML='<p class="explain">从 '+day(D.date)+' 起三天内的未完成事项，同一条目合并展示。</p>'+(items.length?list(items,'agenda'):empty('近三天暂无日程'))
   return
 }
 if(v==='school'){renderNotices(root);return}
 if(v==='agenda'){root.innerHTML=agendaList();return}
 if(v==='jobs'){root.innerHTML=recruitment();return}
 let items=[],tools='',caption='',mode='full'
 if(v==='find'){
   items=[...current(),...liveJobs(),...dirs,...extraProjects().filter(x=>!closed(x)||status(x))].filter(x=>term.split(/\s+/).every(w=>x.index.includes(w)))
 }else if(v==='latest'){
   items=recent().filter(x=>!filter.today||x.published_at===D.date)
   mode='latest'
   tools=tabs({'':'全部日期','1':'当天发布'},filter.today||'','today')
   caption='按来源公布的发布日期排序。岗位偏好为 '+prefText()
 }else if(v==='saved'){
   items=uniqueRecords(all.filter(fav)).sort(compareDay)
   if(!items.length){root.innerHTML=empty('还没有收藏','点条目右侧的书签，之后可以在这里找到。');return}
 }else if(v==='tasks'){
   items=tasks().filter(x=>!filter.status||filter.status===status(x)).sort((a,b)=>Number(done(a))-Number(done(b))||compareDay(a,b))
   tools=tabs({'':'全部',...statusName,applied:tasks().some(x=>progressText(x)==='已联系')?'已报名或联系':'已报名'},filter.status||'','status')+'<button class="secondary newtask" data-new>＋ 新建待办</button>'
   caption='跨学校保存在本机。打开条目可修改进度，日程日历会显示尚未完成的事项。'
   if(!tasks().length){root.innerHTML='<div class="empty"><b>还没有追踪事项</b><p>从通知、岗位或报名入口开始追踪，也可以自己新建待办。</p><button class="primary" data-new>＋ 新建待办</button></div>';return}
 }else if(v==='links'){
   items=dirs;tools=tabs({'':'全部',exam:'考试',contest:'竞赛',grad:'升学'},filter.type||'','type')
   caption='往年时间仅作参考。请通过官网确认本年度安排和报名条件。'
 }
 if(['latest','find','saved'].includes(v))tools=tabs({...typeTabs,...(v==='latest'?{}:{project:'机会',dir:'入口'})},filter.type||'','type')+tools
 items=uniqueRecords(items.filter(x=>!filter.type||(filter.type==='dir'?!!categories[x.type]:x.type===filter.type)))
 root.innerHTML='<div class="filters">'+tools+'<small>共 '+items.length+' 条</small></div>'+(caption?'<p class="explain">'+esc(caption)+'</p>':'')+results(items,mode)
}
function go(v,f){
 if(panel.open)panel.close()
 if(!embedded&&!location.hash&&v==='opps'&&location.search){
  const url=new URL(location.href)
  url.searchParams.delete('s');url.searchParams.delete('school')
  history.replaceState(null,'',url.href)
 }
 preSearch=null;selected='';month=D.date.slice(0,7);q.value='';page=v;filter=f||(v==='jobs'?jobPref():{});limit=30;latestTab='';render();window.scrollTo(0,0)
}
