"""Collect missing schools only and merge verified additions without downgrading other sources."""
import copy
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile
from datetime import datetime
from compose import TZ, HERE, read, save
from freshness import totals,validate
from refresh import prior_state,refresh

def targets(previous,day):
    if previous['date']>day:raise ValueError('Future snapshot')
    return [s['code'] for s in previous['schools'] if s.get('site') and
            (previous['date']<day or not s.get('verified_notice_count') or not s.get('source_readable'))]

def merge(previous,candidate,codes):
    validate(candidate)
    if candidate['date']<previous['date']:raise ValueError('Older snapshot')
    wanted=set(targets(previous,candidate['date']))
    if set(codes)!=wanted:raise ValueError('Unexpected school selection')
    by_code={s['code']:s for s in candidate['schools']}
    if set(by_code)!=set(previous['notices']) or set(candidate['notices'])!=set(previous['notices']):
        raise ValueError('School directory changed')
    updated={c for c in wanted if by_code[c]['verified_notice_count']>0}
    if not updated:return previous,[]
    # If the whole daily job was missed, every known school was checked. Use the full validated build.
    if previous['date']<candidate['date']:
        return candidate,sorted(updated)
    combined=copy.deepcopy(previous)
    for i,s in enumerate(previous['schools']):
        code=s['code']
        if code not in updated:continue
        if by_code[code]['verified_notice_count']<s.get('verified_notice_count',0):
            raise ValueError('Refusing a downgrade for '+code)
        combined['schools'][i]=by_code[code]
        combined['notices'][code]=candidate['notices'][code]
    # Preserve all other schools and all other data feeds byte-for-byte when serialized.
    for name in ['projects','follow_up']:
        combined[name]=[p for p in previous.get(name,[]) if p.get('school_code') not in updated]
        combined[name].extend(p for p in candidate.get(name,[]) if p.get('school_code') in updated)
    schools=combined['schools']
    summary=combined['coverage']
    summary.update(totals(schools))
    summary.update(with_notices=sum(bool(s['notice_count']) for s in schools),
                   notices=sum(s['notice_count'] for s in schools),
                   with_recent_notices=sum(bool(s['recent_notice_count']) for s in schools),
                   recent_notices=sum(s['recent_notice_count'] for s in schools),
                   archive_only_schools=sum(s['archive_only'] for s in schools),
                   source_rows=sum(len(s['sources']) for s in schools))
    combined['generated_at']=candidate['generated_at']
    if combined['generated_at']<=previous.get('generated_at',''):raise ValueError('Clock did not advance')
    validate(combined)
    return combined,sorted(updated)

def run(root,raw_override=None):
    root=Path(root)
    path=root/'data/workspace-v3.json'
    previous=read(path)
    day=datetime.now(TZ).date().isoformat()
    codes=targets(previous,day)
    if not codes:return previous,[],[]
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        raw=folder/'raw.json'
        if raw_override:
            raw=Path(raw_override)
        else:
            save(raw,prior_state(previous))
            subprocess.run([sys.executable,'-B',str(HERE/'collector/collect.py'),'--out',str(raw),
                            '--cache',str(folder/'cache'),'--fresh-hours','0','--workers','7','--codes',*codes],
                           check=True,stdout=subprocess.DEVNULL,timeout=2800)
        records=read(raw)['schools']
        if not all(c in records and records[c].get('checkedAt','')[:10]==day for c in codes):
            raise ValueError('Incomplete or outdated school checks')
        if not any(records[c].get('status')=='ok' and any(not n.get('stale') for n in records[c]['items']) for c in codes):
            return previous,codes,[]
        if datetime.now(TZ).date().isoformat()!=day:raise ValueError('Run crossed midnight')
        # Use a private staging directory; the downloaded original remains unchanged on all failures.
        stage=folder/'stage'
        (stage/'data').mkdir(parents=True)
        for source in [path,root/'data/workspace-v2.json',root/'feed.json',*(root/'data').glob('*/raw.json')]:
            if not source.is_file():continue
            target=stage/source.relative_to(root)
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(source,target)
        candidate=refresh(stage,raw)
        if candidate['date']!=day:raise ValueError('Run crossed midnight')
        feed,updated=merge(previous,candidate,codes)
        return feed,codes,updated
