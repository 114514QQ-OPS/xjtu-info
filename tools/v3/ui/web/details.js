function detailsRows(rows){
 const entries=rows.filter(r=>r[1])
 return entries.length?'<dl>'+entries.map(([k,v])=>'<dt>'+esc(k)+'</dt><dd>'+esc(v)+'</dd>').join('')+'</dl>':''
}
function trackBar(x){
 return '<div class="tracking"><div><h3>我的进度</h3>'+(status(x)&&x.type!=='personal'?'<button class="link" data-track="" data-target="'+x.uid+'">取消追踪</button>':'<small>仅保存在本机</small>')+'</div><div class="choices">'+
 Object.entries(statusName).filter(([key])=>x.type!=='project'||x.opptype==='实习'||key!=='sent').map(([k,n])=>'<button aria-pressed="'+(status(x)===k)+'" data-track="'+k+'" data-target="'+x.uid+'">'+(status(x)===k?icon('check',14):'')+n+'</button>').join('')+'</div></div>'
}
function timePanel(x){
 if(!x.events.length)return ''
 return '<section class="keydates"><div><h3>关键时间</h3><button class="link" data-ics="'+x.uid+'">'+icon('cal',15)+'加入日历</button></div>'+x.events.map(e=>'<div class="session"><time>'+esc(e[0])+'</time><span>'+esc(e[2]==='前办理'?'学生须在此日期前办理':eventText(e))+'</span></div>').join('')+'</section>'
}
function personalForm(x){
 const date=x?.events[0]?.[0]||''
 show(topLine('仅保存在当前浏览器')+'<h2 id="paneltitle">'+(x?'编辑待办':'新建待办')+'</h2>'+
 '<form id="taskForm" data-current="'+(x?x.uid:'')+'"><label>待办事项<input name="subject" required maxlength="100" placeholder="例如，准备面试材料" value="'+esc(x?.title)+'"></label>'+
 '<label>计划日期（可选）<input type="date" name="due" min="2000-01-01" max="2099-12-31" value="'+esc(date)+'"></label>'+
 '<label>备注（可选）<textarea rows="3" maxlength="600" name="notes">'+esc(x?.summary)+'</textarea></label>'+
 '<div class="actions"><button class="primary" type="submit">保存待办</button><button type="button" class="secondary" data-close>取消</button>'+
 (x?'<button type="button" class="link" data-delete="'+x.uid+'">删除待办</button>':'')+'</div></form>','taskform')
 panel.querySelector('input').focus()
}
function submitTask(form){
 const x=all[form.dataset.current],data=new FormData(form),title=data.get('subject').trim(),d=data.get('due')
 if(!title){toast('请输入待办事项');return}
 const id=x?.id||'my_'+Date.now().toString(36)+'_'+Math.random().toString(36).slice(2,9)
 const item={type:'personal',id,title,summary:data.get('notes').trim(),events:d?[[d,'','计划']]:[],source:'个人',cities:[]}
 state.snap[id]=item
 state.tracks[id]=state.tracks[id]||'todo'
 if(x)Object.assign(x,item)
 else loadSaved()
 save();go('tasks')
}
function detail(x){
 if(!x)return
 if(x.type==='project'){offerDetail(x);return}
 if(x.type==='personal'){
   show(topLine('本机待办')+'<h2 id="paneltitle">'+esc(x.title)+'</h2>'+timePanel(x)+
   (x.summary?'<p class="notes">'+esc(x.summary)+'</p>':'')+trackBar(x)+
   '<div class="actions"><button class="secondary" data-edit="'+x.uid+'">编辑待办</button></div>')
   return
 }
 state.reads[x.id]=D.date
 save()
 const isJob=x.type==='jobs',dir=!!categories[x.type]
 const also=byId.get(x.related)
 const info=isJob?[
 ['工作城市',(x.cities||[]).join('、')||'未注明，请查看岗位原文'],
 ['岗位方向',[x.jobcat,x.subcat].filter(Boolean).join(' · ')],
 ['招聘类型',x.kind+(x.source_kind?'（依据岗位标题校正，来源分类为'+x.source_kind+'）':'')],
 ['薪酬',x.salary],['经验要求',x.need_exp?x.need_exp+' 年，详见原文':''],['发布日期',x.published_at||'来源未注明'],['投递截止',x.events.length?'':'来源未注明'],
 ['本站收录',x.first_seen==='2026-12-23'?'记录始于 2026-12-23':x.first_seen]
 ]:dir?[['参考时间',x.window],['适用年级',(x.audience||[]).join('、')],['类别',x.category]]:
 [['办理状态',x.date_status||x.deadline?scheduleLabel(x):''],['适用对象',x.who],['办理地点',x.where],['所需材料',x.material]]
 let sum=x.brief||x.summary||''
 if(isJob&&(x.excerpt||!sum||x.cities?.join(' · ')===sum||x.cities?.includes(sum)))sum=''
 if(!x.brief&&sum.length>=92&&!/[。！？…]$/.test(sum))sum=sum.replace(/[^。！？]+$/,'')||sum+'…'
 const attachments=[...(x.atts||[]),...(x.res||[])]
 const links=attachments.map(a=>ext(a.url,a.name||'查看资料')).join('')+(x.site_url&&x.site_url!==x.url?ext(x.site_url,'官方网站'):'')
 const download=x.action?ext(x.action[1],x.action[0],'primary'):''
 show(topLine([schoolName(x),source(x),!isJob&&x.published_at&&x.published_at+' 发布',x.stale&&('上次核实'+(x.verified_at?' '+x.verified_at:''))].filter(Boolean).join(' · '))+
 '<h2 id="paneltitle">'+esc(x.title)+'</h2>'+
 (x.opptype?recommendationNote(x):'')+
 (x.archived?'<p class="notice">本机存档，当前数据中已找不到此条目。请检查原文是否仍有效。</p>':'')+
 (sum?'<p class="summary">'+esc(sum)+'</p>':'')+
 timePanel(x)+detailsRows(info)+
 (x.note?'<p class="hint">'+esc(x.note)+'</p>':'')+
 (also?'<button class="link related" data-id="'+also.uid+'">相关通知 · '+esc(title(also))+icon('right',14)+'</button>':'')+
 (isJob&&x.require?'<section class="requirement"><h3>任职要求摘录</h3><p>'+esc(x.require)+'</p></section>':'')+
 trackBar(x)+
 (links?'<div class="links"><h3>'+(dir?'相关资料':'附件与资料')+'</h3>'+links+'</div>':'')+
 (x.tips?'<details><summary>准备建议</summary><p>'+esc(x.tips)+'</p></details>':'')+
 (x.excerpt?'<details><summary>'+(isJob?'查看岗位介绍':'查看原文摘录')+'</summary><p>'+esc(x.excerpt)+(x.excerpt.length>=(isJob?1100:650)?'…':'')+'</p></details>':'')+
 '<div class="actions">'+download+ext(x.url||x.register_url||x.site_url,x.sc?'查看原文':isJob?'岗位原文':'访问官网',download?'secondary':'primary')+
 '<button class="secondary" data-save="'+x.uid+'">'+icon('save',17)+(fav(x)?'取消收藏':'收藏')+'</button><button class="link" data-copy="'+x.uid+'">'+icon('copy',15)+'复制链接</button></div>')
}
function settings(){
 let stats=D.schools.map(s=>'<div class="stat"><span>'+esc(s.name)+'</span><small>'+esc(sourceLabel(s))+'</small></div>').join('')
 let sources=D.sources.map(s=>'<div class="stat"><span>'+esc(s.name)+'</span><small>采集 '+s.in+' · 收录 '+s.out+'</small></div>').join('')
 show(topLine('本机设置')+'<h2 id="paneltitle">偏好与数据</h2>'+
 refreshSection()+
 '<section><h3>机会偏好</h3><p>'+esc([state.profile.grade,...state.profile.tags].filter(Boolean).join(' · ')||'未设置')+'</p><button class="link" data-op-action="profile">设置年级和兴趣 '+icon('right',14)+'</button></section>'+
 '<section><h3>岗位偏好</h3><p>'+esc(prefText())+'</p><button class="link" data-go="jobs">调整筛选 '+icon('right',14)+'</button>　<button class="link" data-default>恢复默认</button></section>'+
 '<section><h3>本机记录</h3><p>已收藏 '+savedIds().length+' 条，追踪 '+tasks().length+' 项。换设备或清除数据前请先备份。导入时会合并收藏和追踪，同一事项保留本机进度，筛选偏好采用备份设置。</p>'+
 '<div class="exports"><button class="secondary" data-export>导出备份</button><button class="secondary" data-import>导入备份</button><button class="link" data-history>清空搜索记录</button></div></section>'+
 '<section><h3>日历与离线阅读</h3><p>'+esc(school.name)+' · '+snapshot+' 更新。订阅包含学校事项和各校共享岗位。订阅按原始数据生成，本机导出采用核对后的时间，含个人待办，请妥善保管。</p>'+
 '<div class="exports">'+(['xjtu','xidian','nwu','nwpu','chd'].includes(school.code)?'<button class="link" data-subscribe>复制订阅地址</button>':'')+'<button class="link" data-ics="all">导出全部日程</button>'+(@@PWA@@&&!embedded?'<a class="link" download="大学生信息网-V3离线版.html" href="index.html">下载离线版</a>':'')+'</div></section>'+
 '<details><summary>各校通知与来源统计</summary>'+stats+'<h3>西交及共享来源</h3>'+sources+'</details>','preferences')
}
function downloadFile(text,type,name){
 if(nativeApp){
  if(prompt('campus:export:'+(name.endsWith('.ics')?'calendar':'backup'),text)!=='ok')toast('未能打开保存窗口')
  return
 }
 const url=URL.createObjectURL(new Blob([text],{type})),a=document.createElement('a')
 a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),30000)
}
function calendarFile(key){
 const rows=key==='all'||key==='selection'?[...current(),...D.jobs,...personal(),...extraProjects()]:[all[key]]
 const lines=['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//Campus//Student Calendar//ZH','CALSCALE:GREGORIAN']
 const clean=t=>String(t||'').replace(/([\\;,])/g,'\\$1').replace(/\r?\n|\r/g,'\\n')
 const utc=t=>new Date(t).toISOString().replace(/[-:]/g,'').replace(/\.\d+Z$/,'Z')
 const seen=new Set()
 for(const x of rows)x.events.forEach((e,i)=>{
  const [d,topic,what,from,to,place]=e
  if(key==='selection'&&(!d.startsWith(month)||selected&&d!==selected||filter.type&&(filter.type==='mine'?!status(x):filter.type==='project'?!x.opptype:filter.type!==x.type)))return
  const eventKey=stable(x)+'|'+JSON.stringify(e)
  if(seen.has(eventKey))return
  seen.add(eventKey)
  lines.push('BEGIN:VEVENT','UID:'+x.id+'-'+d+'-'+i+'@xjtu-info','DTSTAMP:'+utc(Date.now()))
  if(from){
   lines.push('DTSTART:'+utc(d+'T'+from+':00+08:00'))
   if(to)lines.push('DTEND:'+utc(d+'T'+to+':00+08:00'))
  }else lines.push('DTSTART;VALUE=DATE:'+d.replaceAll('-',''),'DTEND;VALUE=DATE:'+utc(Date.parse(d)+86400000).slice(0,8))
  const name=what.startsWith('此前')?title(x)+' · 请于此日前完成'+milestone(e):what==='答疑'?topic+'答疑':title(x)+' · '+(topic==='学生办理'?'':topic)+what
  lines.push('SUMMARY:'+clean(name),'DESCRIPTION:'+clean(x.url))
  if(place||x.where)lines.push('LOCATION:'+clean(place||x.where))
  lines.push('BEGIN:VALARM','TRIGGER:-P1D','ACTION:DISPLAY','DESCRIPTION:日程提醒','END:VALARM','END:VEVENT')
 })
 lines.push('END:VCALENDAR')
 const encoder=new TextEncoder()
 function fold(line){
   let out='',n=0
   for(const ch of line){
    const size=encoder.encode(ch).length
    if(n+size>75){out+='\r\n ';n=1}
    out+=ch;n+=size
   }
   return out
 }
 downloadFile(lines.map(fold).join('\r\n')+'\r\n','text/calendar;charset=utf-8','校园日程-'+snapshot+'.ics')
}
async function copy(text){
 try{await navigator.clipboard.writeText(text);toast('链接已复制')}
 catch{window.prompt('请复制以下链接',text)}
}
function share(x){
 if(x.archived||x.type==='personal'){copy(x.url||x.site_url);return}
 let url=new URL(originRoot);url.search=''
 if(x.type==='school')url.searchParams.set('school',x.school_code||x.sc||school.code)
 url.hash='id='+encodeURIComponent(x.id)
 copy(url.href)
}
function backup(){
 downloadFile(JSON.stringify({format:storeKey,snap:state.snap,tracks:state.tracks,profile:state.profile,pref:state.pref,school:school.code}),'application/json','大学生信息网-本机备份-'+currentCN()+'.json')
}
function importBackup(input){
 if(!input||typeof input!=='object'||Array.isArray(input))throw Error()
 const legacy=!input.format
 const values=legacy?input:input.snap
 if(!legacy&&![storeKey,'xjtu.opportunities.preview.v1'].includes(input.format)||!values||typeof values!=='object'||Array.isArray(values))throw Error()
 const changes=JSON.parse(JSON.stringify(state))
 for(const [id,v] of Object.entries(values)){
   if(!/^[a-zA-Z0-9_-]{1,120}$/.test(id)||id in Object.prototype||!v||v.id!==id||typeof v.title!=='string'||!v.title)throw Error()
   let item={id}
   for(const k of ['title','source','category','url','register_url','site_url','summary','short','brief','who','material','where','note','published_at','kind','firm','jobcat','subcat','group','sc','first_seen','window','tips','require','salary','excerpt','opptype','school_code','line','mini','availability','after','opp_title','cohort']){
     if(typeof v[k]==='string')item[k]=v[k]
   }
   if(['school','jobs','exam','contest','grad','project'].includes(v.type))item.type=v.type
   if(v.type==='personal'&&id.startsWith('my_'))item.type='personal'
   if(isDay(v.deadline))item.deadline=v.deadline
   if(typeof v.deadline_time==='string'&&/^([01]\d|2[0-3]):[0-5]\d$/.test(v.deadline_time))item.deadline_time=v.deadline_time
   if(v.before_date===true)item.before_date=true
   if(typeof v.date_status==='string')item.date_status=v.date_status
   for(const k of ['cities','audience','tags','grades','prefer'])item[k]=Array.isArray(v[k])?v[k].filter(s=>typeof s==='string'):[]
   for(const k of ['res','atts'])item[k]=Array.isArray(v[k])?v[k].filter(a=>typeof a?.url==='string'&&typeof a.name==='string'):[]
   item.events=Array.isArray(v.events)?v.events.filter(e=>Array.isArray(e)&&e.length>=3&&e.every(s=>typeof s==='string')&&/^\d{4}-\d\d-\d\d$/.test(e[0])&&Number.isFinite(Date.parse(e[0]))&&[e[3],e[4]].every(t=>!t||/^([01]\d|2[0-3]):[0-5]\d$/.test(t))):[]
   const prog=legacy?'':input.tracks?.[id]
   if(Object.hasOwn(statusName,prog)&&!changes.tracks[id])changes.tracks[id]=prog
   if(legacy&&isDay(v.deadline))item.events=[[v.deadline,'','相关日期']]
   if(!changes.snap[id])changes.snap[id]=item
   if((legacy||v.fav)&&item.type!=='personal')changes.snap[id].fav=true
   if(!changes.snap[id].fav&&!changes.tracks[id])delete changes.snap[id]
 }
 if(!legacy&&D.schools.some(s=>s.code===input.school))changes.school=input.school
 if(!legacy&&input.profile)changes.profile=validateProfile(input.profile)
 if(!legacy&&input.pref){
  changes.pref={}
  for(const k of prefKeys)if(typeof input.pref[k]==='string'&&input.pref[k].length<=100)changes.pref[k]=input.pref[k]
  if(!Object.hasOwn(jobKinds,changes.pref.kind))delete changes.pref.kind
 }
 localStorage.setItem(storeKey,JSON.stringify(changes))
 state=changes;school=D.schools.find(s=>s.code===state.school)||school;proposed=validateProfile(state.profile);loadSaved();if(page==='jobs')filter=jobPref()
 render();settings();toast('已合并本机记录')
}
