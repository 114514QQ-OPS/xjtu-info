"""Build the self-contained Shaanxi campus site from a validated V3 feed."""
import argparse
import base64
import json
import re
from pathlib import Path

WEB = Path(__file__).resolve().parent / 'web'
STYLE = ['style', 'responsive', 'workspace', 'opportunities', 'province']
SCRIPT = ['bootstrap', 'core', 'planner', 'features', 'details', 'province', 'opportunities', 'app', 'sync']


def read(name):
    return (WEB / name).read_text(encoding='utf-8-sig')


def build(src, target, version='3.0.2', code=4, ui=30003):
    data = json.loads(src.read_bytes())
    if data.get('schema') != 3 or not data.get('schools'):
        raise ValueError('Expected a V3 workspace with schools')
    schools = data['schools']
    codes = [s['code'] for s in schools]
    if any(not isinstance(c, str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,40}', c) for c in codes) or len(codes) != len(set(codes)):
        raise ValueError('Invalid or duplicate school codes')
    for key in ['notices', 'projects', 'jobs', 'exam', 'contest', 'grad', 'sources']:
        if key not in data:
            raise ValueError(f'Missing feed field {key}')
    pwa = target.name == 'index.html'
    manifest = ('<link rel="manifest" href="./manifest.webmanifest">\n'
                '<link rel="apple-touch-icon" href="./icon-180.png">\n'
                '<link rel="icon" href="./icon-48.png">') if pwa else ''
    values = {
        'STYLE': '\n'.join(read(f'{name}.css') for name in STYLE),
        'SCRIPT': '\n'.join(read(f'{name}.js') for name in SCRIPT),
        'FONT': base64.b64encode((WEB / 'body.woff2').read_bytes()).decode(),
        'LICENSE': 'Noto Sans SC © 2014–2021 Adobe\n' + read('OFL.txt'),
        'DATA': json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('<', r'\u003c'),
        'VERSION': version, 'CODE': str(code), 'UI': str(ui),
        'MANIFEST': manifest, 'PWA': 'true' if pwa else 'false'
    }
    script = re.sub(r'@@(DATA|VERSION|CODE|UI|PWA)@@', lambda m: values[m[1]], values['SCRIPT'])
    values['SCRIPT'] = script
    page = re.sub(r'@@([A-Z]+)@@', lambda m: values[m[1]], read('template.html'))
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(page.encode('utf-8'))
    print(f'{target} · UI {ui} · {len(schools)} schools · {data["date"]}')


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--data', required=True, type=Path)
    p.add_argument('--out', required=True, type=Path)
    p.add_argument('--version', default='3.0.2')
    p.add_argument('--code', type=int, default=4)
    p.add_argument('--ui-version', type=int, default=30003)
    args = p.parse_args()
    build(args.data, args.out, args.version, args.code, args.ui_version)
