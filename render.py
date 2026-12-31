"""Render original NyxOS vectors and derive contour accents from installed logos."""
import base64
import io
import json
import re
from pathlib import Path

import gi
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf
import numpy as np
from PIL import Image, ImageFilter

from glyphs import G, label

ROOT = Path(__file__).resolve().parent
ART = {p.stem: p.read_text().split('>', 1)[1].split('</svg>')[0]
       for p in (ROOT / 'curated').glob('*.svg')}
ALIASES = {alias.lower(): key for key, names in json.loads((ROOT/'aliases.json').read_text()).items()
           for alias in names}
CATEGORIES = dict(code='code', exploit='terminal', forensics='search', network='network',
                  passwords='key', recon='search', reversing='chip', webapp='web', wireless='wifi',
                  audiovideo='film', audio='audio', office='doc', development='code', graphics='graphics',
                  utility='gear', system='terminal', game='games', education='books', internet='web')


def curated(name):
    key = name.lower().removeprefix('sec-')
    return ART.get(name.lower()) or ART.get(key) or ART.get(ALIASES.get(key))


def rgb(s):
    return np.array(list(bytes.fromhex(s[1:])), dtype=float)


class Style:
    def __init__(self, look, palette):
        self.etched = look == 'etched'
        def color(key, fallback):
            value = palette.get(key, '')
            return value if re.fullmatch('#[0-9a-fA-F]{6}', value) else fallback
        self.a = color('accent', color('cyan', '#22d3ee'))
        self.b = color('icon_mark', color('magenta', '#d946a8'))
        if self.a.lower() == self.b.lower():
            self.b = '#d946a8' if self.a.lower() != '#d946a8' else '#22d3ee'
        bg = rgb(color('background','#090b0e'))
        fg = rgb(color('bright_foreground',color('foreground','#e4e6e8')))
        if bg.mean() > fg.mean():
            bg,fg = fg,bg
        self.dark, self.bright = bg, fg
        def tone(t):
            return '#'+bytes(np.round(bg*(1-t)+fg*t).astype('uint8')).hex()
        self.edge = tone(.65 if self.etched else .56)
        self.ink = tone(.74)
        self.defs = ('<defs><linearGradient id="metal" x2=".22" y2="1">'+
                     ''.join(f'<stop offset="{x}" stop-color="{tone(t)}"/>' for x,t in
                             [(0,.43),(.42,.26),(1,.13)])+'</linearGradient></defs>')
        self.classes = dict(face=('url(#metal)',self.edge,1.25),light=(tone(.45),tone(.66),1.25),
                            shade=(tone(.13),tone(.43),1.25),hole=(tone(.02),tone(.06),1.25),
                            line=('none',tone(.08),2),ink=('none',self.ink,3.3),
                            cyan=('none',self.a,2.35),pink=('none',self.b,2.35))
        if self.etched:
            for key in ('face','light','shade'):
                self.classes[key] = (tone(.07), self.edge, 1.85)
            self.classes['line'] = ('none',tone(.5),2)

    def svg(self, body):
        def style(m):
            fill,stroke,width = self.classes[m[1]]
            return f'fill="{fill}" stroke="{stroke}" stroke-width="{width}"'
        text = re.sub('class="(\\w+)"',style,body)
        return ('<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
                'width="64" height="64" viewBox="0 0 64 64" stroke-linecap="round" stroke-linejoin="round">'
                + (self.defs if 'url(#metal)' in text else '') + text + '</svg>\n')

    def glyph(self, mark, x, y, scale):
        return (f'<path transform="translate({x} {y}) scale({scale})" d="{G[mark]}" '
                f'fill="none" stroke="{self.ink}" stroke-width="{1.55 if self.etched else 2}"/>')

    def catalog(self, spec):
        mark,kind = spec['mark'],spec['kind']
        if kind in ('folder','file'):
            body = ART['files' if kind=='folder' else 'writer']
            if kind=='file':
                body = body.split('<path class="line"')[0]+accents('M11 6H23','M44 58H52')
            if mark in G:
                return body+self.glyph(mark,21,25,0.92)
            if mark == 'open':
                return body+'<path class="light" d="M4 53L11 31H62L56 53Z"/>'
            if mark:
                return body+label(mark.split(':')[-1][:3].upper(),32,36,10,self.ink)
            return body
        if mark in ART:
            return ART[mark]
        return self.glyph(mark,6,4,2.15)+accents('M17 59H30','M36 59H44')

    def fallback(self, name, categories, code):
        mark = next((CATEGORIES[c.lower()] for c in categories if c.lower() in CATEGORIES),'app')
        return (self.glyph(mark,13,0,1.58)+label(code,32,48,12,self.ink)
                +accents('M13 40H25','M43 40H51'))

    def logo(self, data):
        luma,alpha,rim,detail,cyan,pink = data
        if self.etched:
            t = .055+.11*luma+.57*rim+.48*detail
        else:
            t = .095+.36*luma+.34*rim+.24*detail
        out = self.dark+(self.bright-self.dark)*t.clip(0,.85)[:,:,None]
        out[cyan],out[pink] = rgb(self.a),rgb(self.b)
        image = Image.fromarray(np.dstack((out,alpha)).astype('uint8'))
        f = io.BytesIO()
        image.save(f,'PNG')
        uri = base64.b64encode(f.getvalue()).decode()
        return f'<image x="3" y="3" width="58" height="58" xlink:href="data:image/png;base64,{uri}"/>'


