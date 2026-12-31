from collections import Counter
import configparser
from itertools import chain
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import tomllib

from gi.repository import GLib
from catalog import full_colour
from render import Style, curated, analyse

HOME = Path.home()
DATA = Path(os.getenv('XDG_DATA_HOME',HOME/'.local/share'))
CONFIG = Path(os.getenv('XDG_CONFIG_HOME',HOME/'.config'))
STATE = Path(os.getenv('XDG_STATE_HOME',HOME/'.local/state'))
CURRENT = STATE/'omarchy/current'
ROOTS = list(dict.fromkeys([DATA,DATA/'flatpak/exports/share',Path('/var/lib/flatpak/exports/share'),
                            *map(Path,os.getenv('XDG_DATA_DIRS','/usr/local/share:/usr/share').split(':'))]))
SETS = {'graphite':'Graphite','etched':'Graphite-Etched'}
SAFE = re.compile(r'[\w.+-]+')
CONTEXTS = dict(apps='Applications',places='Places',devices='Devices',status='Status',mimetypes='MimeTypes')


def discover():
    seen, entries = set(), {}
    for base in ROOTS:
        directory = base/'applications'
        for file in sorted(directory.rglob('*.desktop')):
            key = '-'.join(file.relative_to(directory).parts)[:-8]
            if key in seen:
                continue
            config = configparser.ConfigParser(interpolation=None,strict=False)
            try:
                config.read(file,encoding='utf-8')
                entry = config['Desktop Entry']
            except (configparser.Error,KeyError,UnicodeError):
                continue
            seen.add(key)
            if entry.get('Hidden','').lower()=='true' or entry.get('Type')!='Application':
                continue
            icon = entry.get('Icon') or key
            name = re.sub(r'\.(png|svg|xpm)$','',Path(icon).name,flags=re.I)
            cats = entry.get('Categories','').split(';')
            for stem in (name,key):
                if SAFE.fullmatch(stem):
                    entries.setdefault(stem,(icon,cats,name))
    for key in ('dock-apps','dock-security'):
        entries[key]=(key,[],key)
    catalog = Path(os.getenv('NYX_SECURITY_CATALOG','/var/lib/nyx/security-tools.json'))
    if catalog.exists():
        for tool in json.loads(catalog.read_text())['tools']:
            key = tool['name']
            if SAFE.fullmatch(key):
                source = {'caido-desktop':'caido', 'caido-cli':'caido', 'rz-cutter':'cutter',
                      'rz-ghidra':'ghidra'}.get(key,key)
            entries['sec-'+key] = (source,tool.get('categories',[]),source)
    return entries


def sources(icon,name):
    if Path(icon).is_absolute():
        yield Path(icon)
    yield STATE/'graphite-icons/originals'/(name+'.svg')
    for base in ROOTS:
        for size in ('scalable','256x256','512x512','128x128','96x96','64x64','48x48','32x32','24x24','16x16'):
            for ext in ('.svg','.png','.xpm'):
                yield base/'icons/hicolor'/size/'apps'/(name+ext)
        for ext in ('.svg','.png','.xpm'):
            yield base/'pixmaps'/(name+ext)
    for context in ('devices','mimetypes','places','status'):
        yield Path('/usr/share/icons/Adwaita/scalable')/context/(name+'.svg')
    for backup in CURRENT.glob('.*-hicolor-backup'):
        yield backup/(name+'.svg')


def stock(icon,name):
    for file in sources(icon,name):
        if not file.is_file():
            continue
        path = file.resolve()
        if path.is_relative_to(CURRENT/'icons') or any(path.is_relative_to(DATA/'icons'/d) for d in SETS.values()):
            continue
        try:
            return analyse(path)
        except (ValueError,OSError,GLib.Error):
            continue


def index(theme):
    dirs = [f'scalable/{ctx}' for ctx in CONTEXTS]
    result = (f'[Icon Theme]\nName={theme}\nInherits=Adwaita,hicolor\nExample=folder\n'
              f'Directories={",".join(dirs)}\n')
    for directory,context in zip(dirs,CONTEXTS.values()):
        result += f'\n[{directory}]\nSize=64\nMinSize=8\nMaxSize=512\nType=Scalable\nContext={context}\n'
    return result


def build(out,palette=None):
    colors = Path(palette) if palette else CURRENT/'theme/colors.toml'
    palette = tomllib.loads(colors.read_text()) if colors.exists() else {}
    out.mkdir(parents=True,exist_ok=True)
    entries = discover()
    counts, codes, missing = Counter(), {}, []
    with tempfile.TemporaryDirectory(dir=out,prefix='.graphite-') as stage:
        styles = {Path(stage)/directory:Style(look,palette) for look,directory in SETS.items()}
        for base,style in styles.items():
            for ctx in CONTEXTS:
                (base/'scalable'/ctx).mkdir(parents=True)
            (base/'index.theme').write_text(index(base.name))
            for ctx,names,spec in full_colour():
                body = curated(names[0]) or style.catalog(spec)
                for name in names:
                    (base/'scalable'/ctx/(name+'.svg')).write_text(style.svg(body))
        for key,(icon,cats,name) in entries.items():
            art = curated(key) or curated(name)
            data = None if art else stock(icon,name)
            if art:
                counts['curated']+=1
            elif data is not None:
                counts['logo']+=1
            else:
                counts['fallback']+=1
                missing.append(key)
                word = re.sub('[^A-Z0-9]','',name.split('.')[-1].upper()) or 'APP'
                code = word[:3]
                i = 0
                while code in codes and codes[code]!=name:
                    i += 1
                    code = word[:2]+str(i)
                codes[code]=name
            for base,style in styles.items():
                body = art or (style.logo(data) if data is not None else style.fallback(name,cats,code))
                (base/'scalable/apps'/(key+'.svg')).write_text(style.svg(body))
        for base in styles:
            if shutil.which('gtk-update-icon-cache'):
                subprocess.run(['gtk-update-icon-cache','-ftq',str(base)],check=True)
            target = out/base.name
            old = base.with_name(base.name+'.old')
            if target.exists():
                target.rename(old)
            try:
                base.rename(target)
            except OSError:
                if old.exists():
                    old.rename(target)
                raise
    return dict(counts,tools=sum(k.startswith('sec-') for k in entries),missing=missing)
