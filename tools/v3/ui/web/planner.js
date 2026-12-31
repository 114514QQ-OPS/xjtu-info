const nextEvent=x=>x.deadline&&['applied','sent'].includes(status(x))?offerEvent(x):x.events.find(e=>upcomingEvent(x,e))
const compareDay=(a,b)=>(nextEvent(a)?.[0]||'9999').localeCompare(nextEvent(b)?.[0]||'9999')||byNewest(a,b)
function matchesJob(x,f){
 return ['jobcat','firm','subcat','city','kind'].every(k=>!f[k]||(k==='city'?x.cities.includes(f.city):k==='kind'&&f.kind==='校园'?x.kind!=='社招':x[k]===f[k]))
}
const jobPref=()=>({kind:'校园',...state.pref})
function agenda(){
 const here=view()==='agenda'
 const jobs=here?D.jobs:D.jobs.filter(x=>matchesJob(x,jobPref())||status(x))
 const projects=extraProjects().filter(x=>here||status(x))
 const rows=here&&filter.type==='project'?[...projects,...current(),...jobs,...personal()]:[...current(),...jobs,...personal(),...projects]
 const seen=new Set()
 return rows.flatMap(x=>x.events.filter(e=>here||upcomingEvent(x,e)&&(!closed(x)||status(x))&&(x.type!=='project'&&!x.deadline||e===offerEvent(x))).map(event=>({...x,event,deadline:event[0]})))
 .filter(x=>{const key=stable(x)+'|'+JSON.stringify(x.event);if(seen.has(key))return false;seen.add(key);return true})
 .filter(x=>here||!done(x))
 .sort((a,b)=>(a.deadline+(a.event[3]||'')).localeCompare(b.deadline+(b.event[3]||'')))
}
const eventTime=e=>[e[3],e[4]].filter(Boolean).join('–')
function eventText(e){
 return [e[2]==='前办理'?'':e[1],e[2],eventTime(e),e[5]].filter(Boolean).join(' · ')
}
function eventName(x){
 let e=x.event
 if(x.type==='project')return (x.mini||title(x))+' · '+milestone(e)+(e[2].startsWith('此前')?'（此日前）':'')
 if(x.type==='personal')return title(x)
 if(e[2]==='答疑')return e[1]+'答疑'
 if(e[2]==='前办理')return title(x)+' · 请于此前办理'
 return title(x)+(e[2]==='相关日期'?'':' · '+(['考查或开卷','闭卷'].includes(e[1])?e[1]:'')+e[2])
}
function actionLabel(x){
 let e=x.event
 if(x.type==='jobs')return esc(x.firm)+' · '+esc(title(x))
 let meta=e[2]==='前办理'?[x.where,x.material].filter(Boolean).join(' · '):[e[2]==='答疑'||['考查或开卷','闭卷'].includes(e[1])?'':e[1],eventTime(e),e[5]].filter(Boolean).join(' · ')
 return esc(e[2]==='前办理'?title(x)+' · '+day(e[0])+'前':eventName(x))+(meta?'<small>'+esc(meta)+'</small>':'')
}
function pending(){
 let items=activeTasks().sort(compareDay)
 if(!items.length||view()!=='home')return ''
 return '<section class="pending"><div class="tlhead"><h2>我的追踪</h2><button class="link" data-go="tasks">查看 '+items.length+' 项 '+icon('right',14)+'</button></div>'+items.slice(0,3).map(x=>'<button class="todo" data-id="'+x.uid+'"><b>'+progressText(x)+'</b>'+esc(title(x))+'</button>').join('')+'</section>'
}
function moveMonth(delta){
 const [y,m]=month.split('-').map(Number)
 month=new Date(Date.UTC(y,m-1+delta,1)).toISOString().slice(0,7)
 selected=''
}
function plan(){
 const [y,m]=month.split('-').map(Number),picker=$('#planner')
 const first=(new Date(Date.UTC(y,m-1,1)).getUTCDay()+6)%7
 const last=new Date(Date.UTC(y,m,0)).getUTCDate()
 const tasks=agenda().filter(x=>x.deadline.startsWith(month)&&(page!=='agenda'||!filter.type||(filter.type==='mine'?!!status(x):filter.type==='project'?!!x.opptype:x.type===filter.type)))
 const byDay=new Map()
 for(const item of tasks){
    if(!byDay.has(item.deadline))byDay.set(item.deadline,[])
    byDay.get(item.deadline).push(item)
 }
 let cells=Array.from('一二三四五六日').map(d=>'<span>'+d+'</span>').join('')+'<i></i>'.repeat(first)
 for(let n=1;n<=last;n++){
  let iso=month+'-'+String(n).padStart(2,'0')
  let total=byDay.get(iso)?.length||0
  cells+=`<button data-day="${iso}" class="${total?'event ':''}${D.date===iso?'now ':''}${selected===iso?'chosen':''}" aria-label="${day(iso)}，${total} 项日程" aria-pressed="${selected===iso}">${n}</button>`
 }
 let entries=[...byDay.keys()].filter(d=>!selected||selected===d)
 if(!selected)entries=entries.slice(0,4)
 let lines=entries.map(d=>`<section class="moment"><button class="daylink" data-day="${d}">${day(d)}<span>${week(d)}</span></button>${byDay.get(d).slice(0,selected?6:2).map(x=>`<button class="todo" data-id="${x.uid}" title="${esc(x.title)}">${actionLabel(x)}</button>`).join('')}${byDay.get(d).length>(selected?6:2)?'<button class="link" data-open-day="'+d+'">当日共 '+byDay.get(d).length+' 项 '+icon('right',14)+'</button>':''}</section>`).join('')
 let head=selected?'当日日程':view()==='home'&&month===D.date.slice(0,7)?'即将到来':'本月日程'
 picker.innerHTML=`<section class="month"><div class="monthbar"><button data-month="-1" aria-label="上个月">${icon('left',18)}</button><h2>${y}年${m}月</h2><button data-month="1" aria-label="下个月">${icon('right',18)}</button></div><div class="grid">${cells}</div></section>
 ${pending()}<section class="timeline"><div class="tlhead"><h2>${head}</h2>${selected||month!==D.date.slice(0,7)?'<button class="link" data-reset>重置</button>':''}</div>${lines||`<p class="quiet">${selected?day(selected):'本月'}暂无日程</p>`}</section>`
}
function handleCalendar(a){
 let focus=''
 if('month' in a){moveMonth(+a.month);focus='[data-month="'+a.month+'"]'}
 else if('day' in a){selected=selected===a.day?'':a.day;focus='[data-day="'+a.day+'"]'}
 else if('reset' in a){selected='';month=D.date.slice(0,7);focus='[data-day="'+D.date+'"]'}
 else return
 if(view()==='agenda')render();else plan()
 $(focus)?.focus({preventScroll:true})
}

function agendaList(){
 const filtered=agenda().filter(x=>x.deadline.startsWith(month)&&(!selected||x.deadline===selected)&&(!filter.type||(filter.type==='mine'?!!status(x):filter.type==='project'?!!x.opptype:filter.type===x.type)))
 return '<div class="filters">'+tabs({'':'全部',school:'通知',jobs:'岗位',project:'机会',mine:'已追踪'},filter.type||'','type')+'<small>'+ (selected?day(selected):Number(month.slice(5))+'月')+' · '+filtered.length+' 项</small></div>'+
 (filtered.length?list(filtered,'agenda'):'<div class="empty">所选日期暂无日程</div>')+
 '<div class="exports"><button class="secondary" data-ics="selection" '+(!filtered.length?'disabled':'')+'>'+icon('cal',16)+'导出当前日程</button><button class="link" data-settings>订阅与数据</button></div><p class="footnote">时间按北京时间显示。未注明时刻的事项以全天事件导出，标为“相关日期”的时间请核对原文。</p>'
}

