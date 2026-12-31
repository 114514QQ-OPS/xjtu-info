"""Refresh the public student feed. Network failures retain previous student records."""
import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from compose import RULE_REVISION, TZ, build, read, save
from freshness import legacy_evidence, validate
from report import write_summary

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]

def prior_state(feed):
    projects={p['url']:p for p in feed.get('projects',[])}
    schools={}
    for school in feed['schools']:
        code=school['code']
        retained=[]
        for item in feed['notices'].get(code,[]):
            record={k:item[k] for k in ('id','url','title','published_at','source','source_url','deadline','deadline_time','before_date','events') if k in item}
            record.update(school_code=code,summary='',brief=item.get('summary',''),verified_at=item.get('verified_at',''),stale=True)
            record['reviewed']={'keep':True,'category':item['category'],'opportunity':projects.get(item['url'],{}).get('opptype'),'scope':item.get('scope','school'),'reason':item.get('relevance','上次核验的学生通知')}
            retained.append(record)
        schools[code]={'name':school['name'],'items':retained,'checkedAt':school.get('checked_at',''),'lastSuccessAt':school.get('fetched',''),'sources':school.get('sources',[])}
    return {'schema':1,'schools':schools}

def retain_details(feed,previous):
    """Restore only previously published details for the same article, never old dates."""
    if not previous:
        return
    def key(x):
        return (x.get('school_code'),x.get('url'),x.get('published_at'),x.get('title'))
    old={key(n):n for rows in previous['notices'].values() for n in rows}
    for row in [n for group in feed['notices'].values() for n in group]+feed['projects']:
        original=old.get(key(row))
        if not original:continue
        # Freshly published text and attachments take precedence over cached copies.
        fields=('summary','excerpt','atts','res','material','where','who') if row.get('stale') else ('summary',)
        for name in fields:
            if not row.get(name) and original.get(name):
                row[name]=original[name]

def up_to_date(previous,legacy,day):
    return bool(previous and previous.get('date')==day and previous.get('legacy_date')==legacy.get('date')
                and previous.get('input_revision')==legacy.get('_revision')
                and previous.get('rules_revision')==RULE_REVISION and previous.get('coverage',{}).get('notices'))

def refresh(root, raw_override=None, if_needed=False):
    legacy=read(root/'data/workspace-v2.json')
    legacy_evidence(root,legacy)
    revision=hashlib.sha256(json.dumps(legacy,ensure_ascii=False,sort_keys=True).encode()).hexdigest()[:16]
    dest=root/'data/workspace-v3.json'
    schools=read(HERE/'schools.json')
    previous=read(dest) if dest.exists() else None
    if if_needed and up_to_date(previous,{'date':legacy['date'],'_revision':revision},datetime.now(TZ).date().isoformat()):
        print('今日数据与已发布版本一致，跳过重复采集。')
        write_summary(previous)
        return previous
    prior=prior_state(previous) if previous else None
    with tempfile.TemporaryDirectory() as temp:
        folder=Path(temp)
        raw=folder/'raw.json'
        if raw_override:raw=raw_override
        else:
            if prior:save(raw,prior)
            subprocess.run([sys.executable,str(HERE/'collector/collect.py'),'--schools',str(HERE/'schools.json'),'--out',str(raw),'--hints',str(HERE/'collector/hints.json'),'--cache',str(folder/'cache'),'--workers','9','--pages','12','--articles','18'],check=True)
        records=read(raw)
        if set(records['schools'])!={s['code'] for s in schools}:raise ValueError('Incomplete set of school checks')
        if not any(s.get('status')=='ok' and any(not r.get('stale') for r in s['items']) for s in records['schools'].values()):
            raise ValueError('No current articles, preserving the published snapshot')
        if prior:
            for code,campus in records['schools'].items():
                old_ids={i['url']:i['id'] for i in prior['schools'][code]['items']}
                for current in campus['items']:
                    if current['url'] in old_ids:current['id']=old_ids[current['url']]
                seen={i['url'] for i in campus['items']} | set(campus.get('retired',[]))
                campus['items'].extend(i for i in prior['schools'][code]['items'] if i['url'] not in seen)
        now=datetime.now(TZ)
        feed=build(legacy,schools,records,read(HERE/'reviewed.json'),now.date(),moment=now)
        feed['input_revision']=revision
        retain_details(feed,previous)
        validate(feed)
        write_summary(feed,records)
        if not feed['coverage']['verified_notices']:
            raise ValueError('No verifiable student notices, retaining last published snapshot')
        if previous and previous.get('date','')>feed['date']:
            raise ValueError('Refusing to replace a more recent snapshot')
        save(dest,feed)
        print(json.dumps(feed['coverage'],ensure_ascii=False))
    return feed

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--root',type=Path,default=ROOT)
    p.add_argument('--input',type=Path,help='Reuse a completed collection file')
    p.add_argument('--if-needed',action='store_true',help='Skip a completed daily refresh')
    a=p.parse_args()
    refresh(a.root,a.input,a.if_needed)

