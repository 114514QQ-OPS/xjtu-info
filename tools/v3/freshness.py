"""Track the evidence for each article separately from its publication and the build clock."""
from datetime import date
import json
from pathlib import Path

def stamp(value, day):
    text=str(value or '')[:10]
    try:
        return text if date.fromisoformat(text).isoformat()==text and text<=day else ''
    except ValueError:
        return ''

def legacy_evidence(root, legacy):
    """V2 can regenerate a school feed from a previous raw file. Check original retrieval dates."""
    for school in legacy['schools']:
        code=school['code']
        rows=legacy['notices'].get(code,[])
        if not rows:continue
        path=Path(root)/('feed.json' if code=='xjtu' else f'data/{code}/raw.json')
        if not path.exists():
            school['evidence_missing']=True
            continue
        try:
            payload=json.loads(path.read_bytes())
            when=payload.get('stats',{}).get('today') if code=='xjtu' else payload.get('fetched_at')
            links={n.get('url') for n in payload['items'] if n.get('url')}
        except (ValueError,KeyError,TypeError,AttributeError,OSError):
            school['evidence_missing']=True
            continue
        for row in rows:
            row['_observed']=when if row.get('url') in links else ''

def evidence(source, kind, school, record, day):
    """A successful site response alone proves nothing about a cached article."""
    if kind=='campus':
        when=source.get('verified_at')
        if source.get('stale') or record.get('status')!='ok':
            return stamp(when,day),False
        when=stamp(when or record.get('checkedAt'),day)
        return when,when==day and stamp(record.get('checkedAt'),day)==day
    if kind=='reviewed':
        when=stamp(source.get('verified_at'),day)
        return when,when==day and not source.get('stale')
    when=stamp(source.get('_observed',source.get('verified_at') or school.get('fetched')),day)
    if school.get('evidence_missing'):return stamp(source.get('verified_at'),day),False
    return when,bool(when==day and school.get('ok') and not source.get('stale'))

def order_sources(entries, school, record, day):
    ranked=[]
    for source,kind in entries:
        when,live=evidence(source,kind,school,record,day)
        ranked.append((source,kind,when,live))
    # Stable sort gives a current source priority over a stale duplicate; prefer richer V2 details on ties.
    return sorted(ranked,key=lambda z:(z[3],z[2]),reverse=True)

def mark(row,when,live):
    row.pop('_observed',None)
    if when and when<row['published_at']:when,live='',False
    row['verified_at']=when
    if not live:
        row['stale']=True
        row['is_new']=False
    else:
        row.pop('stale',None)
        if row.get('is_new') and row['published_at']!=when:row['is_new']=False

def summarize(school, rows, readable, checked, day):
    verified=sum(1 for row in rows if not row.get('stale') and row.get('verified_at')==day)
    cached=len(rows)-verified
    if verified:
        status='ready'
    elif rows:
        status='stale'
    elif not school.get('site'):
        status='pending'
    else:
        status='empty' if readable else 'failed'
    latest=max((row['verified_at'] for row in rows),default='')
    school.update(source_status=status,ok=bool(verified),source_readable=bool(readable),
                  checked_at=checked,fetched=latest,notice_count=len(rows),
                  verified_notice_count=verified,cached_notice_count=cached)
    if verified and cached:school['partial']=True

def totals(schools):
    return {
        'readable':sum(s['source_readable'] for s in schools),
        'verified_schools':sum(s['verified_notice_count']>0 for s in schools),
        'cached_only_schools':sum(s['source_status']=='stale' for s in schools),
        'mixed_schools':sum(bool(s['verified_notice_count'] and s['cached_notice_count']) for s in schools),
        'verified_notices':sum(s['verified_notice_count'] for s in schools),
        'cached_notices':sum(s['cached_notice_count'] for s in schools),
    }

def validate(feed):
    day=feed['date']
    counts=feed['coverage']
    assert_counts=totals(feed['schools'])
    if any(counts.get(k)!=v for k,v in assert_counts.items()):
        raise ValueError('Inconsistent verification totals')
    if counts['verified_notices']+counts['cached_notices']!=counts['notices'] or counts['verified_schools']+counts['cached_only_schools']!=counts['with_notices']:
        raise ValueError('Inconsistent student notice totals')
    for school in feed['schools']:
        rows=feed['notices'][school['code']]
        good=sum(not n.get('stale') for n in rows)
        if good!=school['verified_notice_count'] or len(rows)-good!=school['cached_notice_count'] or bool(good)!=school['ok']:
            raise ValueError('Incorrect school status '+school['code'])
        for n in rows:
            if n.get('stale') and n.get('is_new'):raise ValueError('New flag on retained notice')
            if not n.get('stale') and n.get('verified_at')!=day:raise ValueError('No same-day evidence')
            if n.get('verified_at','')>day or '_observed' in n:raise ValueError('Invalid provenance')
