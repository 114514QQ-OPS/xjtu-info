"""Generate the Actions summary from aggregate diagnostics, never raw articles."""
import os
from pathlib import Path

def outcome(record):
    info=record.get('diagnostics',{})
    if info.get('articles'):
        return '读到原文，未收录新的学生通知'
    if info.get('pages') and not info.get('candidate_count'):
        return '栏目可读，未发现候选通知'
    errors=info.get('failures',{})
    if not errors:return '未读到通知明细'
    return '、'.join(f'{k} {n} 次' for k,n in sorted(errors.items(),key=lambda item:-item[1])[:3])

def summary(feed,records):
    counts=feed['coverage']
    lines=['## 陕西高校学生通知', '',
           f"数据日期 {feed['date']}，原版数据日期 {feed['legacy_date']}。",
           f"名录 {counts['schools']} 所，公开页面可读 {counts['readable']} 所，核验到学生通知 {counts['verified_schools']} 所，全部沿用 {counts['cached_only_schools']} 所。",
           f"共 {counts['notices']} 条，核验 {counts['verified_notices']} 条，沿用 {counts['cached_notices']} 条。核验日期与发布日期分别记录。",'',
           '| 未核验到学生通知的院校 | 沿用条数 | 最近一次核验 | 本次读取情况 |','| --- | ---: | --- | --- |']
    for s in feed['schools']:
        if s['verified_notice_count']:continue
        row=records['schools'][s['code']]
        lines.append(f"| {s['name']} | {s['cached_notice_count']} | {s['fetched'] or '暂无'} | {outcome(row)} |")
    return '\n'.join(lines)+'\n'

def write_summary(feed,records=None):
    path=os.environ.get('GITHUB_STEP_SUMMARY')
    if not path:return
    content=summary(feed,records) if records else '本日已完成核验，原版数据没有变化，已跳过重复采集。\n'
    with Path(path).open('a',encoding='utf8') as f:f.write(content)
