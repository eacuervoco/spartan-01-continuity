"""Portal checks with stdlib + Node only; run from any directory. No backend imports."""
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import unquote, urlsplit
import json
import re
import subprocess
import xml.etree.ElementTree as ET

DOCS = Path(__file__).resolve().parents[1]


class Page(HTMLParser):
    def __init__(self, markup):
        super().__init__()
        self.elements = []
        self.feed(markup)

    def handle_starttag(self, tag, attrs):
        self.elements.append((tag, dict(attrs)))


def verify(markup, rendered=False, base=DOCS):
    elements = Page(markup).elements
    ids = [a['id'] for _, a in elements if 'id' in a]
    assert len(ids) == len(set(ids)), 'Duplicate IDs'
    if rendered:
        assert sum(t == 'h1' for t, _ in elements) == 1
    labels = {a.get('for') for t, a in elements if t == 'label'}
    for tag, attrs in elements:
        if tag in ('input', 'select', 'textarea'):
            assert attrs.get('id') in labels, f'Label missing: {attrs}'
        for attr in ('src', 'href'):
            if attr not in attrs:
                continue
            url = urlsplit(attrs[attr])
            if url.scheme or url.netloc:
                # Solo enlaces de lectura: los recursos de ejecución siguen siendo locales.
                assert tag == 'a' and attr == 'href' and url.scheme == 'https'
                assert not url.query and not url.username and not url.password
                assert url.netloc in ('github.com', 'eacuervoco.github.io'), attrs[attr]
                if url.netloc == 'github.com':
                    prefix = '/eacuervoco/spartan-01-continuity'
                    assert url.path == prefix or url.path.startswith(prefix + '/'), attrs[attr]
                    if url.path != prefix:
                        match = re.fullmatch(re.escape(prefix) + r'/(blob|tree)/([0-9a-f]{40})(?:/(.+))?', url.path)
                        assert match, f'Use permanent commit links: {attrs[attr]}'
                        kind, commit, path = match.groups()
                        assert commit in (
                            '75cb6f006b7b7230f85ae233896f44b5e98f306c',
                            '24939068097c2dbc8ad93655efdcb6e834554a78',
                            '4dae994570ed104ae9abd43aecc294183bcd920b',
                        )
                        assert kind != 'blob' or path
                        target = f'{commit}:{path}' if path else f'{commit}^{{tree}}'
                        subprocess.run(['git', 'cat-file', '-e', target], cwd=DOCS.parent, check=True)
                        if url.fragment and path and path.endswith('.md'):
                            content = subprocess.check_output(['git', 'show', target], cwd=DOCS.parent, text=True)
                            headings = re.findall(r'^#+ (.+)$', content, flags=re.M)
                            slugs = {re.sub(r'[^\w\s-]', '', h.lower()).replace(' ', '-') for h in headings}
                            assert unquote(url.fragment) in slugs, attrs[attr]
                else:
                    assert url.path == '/spartan-01-continuity/' and not url.fragment
                continue
            if url.fragment:
                assert re.fullmatch(r'(inicio|contenido|implementacion(?:/[A-F])?|requisitos/RF0[123](?:/[A-F])?)', url.fragment) or url.path, attrs[attr]
            assert not url.path.startswith('/'), f'Absolute path: {url.path}'
            if url.path:
                target = (base / unquote(url.path)).resolve()
                assert target.is_relative_to(DOCS) and target.is_file(), f'Missing resource: {url.path}'
                if url.fragment and target.suffix == '.md':
                    headings = re.findall(r'^#+ (.+)$', target.read_text(), flags=re.M)
                    slugs = {re.sub(r'[^\w\s-]', '', h.lower()).replace(' ', '-') for h in headings}
                    assert unquote(url.fragment) in slugs, f'Missing anchor: {attrs[attr]}'


with TemporaryDirectory(prefix='continuity-portal-') as temporary:
    snapshots_path = Path(temporary) / 'views.json'
    subprocess.run(['node', str(DOCS/'checks/portal.test.cjs'), '--snapshots', str(snapshots_path)], check=True)
    snapshots = json.loads(snapshots_path.read_text())
    for markup in snapshots:
        verify(markup, rendered=True)
    verify((DOCS/'index.html').read_text())
    verify((DOCS/'checks/simulacion-rf03.html').read_text(), rendered=True, base=DOCS/'checks')
    ET.parse(DOCS/'assets/data-model.svg')
    for script in (DOCS/'js').glob('*.js'):
        subprocess.run(['node', '--check', str(script)], check=True)
    # Public additions must contain no live API calls, private keys, trackers or remote assets.
    for source in [DOCS/'index.html', *(DOCS/'js').glob('*.js'), *(DOCS/'css').glob('*.css')]:
        text = source.read_text()
        assert not re.search(r'fetch\s*\(|XMLHttpRequest|BEGIN .*PRIVATE KEY|postgres(?:ql)?://', text), source
        assert not re.search(r'<(?:script|link|img)\b[^>]*(?:src|href)=[\"\']https?://|@import|url\(\s*[\"\']?https?://', text), source
    for original, view in [('usuarios','RF01'), ('empresas','RF02'), ('credenciales','RF01'), ('sesiones','RF01')]:
        assert f'public.{original}' in '\n'.join(p.read_text() for p in (DOCS.parent/'database').glob('*.sql'))
    print(f'Portal: {len(snapshots)} rendered snapshots checked; relative resources, permanent source links, internal routes, labels, H1, SVG and JS syntax OK.')
    print('DOM simulado: este comando no evalúa renderizado, móvil ni WCAG; browser-activity4.py verifica el navegador por separado.')
