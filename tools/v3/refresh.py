"""Refresh the public student feed. Network failures retain previous student records."""
import argparse
import collections
import json
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from compose import RULE_REVISION, TZ, build, read, save

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]

def prior_state(feed):
    projects={p['url']:p for p in feed.get('projects',[])}
    schools={}
    for school in feed['schools']:
        code=school['code']
        retained=[]
        for item in feed['notices'].get(code,[]):
            record={k:item[k] for k in ('id','url','title','published_at','source','source_url','deadline','events') if k in item}
            record.update(school_code=code,summary='',brief=item.get('summary',''),verified_at=item.get('verified_at') or school.get('fetched',''),stale=True)
            record['reviewed']={'keep':True,'category':item['category'],'opportunity':projects.get(item['url'],{}).get('opptype'),'scope':item.get('scope','school'),'reason':item.get('relevance','上次核验的学生通知')}
            retained.append(record)
        schools[code]={'name':school['name'],'items':retained,'checkedAt':school.get('checked_at',''),'lastSuccessAt':school.get('fetched',''),'sources':[]}
    return {'schema':1,'schools':schools}

def refresh(root, raw_override=None):
    legacy=read(root/'data/workspace-v2.json')
    dest=root/'data/workspace-v3.json'
    schools=read(HERE/'schools.json')
    previous=read(dest) if dest.exists() else None
    prior=prior_state(previous) if previous and previous.get('rules_revision')==RULE_REVISION else None
    with tempfile.TemporaryDirectory() as temp:
        folder=Path(temp)
        raw=folder/'raw.json'
        if raw_override:raw=raw_override
        else:
            if prior:save(raw,prior)
            subprocess.run([sys.executable,str(HERE/'collector/collect.py'),'--schools',str(HERE/'schools.json'),'--out',str(raw),'--hints',str(HERE/'collector/hints.json'),'--cache',str(folder/'cache'),'--workers','9','--pages','12','--articles','18'],check=True)
        records=read(raw)
        if set(records['schools'])!={s['code'] for s in schools}:raise ValueError('Incomplete set of school checks')
        if not any(s.get('status')=='ok' for s in records['schools'].values()):raise ValueError('No readable sources, preserving the published snapshot')
        if prior and not raw_override:
            for code,campus in records['schools'].items():
                old_ids={i['url']:i['id'] for i in prior['schools'][code]['items']}
                for current in campus['items']:
                    if current['url'] in old_ids:current['id']=old_ids[current['url']]
                seen={i['url'] for i in campus['items']}
                campus['items'].extend(i for i in prior['schools'][code]['items'] if i['url'] not in seen)
        feed=build(legacy,schools,records,read(HERE/'reviewed.json'),datetime.now(TZ).date())
        save(dest,feed)
        print(json.dumps(feed['coverage'],ensure_ascii=False))
    return feed

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--root',type=Path,default=ROOT)
    p.add_argument('--input',type=Path,help='Reuse a completed collection file')
    a=p.parse_args()
    refresh(a.root,a.input)

