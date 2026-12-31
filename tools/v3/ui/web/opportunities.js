// The pool reuses the original job objects so saved and tracked states stay consistent across views.
const fields=['科技竞赛','科研训练','交流访学','企业实习','人工智能','软件开发','机械材料','生命健康','经济管理']
const gradeNames=['大一','大二','大三','大四','大五及以上']
const areas=['全部','竞赛','科研','交流','实习']
function offerList(){
 const groups=new Map(),result=[]
 const withDate=x=>x.events.some(e=>e[0]>=D.date)
 const items=all.filter(x=>['project','jobs'].includes(x.type)&&x.opptype&&!x.archived&&!closed(x)).sort((a,b)=>Number(withDate(b))-Number(withDate(a))||byNewest(a,b))
 for(const x of items){
  if(!groups.has(x.opptype))groups.set(x.opptype,new Map())
  const schools=groups.get(x.opptype),code=offerSchool(x)
  if(!schools.has(code))schools.set(code,[])
  schools.get(code).push(x)
 }
 // Rotate categories and publishing schools while retaining newest-first within each source.
 const queueOrder=[...new Set(['竞赛','交流','科研','实习',...groups.keys()])]
 const queues=queueOrder.filter(type=>groups.has(type)).map(type=>[...groups.get(type).values()])
 while(queues.length){
  const category=queues.shift(),schoolQueue=category.shift()
  result.push(schoolQueue.shift())
  if(schoolQueue.length)category.push(schoolQueue)
  if(category.length)queues.push(category)
 }
 return result
}
let offers=offerList()
function extraProjects(){
 const projects=D.projects.filter(x=>offerSchool(x)===school.code||status(x)||x.id===filter.calendarProject)
 return uniqueRecords([...projects,...tasks().filter(x=>x.type==='project'&&x.events.length)])
}
function validateProfile(src){
 return {grade:gradeNames.includes(src?.grade)?src.grade:'',tags:fields.filter(v=>Array.isArray(src?.tags)&&src.tags.includes(v))}
}
state.profile=validateProfile(state.profile)
let proposed=validateProfile(state.profile)
function hasProfile(src=state.profile){return !!src.grade||src.tags.length>0}
function progressText(x){
 if(status(x)==='applied'&&contactProject(x))return '已联系'
 return statusName[status(x)]
}
function contactProject(x){return x.opptype==='科研'&&!x.events.length&&['长期招募','联系确认'].includes(x.availability)}
function milestone(e){
 return e[2].replace(/^此前/,'').replace('报名及初赛交稿','报名交稿').replace('非本地生申请截止','非本地生截止')
}
function eventBefore(e){return !!e&&e[2].startsWith('此前')}
function upcomingEvent(x,e){
 if(e[0]!==D.date)return e[0]>D.date
 if(eventBefore(e)||e[2]==='前办理')return false
 if(x.deadline===e[0]&&x.before_date)return false
 return !(e[4]||e[3])||(e[4]||e[3])>timeCN()
}
function offerEvent(x){
 if(done(x))return
 const candidates=x.events.filter(e=>upcomingEvent(x,e))
 if(status(x)==='applied'||status(x)==='sent'){
  if(x.deadline)return candidates.find(e=>e[0]>x.deadline)
  if(['opp_tt','opp_s3'].includes(x.id))return candidates.find(e=>e!==x.events[0])
 }
 return candidates[0]
}
function closed(x){
 if(x.date_status==='closed')return true
 if(x.deadline)return x.deadline<D.date||x.deadline===D.date&&!!(x.before_date||x.deadline_time&&x.deadline_time<=timeCN())
 const last=x.events.at(-1)
 return !!(x.opptype&&last&&!upcomingEvent(x,last))
}
function scheduleLabel(x){
 if(closed(x))return '已截止'
 if(x.opens&&x.opens>D.date+'T'+timeCN())return '尚未开放'
 if(x.date_status==='conflict')return '日期待核实'
 if(x.date_status==='attachment')return '见校方附件'
 if(x.date_status==='pending')return '等待后续通知'
 if(x.deadline)return x.deadline_time?'截止时间见日程':'截止日期见日程'
 return x.availability||'未注明截止日'
}
function eligibility(x,grade){
 if(!grade)return {score:0,reason:''}
 if(x.grades?.length){
   if(!x.grades.includes(grade))return {score:-1,reason:'该项目限定'+x.grades.join('、')}
   return {score:4,reason:grade+'在招收范围内'}
 }
 if(x.prefer?.length){
   if(x.prefer.includes(grade))return {score:4,reason:grade+'为主要招收年级'}
   if(grade==='大二')return {score:1,reason:'大二可参考校方的例外条件'}
   return {score:-1,reason:'主要面向'+x.prefer.join('、')}
 }
 if(x.cohort)return {score:0,reason:'需核对'+x.cohort+'毕业要求'}
 if(x.opptype==='实习'&&!x.explicit)return {score:0,reason:'年级与学历要求需核对'}
 if(x.explicit||/本科生/.test(x.who||''))return {score:2,reason:'原文提及本科生，具体条件见详情'}
 return {score:0,reason:'申请条件需核对原文'}
}
function recommendation(x){
 const {grade,tags}=state.profile
 const hit=tags.filter(t=>(x.tags||[]).includes(t))
 const g=eligibility(x,grade)
 const allowed=hasProfile()&&!done(x)&&!closed(x)&&g.score>=0&&(tags.length?hit.length>0:g.score>0)
 const why=[hit.length?'关注'+hit.join('、'):'',g.reason].filter(Boolean)
 if(!grade&&x.prefer?.length)why.push(x.prefer.join('、')+'优先')
 if(!grade&&x.grades?.length)why.push(x.grades.join('、')+'可申请')
 if(!grade&&x.cohort)why.push(x.cohort+'毕业要求')
 if(!grade&&x.opptype==='实习'&&!x.explicit&&!x.cohort)why.push('学历需核对')
 return {allowed,rank:hit.length*10+g.score,reason:why.join(' · '),eligible:g.score>=0,gradeHint:g.reason}
}
function personalized(){
 return offers.filter(x=>recommendation(x).allowed).sort((a,b)=>recommendation(b).rank-recommendation(a).rank||a.offerOrder-b.offerOrder)
}
function recommendationNote(x){
 const r=recommendation(x)
 if(!r.eligible)return '<p class="notice op-warn">'+esc(r.gradeHint)+'。你选择了'+esc(state.profile.grade)+'，请核对原文条件。</p>'
 if(r.allowed)return '<p class="notice op-reason">'+icon('compass',16)+'<span>推荐理由　'+esc(r.reason)+'</span></p>'
 if(x.opptype==='实习'&&!x.explicit)return '<p class="notice">来源未明确本科生资格，投递前请核对学历要求。</p>'
 return ''
}
function prefEditor(dialog=false){
 return '<section class="op-editor">'+(dialog?'':'<div class="pref-title"><h2>'+icon('settings',22)+'推荐偏好</h2><button class="link" data-op-action="reset" '+(hasProfile()||hasProfile(proposed)?'':'hidden')+'>清空</button></div>')+
 '<label class="op-grade">选择年级<select data-grade aria-label="选择年级"><option value="">请选择</option>'+gradeNames.map(v=>'<option '+(proposed.grade===v?'selected':'')+'>'+v+'</option>').join('')+'</select></label>'+
 '<div class="op-interests">感兴趣的方向<small>可多选</small></div>'+
 '<div class="op-checks">'+fields.map((v,i)=>'<button type="button" data-op-action="toggle" data-choice="'+i+'" aria-pressed="'+proposed.tags.includes(v)+'">'+v+'</button>').join('')+'</div>'+
 '<div class="op-submit"><button class="primary" data-op-action="apply">查看推荐</button>'+(dialog?'<button class="secondary" data-op-action="reset">清空</button>':'')+'</div>'+
 '<p class="op-validation" role="status"></p></section>'
}
function syncPreferenceControls(editor){
 editor.querySelectorAll('[data-choice]').forEach(btn=>btn.setAttribute('aria-pressed',proposed.tags.includes(fields[btn.dataset.choice])))
 const reset=editor.querySelector('.pref-title [data-op-action="reset"]')
 if(reset)reset.hidden=!hasProfile()&&!hasProfile(proposed)
 editor.querySelector('.op-validation').textContent=''
}
function showEditor(){
 show(topLine('仅保存在此浏览器')+'<h2 id="paneltitle">推荐偏好</h2>'+prefEditor(true),'profile-dialog')
}
function offerAction(a,b){
 const action=a.opAction
 if(action==='profile'){showEditor();return}
 if(action==='toggle'){
  const v=fields[a.choice]
  proposed.tags=proposed.tags.includes(v)?proposed.tags.filter(t=>t!==v):[...proposed.tags,v]
  syncPreferenceControls(b.closest('.op-editor'));return
 }
 if(action==='apply'||action==='reset'){
  if(action==='apply'&&!hasProfile(proposed)){
   const root=b.closest('.op-editor')
   root.querySelector('.op-validation').textContent='请选择年级或至少一个方向。'
   root.querySelector('select').focus();return
  }
  state.profile=validateProfile(action==='apply'?proposed:null)
  proposed=validateProfile(state.profile)
  save()
  if(page!=='opps')go('opps',{mode:action==='apply'?'mine':'all'})
  else{
    if(panel.open)panel.close()
    filter={mode:action==='apply'?'mine':'all'}
    q.value='';render();window.scrollTo(0,0)
  }
  return
 }
 if(action==='area'){limit=30;filter.area=a.area;render();window.scrollTo(0,0);return}
 if(action==='clear'){opportunitySchool='';limit=30;filter={};q.value='';render();return}
 if(action==='guide'){guide();return}
 if(action==='mode'){
   if(a.mode==='mine'&&(!hasProfile()||hasProfile(proposed))){
    if(hasProfile(proposed)){state.profile=validateProfile(proposed);save()}
    else{showEditor();return}
   }
   limit=30;filter.mode=a.mode;filter.area='全部';render();window.scrollTo(0,0)
 }
}
function guide(){
 show(topLine('陕西高校 · 机会中心')+'<h2 id="paneltitle">机会与推荐说明</h2>'+
 '<p>本期收录 '+areas.slice(1).map(k=>k+' '+offers.filter(x=>x.opptype===k).length+' 项').join('、')+'。项目来自学校公告和教师主页，实习来自企业招聘网站。未明确学历要求的岗位会标注待核对。</p>'+
 '<p>发布院校指信息来源；申请资格请按每条原文核对。近期节点按时间排列。选择兴趣后，至少匹配一项才会进入推荐，同时匹配多项的排在前面。仅选年级时，优先展示可以核实本科生条件的条目。</p>'+
 '<p>按北京时间判断报名截止。原文要求在某日前完成时，按该日零点停止推荐。报名结束后从机会列表移除，已追踪的项目仍可查看后续节点。未注明截止日的项目请先核对原文。</p>'+
 '<p>偏好只保存在本机。项目汇自高校公开栏目和已核实的专题资料，实习随岗位数据更新。课题组和企业当前是否有名额，请查看各自的原文。</p>','preferences')
}
function opTime(x){
 const e=offerEvent(x)
 if(done(x))return '<span class="undated">已完成</span>'
 if(!e)return '<span class="undated" title="'+esc(scheduleLabel(x))+'">'+(closed(x)?'已截止':contactProject(x)?'联系确认':x.date_status==='pending'?'待通知':x.deadline?'已提交':'未注明截止日')+'</span>'
 return '<time datetime="'+e[0]+'" title="'+e[0]+' '+esc(eventTime(e))+'">'+short(e[0])+(eventBefore(e)?' 前':'')+'</time><small>'+esc(milestone(e))+'</small>'
}
function offerRow(x,mine){
 const name=x.opp_title||x.title,reason=mine?recommendation(x).reason:''
 const generated=x.line&&x.line===schoolName(x)+' · '+x.opptype
 const summary=generated?[x.published_at?short(x.published_at)+' 发布':'',scheduleLabel(x)].filter(Boolean).join(' · '):x.line||x.who||'申请条件见原文'
 const blurb=(retained(x)?'上次资料 · ':'')+summary
 const track=status(x)?'<span class="flag">'+progressText(x)+'</span>':''
 const kind=['','challenge','lab','visit','trainee'][areas.indexOf(x.opptype)]
 const label=fav(x)?'取消收藏':'收藏'
 return '<div class="entry opp-entry '+kind+(state.reads[x.id]?' read':'')+'" data-key="'+x.id+'">'+
 '<button class="info op-info" data-id="'+x.uid+'" title="'+esc(name)+'">'+
 '<span class="first"><span class="kind">'+esc(x.opptype)+'</span></span>'+
 '<span class="op-subject"><span class="op-name">'+track+esc(name)+'</span><small>'+esc(blurb)+'</small>'+
 (mine?'<small class="why">'+icon('compass',14)+'<span>'+esc(reason)+'</span></small>':'')+'</span>'+
 '<span class="source" title="'+esc([schoolName(x),source(x)].filter(Boolean).join(' · '))+'">'+esc(schoolName(x)||source(x))+'</span><span class="op-date">'+opTime(x)+'</span></button>'+
 '<button class="mark" aria-label="'+label+esc(name)+'" aria-pressed="'+fav(x)+'" data-save="'+x.uid+'" title="'+label+'">'+icon('save',18)+'</button></div>'
}
function nextMoments(items){
 const upcoming=items.filter(x=>offerEvent(x)).sort((a,b)=>offerEvent(a)[0].localeCompare(offerEvent(b)[0])).slice(0,3)
 return '<section class="timeline op-next"><div class="tlhead"><h2>近期节点</h2></div>'+
 (upcoming.map(x=>{
  const e=offerEvent(x)
  return '<section class="moment"><button class="daylink" data-open-day="'+e[0]+'" data-calendar-project="'+esc(x.id)+'" title="查看当天日程">'+day(e[0])+(eventBefore(e)?'前':'')+'</button>'+
   '<button class="todo" data-id="'+x.uid+'">'+esc(x.mini||x.short||x.title)+' · '+esc(milestone(e))+'</button></section>'
 }).join('')||'<p class="quiet">当前列表暂无已注明的后续日期。</p>')+'</section>'
}
function renderOffers(root){
 const mine=filter.mode==='mine'&&hasProfile()
 const words=q.value.trim().toLowerCase().split(/\s+/).filter(Boolean)
 const pool=(mine?personalized():offers).filter(x=>(!opportunitySchool||offerSchool(x)===opportunitySchool)&&words.every(w=>x.index.includes(w)))
 const area=filter.area||'全部'
 let items=pool.filter(x=>area==='全部'||x.opptype===area)
 const orders=['综合排序','近期节点优先','最新发布']
 if(filter.sortBy===orders[1])items.sort((a,b)=>(offerEvent(a)?.[0]||'9999').localeCompare(offerEvent(b)?.[0]||'9999'))
 if(filter.sortBy===orders[2])items.sort(byNewest)
 const controls='<div class="op-toolbar"><div class="op-tabs"><button data-op-action="mode" data-mode="all" aria-pressed="'+!mine+'">全部机会</button><button data-op-action="mode" data-mode="mine" aria-pressed="'+mine+'">为我推荐</button></div>'+
 schoolScopeButton()+'<label class="op-order">'+icon('settings',17)+'<select data-sort-op aria-label="机会排序">'+orders.map(v=>'<option '+(filter.sortBy===v?'selected':'')+'>'+v+'</option>').join('')+'</select>'+icon('down',15)+'</label>'+
 '<button class="op-mobile-pref" data-op-action="profile">'+icon('settings',16)+'偏好</button></div>'
 const strip='<div class="op-areas">'+areas.map(t=>'<button data-op-action="area" data-area="'+t+'" aria-pressed="'+(t===area)+'">'+t+' <span>'+pool.filter(x=>t==='全部'||x.opptype===t).length+'</span></button>').join('')+'</div>'
 const header='<div class="columns"><span>类型</span><span>机会与申请条件</span><span>发布方</span><span>关键时间</span></div>'
 const note=mine?'<div class="matched"><span>'+esc([state.profile.grade,...state.profile.tags].filter(Boolean).join(' · '))+'</span><button class="link" data-op-action="profile">调整偏好</button></div>':''
 const table=items.length?'<div class="list op-list">'+header+items.slice(0,limit).map(x=>offerRow(x,mine)).join('')+'</div>'+(items.length>limit?'<button class="secondary more" data-load>加载更多 · 剩余 '+(items.length-limit)+' 条</button>':''):
 '<div class="empty"><b>暂无符合条件的机会</b><p>可以换个关键词或调整年级与兴趣。</p><button class="secondary" data-op-action="clear">查看全部机会</button></div>'
 root.innerHTML='<div class="op-sticky">'+controls+strip+'</div>'+note+table
 $('#planner').innerHTML=prefEditor()+nextMoments(items)
 $('footer').innerHTML='数据版本 '+snapshot+'　<button class="link" data-op-action="guide">来源与推荐规则</button>'
}
function offerDetail(x){
 state.reads[x.id]=D.date;save()
 const submitted=status(x)==='applied'
 const plan=submitted&&x.after?'<p class="op-follow"><strong>报名后</strong> '+esc(x.after)+'</p>':''
 const heading=[schoolName(x),verificationText(x),x.category,x.source,x.published_at?x.published_at+' 发布':''].filter(Boolean).join(' · ')
 const recruitment=scheduleLabel(x)
 const timeline=x.events.length?'<section class="keydates"><div><h3>关键时间</h3><button class="link" data-ics="'+x.uid+'">'+icon('cal',15)+'加入日历</button></div>'+
 x.events.map(e=>'<div class="session"><time>'+e[0]+(eventBefore(e)?' 前':'')+'</time><span>'+esc([e[2].replace(/^此前/,''),eventTime(e)].filter(Boolean).join(' · '))+'</span></div>').join('')+'</section>':''
 const progress=contactProject(x)?trackBar(x).replace('已报名','已联系'):trackBar(x)
 const primary=x.action?ext(x.action[1],x.action[0],'primary'):''
 show(topLine(heading)+'<h2 id="paneltitle">'+esc(x.title)+'</h2>'+recommendationNote(x)+
  (x.brief||x.summary?'<p class="summary">'+esc(x.brief||x.summary)+'</p>':'')+timeline+plan+
  detailsRows([['发布来源',schoolName(x)||(offerSchool(x)==='external'?'校外公开项目 · '+(x.source||'详见原文'):'')],['申请条件',x.who||x.line||'请核对原文的适用对象与报名条件。'],['申请方式',x.where],['准备材料',x.material],['招募状态',recruitment]])+
  (x.note?'<p class="hint">'+esc(x.note)+'</p>':'')+progress+
  '<div class="actions">'+primary+ext(x.url,'查看原文',primary?'secondary':'primary')+
  '<button class="secondary" data-save="'+x.uid+'">'+icon('save',17)+(fav(x)?'取消收藏':'收藏')+'</button><button class="link" data-copy="'+x.uid+'">'+icon('copy',15)+'复制链接</button></div>')
}