def accents(a,b):
    return f'<path class="cyan" d="{a}"/><path class="pink" d="{b}"/>'


def isolate(canvas):
    """Remove a near-uniform square backing only when a separate mark survives."""
    rgba = np.asarray(canvas)
    opaque = rgba[:,:,3] > 160
    if opaque.mean() < .57:
        return canvas
    y,x = np.indices(opaque.shape)
    border = np.maximum(abs(x-96),abs(y-96))
    band = (border >= 66) & (border < 71)
    if opaque[band].mean() < .90:
        return canvas
    rgb = rgba[:,:,:3].astype(float)
    bg = np.median(rgb[band & opaque],axis=0)
    diff = abs(rgb-bg).max(axis=2)
    if (diff[band]<30).mean() < .75:
        return canvas
    cut = max(48,np.percentile(diff[band],75)+24)
    interior = np.asarray(canvas.getchannel('A').filter(ImageFilter.MinFilter(15))) > 160
    mark = (diff>cut) & interior
    if not .055 < mark.mean() < .49 or mark[border>75].sum()>160:
        return canvas
    alpha = np.clip((diff-cut+5)/10,0,1)*interior
    result = canvas.copy()
    result.putalpha(Image.fromarray((alpha*255).astype('uint8')))
    result = result.crop(result.getbbox())
    scale = 170/max(result.size)
    result = result.resize(tuple(max(1,round(v*scale)) for v in result.size),Image.Resampling.LANCZOS)
    canvas = Image.new('RGBA',(192,192))
    canvas.paste(result,((192-result.width)//2,(192-result.height)//2))
    return canvas


def analyse(path):
    """Preserve silhouette and internal boundaries, including equal-luminance colors."""
    pix = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(path),192,192,True)
    src = Image.frombytes('RGBA' if pix.get_has_alpha() else 'RGB',
                          (pix.get_width(),pix.get_height()),pix.get_pixels(),'raw',
                          'RGBA' if pix.get_has_alpha() else 'RGB',pix.get_rowstride()).convert('RGBA')
    bounds = src.getbbox()
    if not bounds:
        raise ValueError('Empty logo')
    src = src.crop(bounds)
    src.thumbnail((180,180),Image.Resampling.LANCZOS)
    canvas = Image.new('RGBA',(192,192))
    canvas.paste(src,((192-src.width)//2,(192-src.height)//2))
    canvas = isolate(canvas)
    a = canvas.getchannel('A')
    alpha = np.asarray(a)
    mask = np.asarray(a.point(lambda v: 255 if v>90 else 0).filter(ImageFilter.MinFilter(11)))
    rim = (alpha>90)&(mask==0)
    img = np.asarray(canvas,dtype=float)[:,:,:3]/255
    grey = img @ [.30,.56,.14]
    y,x = np.indices(alpha.shape)
    if not rim.any():
        raise ValueError('Transparent logo')
    low,high = np.percentile(grey[alpha>90],[5,95])
    if high-low < .17:
        luma = .18+.66*(1-y/192)
    else:
        luma = .74*np.clip((grey-low)/(high-low),0,1)+.26*(1-y/192)
    detail = np.zeros_like(grey)
    for axis in [0,1]:
        delta = np.abs(np.roll(img,2,axis)-np.roll(img,-2,axis)).max(axis=2)
        detail = np.maximum(detail,delta*2)
    detail = np.where(mask>0,detail.clip(0,1),0)
    # Two short, opposed highlights follow the actual outer contour.
    yy,xx = np.where(rim)
    def segment(sign, length):
        i = np.argmin(sign*(xx+yy)+.012*(xx-yy)**2)
        distance = (xx-xx[i])**2+(yy-yy[i])**2
        idx = np.argsort(distance)[:min(length,len(xx)//3)]
        result = np.zeros_like(rim)
        result[yy[idx],xx[idx]]=True
        return result
    return luma,alpha,rim,detail,segment(1,300),segment(-1,195)
