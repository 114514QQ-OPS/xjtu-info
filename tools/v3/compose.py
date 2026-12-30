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
from student_rules import classify_notice
from notice_brief import student_brief

MOE = 'https://www.moe.gov.cn/jyb_xxgk/s5743/s5744/A03/202606/t20260618_1441074.html'
TZ = timezone(timedelta(hours=8))
RULE_REVISION=hashlib.sha256((HERE/'rules/student_rules.py').read_bytes()).hexdigest()[:16]
TAGS = {'科研':'科研训练', '交流':'交流访学', '竞赛':'科技竞赛', '实习':'企业实习'}
DEADLINE = re.compile(r'(?:报名|申请|提交申请|提交报名材料)(?:的)?(?:截止(?:时间|日期)?|时间截止)(?:为|至|是)?[：:\s]*(20\d{2})\s*[年./-]\s*(\d{1,2})\s*[月./-]\s*(\d{1,2})日?')
FULL_DATE=r'(20\d{2})\s*[年./-]\s*(\d{1,2})\s*[月./-]\s*(\d{1,2})(?!\d)\s*日?'
WINDOW=re.compile(r'(?:网上)?(?:报名|申请)(?:缴费)?(?:时间|日期)[：:\s]*(?:为|从)?\s*(?:(?:即日起|即日|现在)\s*)?(?:至|到|截至|截止至)\s*'+FULL_DATE)
PERIOD=re.compile(r'(?:报名|申请)(?:缴费)?(?:时间|日期)[：:\s]*(?:为|从)?\s*'+FULL_DATE+r'\s*(?:至|到|—+|–+|~|－+|-+)\s*(?:(20\d{2})\s*[年./-]\s*)?(\d{1,2})\s*[月./-]\s*(\d{1,2})(?!\d)日?')
BEFORE=re.compile(r'(?:报名|申请)(?:缴费)?时间[：:\s]*'+FULL_DATE+r'(?:前|为止|截止)')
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
    dates=set()
    matches=DEADLINE.findall(body)+WINDOW.findall(body)+BEFORE.findall(body)
    for y,m,d,ey,em,ed in PERIOD.findall(body):
        try:
            if date(int(ey or y),int(em),int(ed))>=date(int(y),int(m),int(d)):
                matches.append((ey or y,em,ed))
        except ValueError:pass
    for y,m,d in matches:
        try: dates.add(date(int(y),int(m),int(d)).isoformat())
        except ValueError: pass
    return next(iter(dates)) if len(dates)==1 else None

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
def build(old, schools, raw, indexed, today):
    day=today.isoformat()
    recent=(today-timedelta(days=185)).isoformat()
    archive_floor=(today-timedelta(days=365)).isoformat()
    open_window=(today-timedelta(days=45)).isoformat()
    legacy={s['code']:s for s in old['schools']}
    notices={}
    projects=[]
    for p in old['projects']:
        host=urlsplit(p['url']).hostname or ''
        if not web(p['url']): continue
        code='xjtu' if host.endswith('.xjtu.edu.cn') else 'external'
        projects.append(dict(p,school_code=code))
    by_url={urlkey(p['url']):p for p in projects}
    summary={'schools':len(schools),'readable':0,'with_notices':0,'notices':0,'with_recent_notices':0,'recent_notices':0,'archive_only_schools':0,'source_rows':0}
    school_rows=[]
    for entry in schools:
        code=entry['code']
        old_school=legacy.get(code,{})
        record=raw['schools'].get(code,{})
        extra=indexed.get(code,{})
        local=old['notices'].get(code,[])
        previous=old_school.get('fetched','')
        checked=record.get('checkedAt','')
        seen=set()
        rows=[]
        school={k:v for k,v in entry.items() if k!='ref'}
        fresh=record.get('status')=='ok'
        extra_live=any(i.get('verified_at','')[:10]==day for i in extra.get('items',[]))
        local_live=bool(local and previous==day and old_school.get('ok'))
        source_status='ready' if (fresh or extra_live or local_live) else 'stale' if record.get('status')=='stale' or local or extra.get('items') else 'failed' if school.get('site') and checked else 'pending'
        sources=[{k:r[k] for k in ('name','url','status','count') if k in r} for r in record.get('sources',[]) if web(r.get('url'))]
        entry_rows=[(r,'legacy') for r in local]+[(r,'campus') for r in record.get('items',[])]+[(r,'reviewed') for r in extra.get('items',[])]
        for source,kind_source in entry_rows:
            title=clean(source.get('title')); url=source.get('url',''); stamp=source.get('published_at','')
            if not title or not web(url) or not archive_floor<=stamp<=day:continue
            link=urlkey(url)
            name_key=re.sub(r'[\s　]+','',title)
            if link in seen or name_key in seen:continue
            body=clean(source.get('excerpt') or source.get('summary'))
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
                row['verified_at']=(source.get('verified_at') or record.get('lastSuccessAt') or checked)[:10]
                if (kind_source=='campus' and record.get('status')=='stale') or (kind_source=='reviewed' and not fresh and row['verified_at']<day):
                    row['stale']=True
                deadline=source.get('deadline') or verified_deadline(body)
                if deadline:row.update(deadline=deadline,events=[[deadline,'','报名或申请截止']])
                row['summary']=source.get('brief') or student_brief(title,body) or student_facts(body)
            else:row=dict(source)
            row.update(school_code=code,category=result['category'],scope=result['scope'],relevance=result['reason'])
            if kind_source=='reviewed':
                column=source.get('source_url') or url
                if web(column) and not any(s['url']==column for s in sources):
                    sources.append({'url':column,'name':source.get('source') or entry['name'],'status':'verified','count':1})
            rows.append(row)
            kind=result['opportunity']
            if code=='xjtu' and re.search(r'第\s*38\s*届.{0,5}腾飞杯',title):
                original=next((p for p in projects if p['id']=='opp_tt'),None)
                if original:
                    row['related_project_id']=original['id']
                    continue
            if not kind or link in by_url or stamp<recent:continue
            deadline=row.get('deadline')
            if (deadline and deadline<day) or (not deadline and stamp<open_window):continue
            project=dict(row,opptype=kind,group='机会',offerOrder=2,tags=[TAGS[kind]],line=entry['name']+' · '+kind,availability='报名状态见原文' if not deadline else '',brief=row.get('summary',''),who='参加资格与提交要求见校方原文。')
            projects.append(project)
            by_url[link]=project
        rows.sort(key=lambda r:r['published_at'],reverse=True)
        current_rows=[r for r in rows if r['published_at']>=recent]
        relevant=[r for r in rows if r['published_at']>=recent or any(e[0]>=day for e in r['events'])]
        archive_only=bool(rows and not relevant)
        rows=relevant or rows[:8]
        notices[code]=rows
        school.update(archive_only=archive_only,recent_notice_count=len(current_rows))
        school.update(ok=source_status=='ready',source_status=source_status,checked_at=checked,fetched=(checked if fresh else day if extra_live else max(previous,record.get('lastSuccessAt') or '',max((r.get('verified_at','') for r in extra.get('items',[])),default='')))[:10],sources=sources,notice_count=len(rows),root=code=='xjtu')
        if record.get('partial'):school['partial']=True
        if old_school.get('short'):school['short']=old_school['short']
        school_rows.append(school)
        summary['readable']+=school['ok']
        summary['with_notices']+=bool(rows)
        summary['notices']+=len(rows)
        summary['with_recent_notices']+=bool(current_rows)
        summary['recent_notices']+=len(current_rows)
        summary['archive_only_schools']+=archive_only
        summary['source_rows']+=len(sources)
    if len({s['code'] for s in schools})!=len(schools) or not school_rows:raise ValueError('Invalid school directory')
    return {**old,'schema':3,'date':day,'legacy_date':old['date'],'rules_revision':RULE_REVISION,'schools':school_rows,'notices':notices,'projects':projects,'coverage':summary,'directory':{'as_of':'2026-06-17','source':MOE}}
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for key,default in [('legacy',HERE/'online-v2/data/workspace-v2.json'),('schools',HERE/'schools.json'),('raw',HERE/'collector-output.json'),('indexed',HERE/'indexed.json'),('out',HERE/'data-v3.json')]:ap.add_argument('--'+key,type=Path,default=default)
    args=ap.parse_args()
    extra=read(args.indexed) if args.indexed.exists() else {}
    package=build(read(args.legacy),read(args.schools),read(args.raw),extra,datetime.now(TZ).date())
    save(args.out,package)
    print(json.dumps(package['coverage']),len(package['projects']),'projects')

