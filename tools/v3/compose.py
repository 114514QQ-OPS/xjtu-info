"""Build the public student feed from school-verified records and the compatible V2 feed."""
import argparse
import hashlib
import json
import re
import sys
from datetime import date, datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'rules'))
from student_rules import classify_notice, non_student_topic
from notice_brief import student_brief
from schedules import REVIEW_ONLY, annotate, describe, expired, infer_application, review
from freshness import mark, order_sources, stamp as check_day, summarize, totals

MOE = 'https://www.moe.gov.cn/jyb_xxgk/s5743/s5744/A03/202606/t20260618_1441074.html'
TZ = timezone(timedelta(hours=8))
RULE_REVISION=hashlib.sha256((HERE/'rules/student_rules.py').read_bytes()).hexdigest()[:16]
TAGS = {'科研':'科研训练', '交流':'交流访学', '竞赛':'科技竞赛', '实习':'企业实习'}
def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))
def save(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    temp.replace(path)
def web(url):
    try:
        parsed = urlsplit(url or '')
        return parsed.scheme in ('http', 'https') and bool(parsed.hostname) and not parsed.username and not parsed.password
    except ValueError:
        return False
def clean(text):
    return re.sub(r'\s+', ' ', str(text or '')).strip()
def urlkey(url):
    p=urlsplit(url)
    return (p.netloc.lower(),p.path.rstrip('/'),p.query,p.fragment)
def verified_deadline(body):
    return infer_application(body).get('deadline')

def student_facts(body):
    """Summarize only concrete facts visible in the school text."""
    mentions=[]
    for match in re.finditer(r'(?:20\d{2}\s*级(?:全日制)?(?:普通)?(?:本科生|专科生|研究生|学生)?|全日制在校(?:本科生|专科生|大学生)|全日制本科生|家庭经济困难学生|应届毕业生)',body):
        value=match.group().replace(' ','')
        if value not in mentions:mentions.append(value)
    materials=[s for s in ('准考证','学生证','成绩单','报名表','申请表','作品说明','实习协议') if s in body]
    systems=[s for s in ('教务管理系统','综合教务系统','研究生信息管理系统','网上办事大厅','国家大学生就业服务平台') if s in body]
    info=[]
    if mentions:info.append('原文提及'+'、'.join(mentions[:3]))
    if materials:info.append('相关材料包括'+'、'.join(materials[:3]))
    if systems:info.append('涉及平台为'+'、'.join(systems[:2]))
    return '。'.join(info)+'。' if info else ''

def merge_reposts(rows):
    """Only combine the verified twin announcements, never other rounds or addenda."""
    urls=('https://jwc.xjtu.edu.cn/info/1091/10697.htm','https://tuanwei.xjtu.edu.cn/passage?id=4820')
    pair={row['url']:row for row in rows if row.get('related_project_id')=='opp_tt'
          and row.get('school_code')=='xjtu' and row['url'] in urls}
    if len(pair)!=2:return rows
    main,other=(pair[url] for url in urls)
    if main.get('stale') and not other.get('stale'):main,other=other,main
    links=[r for r in (main.get('res') or []) if r.get('url') not in urls]
    main['res']=[*links,dict(name=other['source']+'原文',url=other['url'])]
    return [row for row in rows if row is not other]

def build(old, schools, raw, indexed, today, moment=None):
    moment=moment or datetime.combine(today, datetime.min.time(),tzinfo=TZ)
    day=today.isoformat()
    recent=(today-timedelta(days=185)).isoformat()
    archive_floor=(today-timedelta(days=365)).isoformat()
    open_window=(today-timedelta(days=45)).isoformat()
    legacy={s['code']:s for s in old['schools']}
    notices={}
    projects=[]
    follow_up=[]
    for p in old['projects']:
        host=urlsplit(p['url']).hostname or ''
        if not web(p['url']): continue
        code='xjtu' if host.endswith('.xjtu.edu.cn') else 'external'
        project=dict(p,school_code=code)
        annotate(project, review(p,code))
        if expired(project,moment):
            if any(e[0]>=day for e in project.get('events',[])):
                follow_up.append(dict(project,date_status='closed',availability='已截止'))
            continue
        project['availability']=describe(project,moment)
        projects.append(project)
    jobs=[]
    for original in old['jobs']:
        job=dict(original)
        if job.get('is_new') and job.get('published_at')!=day:job['is_new']=False
        if job.get('deadline') and expired(job,moment):
            continue
        if job.get('opptype'):
            job['availability']=describe(job,moment)
        jobs.append(job)
    by_url={urlkey(p['url']):p for p in projects}
    summary={'schools':len(schools),'readable':0,'with_notices':0,'notices':0,'with_recent_notices':0,'recent_notices':0,'archive_only_schools':0,'source_rows':0}
    school_rows=[]
    for entry in schools:
        code=entry['code']
        old_school=legacy.get(code,{})
        record=raw['schools'].get(code,{})
        extra=indexed.get(code,{})
        local=old['notices'].get(code,[])
        checked=record.get('checkedAt','')
        seen=set()
        rows=[]
        school={k:v for k,v in entry.items() if k!='ref'}
        readable=record.get('status')=='ok' and check_day(checked,day)==day
        sources=[{k:r[k] for k in ('name','url','status','count') if k in r} for r in record.get('sources',[]) if web(r.get('url'))]
        entry_rows=[(r,'legacy') for r in local]+[(r,'campus') for r in record.get('items',[])]+[(r,'reviewed') for r in extra.get('items',[])]
        retired={urlkey(url) for url in record.get('retired',[]) if web(url)}
        for source,kind_source,when,live in order_sources(entry_rows,old_school,record,day):
            title=clean(source.get('title')); url=source.get('url',''); stamp=source.get('published_at','')
            if not title or not web(url) or not archive_floor<=stamp<=day:continue
            readable=readable or live
            link=urlkey(url)
            name_key=re.sub(r'[\s　]+','',title)
            if link in seen or name_key in seen or link in retired or non_student_topic(title):continue
            body=clean(source.get('excerpt') or source.get('summary'))
            rule=review(source,code)
            if rule.get('exclude'):continue
            result=source.get('reviewed') if kind_source=='reviewed' or (kind_source=='campus' and (source.get('stale') or record.get('status')=='stale')) else None
            if not result:
                result=classify_notice(title,body,source=source.get('source',''),school=code)
            if not result['keep']:continue
            seen.update((link,name_key))
            if kind_source!='legacy':
                saved_id=source.get('id','')
                item_id=saved_id if re.fullmatch(r'[A-Za-z0-9_-]{1,120}',saved_id) else 'sx_'+hashlib.sha256((code+'|'+url).encode()).hexdigest()[:20]
                row={k:source[k] for k in ['title','url','source','source_url','published_at','stale'] if k in source}
                row.update(id=item_id,events=source.get('events',[]),group='学校通知',audience=['学生'])
                if source.get('deadline'):
                    row['deadline']=source['deadline']
                    if not row['events']:
                        row['events']=[[row['deadline'],'','报名或申请截止']]
                    for field in ('before_date','deadline_time'):
                        if field in source:row[field]=source[field]
                elif not rule and not row['events'] and result['opportunity']:
                    annotate(row,infer_application(source.get('schedule_text') or body))
                row['summary']=source.get('brief') or student_brief(title,body) or student_facts(body)
            else:row=dict(source)
            mark(row,when,live)
            row.update(school_code=code,category=result['category'],scope=result['scope'],relevance=result['reason'])
            if kind_source=='reviewed':
                column=source.get('source_url') or url
                if web(column) and not any(s['url']==column for s in sources):
                    sources.append({'url':column,'name':source.get('source') or entry['name'],'status':'verified' if live else 'retained','count':1})
            annotate(row,rule)
            if row.get('deadline') and row.get('events') and all(e[2]=='相关日期' for e in row['events']):
                row.pop('deadline',None)
                row.pop('days_left',None)
            if row.get('deadline'):
                row['days_left']=(date.fromisoformat(row['deadline'])-today).days
            if expired(row,moment):
                row['date_status']='closed'
            rows.append(row)
            kind=rule.get('opportunity') or result['opportunity']
            if code=='xjtu' and re.search(r'第\s*38\s*届.{0,5}腾飞杯',title):
                original=next((p for p in projects+follow_up if p['id']=='opp_tt'),None)
                if original:
                    row['related_project_id']=original['id']
                    for name in ('events','deadline','before_date','deadline_time','date_status','dates_checked_at'):
                        if name in original:row[name]=original[name]
                    if row.get('deadline'):row['days_left']=(date.fromisoformat(row['deadline'])-today).days
                    continue
            if not kind or link in by_url or stamp<recent or row.get('date_status') in REVIEW_ONLY or (row['events'] and row['events'][-1][0]<day):continue
            deadline=row.get('deadline')
            if not deadline and stamp<open_window:continue
            project=dict(row,opptype=kind,group='机会',offerOrder=2,tags=[TAGS[kind]],line=entry['name']+' · '+kind,availability=describe(row,moment),brief='' if row.get('note') else row.get('summary',''),who=row.get('who') or '参加资格与提交要求见校方原文。')
            projects.append(project)
            by_url[link]=project
        rows=merge_reposts(rows)
        rows.sort(key=lambda r:r['published_at'],reverse=True)
        current_rows=[r for r in rows if r['published_at']>=recent]
        relevant=[r for r in rows if r['published_at']>=recent or any(e[0]>=day for e in r['events'])]
        archive_only=bool(rows and not relevant)
        rows=relevant or rows[:8]
        notices[code]=rows
        school.update(archive_only=archive_only,recent_notice_count=len(current_rows))
        school.update(sources=sources,root=code=='xjtu')
        summarize(school,rows,readable,checked,day)
        source_status=school['source_status']
        if not rows and source_status=='pending':
            school['source_note']='暂未核实该校独立的学生通知栏目，未混入其他院校的公告。'
        if not rows and source_status=='failed':
            school['source_note']={'4161013680':'校方网页要求验证，请从学校官网查看最新通知。','4161013739':'校方网页限制自动读取，请从学校官网查看最新通知。'}.get(code,'本次未读到通知，请先查看学校官网。')
        if record.get('partial'):school['partial']=True
        if old_school.get('short'):school['short']=old_school['short']
        school_rows.append(school)
        summary['with_notices']+=bool(rows)
        summary['notices']+=len(rows)
        summary['with_recent_notices']+=bool(current_rows)
        summary['recent_notices']+=len(current_rows)
        summary['archive_only_schools']+=archive_only
        summary['source_rows']+=len(sources)
    if len({s['code'] for s in schools})!=len(schools) or not school_rows:raise ValueError('Invalid school directory')
    # A curated project may have a second ID in the notices feed, with its own verification time.
    for project in projects+follow_up:
        if 'verified_at' in project:continue
        linked=[r for r in notices.get(project['school_code'],[]) if r.get('related_project_id')==project['id'] or urlkey(r['url'])==urlkey(project['url'])]
        if linked:
            project['verified_at']=max(r['verified_at'] for r in linked)
            if all(r.get('stale') for r in linked):project['stale']=True
    summary.update(totals(school_rows))
    return {**old,'schema':3,'date':day,'generated_at':moment.isoformat(timespec='seconds'),'legacy_date':old['date'],'rules_revision':RULE_REVISION,'schools':school_rows,'notices':notices,'projects':projects,'follow_up':follow_up,'jobs':jobs,'coverage':summary,'directory':{'as_of':'2026-06-17','source':MOE}}
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for key,default in [('legacy',HERE/'online-v2/data/workspace-v2.json'),('schools',HERE/'schools.json'),('raw',HERE/'collector-output.json'),('indexed',HERE/'indexed.json'),('out',HERE/'data-v3.json')]:ap.add_argument('--'+key,type=Path,default=default)
    args=ap.parse_args()
    extra=read(args.indexed) if args.indexed.exists() else {}
    package=build(read(args.legacy),read(args.schools),read(args.raw),extra,datetime.now(TZ).date())
    save(args.out,package)
    print(json.dumps(package['coverage']),len(package['projects']),'projects')

