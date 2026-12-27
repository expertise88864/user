#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Draw the small pictures beside the articles, and the body map (approved 2026-12-27, D-49).

Writes assets/tiles.svg: one <symbol> per picture. A page shows one with
<svg viewBox="0 0 240 200"><use href="/assets/tiles.svg?v=...#zoster"/></svg>, so the
drawings are downloaded once. Colours are CSS variables the page provides (PALETTE below,
kept in assets/dn-below-fold.css), which is how the same file serves light and dark.
A shared file cannot use classes, clip paths or gradients in every browser: styles are
written on each shape.

    python _gen_tiles.py            # write
    python _gen_tiles.py --check    # exit 1 when the file or the palette is out of date
"""
import math
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "assets" / "tiles.svg"
CSS = ROOT / "assets" / "dn-below-fold.css"
LIGHT = {'ink': '#262523', 'slate': '#46607a', 'air': '#e3e9ed', 'epi': '#f7e3d3', 'derm': '#eec9b0', 'skin': '#d9a58a', 'blush': '#dc8470', 'horn': '#fbf6ee', 'vessel': '#b5483a', 'fat': '#f1dba6', 'pig': '#6b4636', 'fluid': '#c3d3de'}
DARK = {'ink': '#ece7df', 'slate': '#a9bccd', 'air': '#26323c', 'epi': '#7d5c4b', 'derm': '#5e4438', 'skin': '#b98469', 'blush': '#a85547', 'horn': '#cfc4b4', 'vessel': '#ef9a88', 'fat': '#a88a52', 'pig': '#2c1b14', 'fluid': '#7f98ab'}
STYLES = """.ln,.ln2,.ves,.hair,.hairt,.nerve,.nervet,.hy,.hyc,.med,.ray,.ab,.ab2,.fleck,.crack{fill:none;stroke:var(--ink);stroke-width:var(--lw,1.6);stroke-linecap:round;stroke-linejoin:round}
.ln2{stroke-width:calc(var(--lw,1.6)*.6);opacity:.75}.fleck{stroke:var(--skin);stroke-width:1.1}.ves{stroke:var(--vessel)}.ves2{fill:var(--vessel)}
.hair{stroke-width:calc(var(--lw,1.6)*1.5)}.hairt{stroke-width:calc(var(--lw,1.6)*.8)}
.nerve{stroke:var(--slate);stroke-width:calc(var(--lw,1.6)*2)}.nervet,.hy,.med,.ray{stroke:var(--slate)}.hy{stroke-width:calc(var(--lw,1.6)*1.4)}.hyc{stroke:var(--slate);stroke-width:1}
.ab{stroke:var(--slate);stroke-width:calc(var(--lw,1.6)*1.4)}.ab2{stroke:var(--slate);stroke-width:calc(var(--lw,1.6)*1.4)}.crack{stroke:var(--vessel);stroke-width:1.2}
.air{fill:var(--air)}.epi{fill:var(--epi)}.derm{fill:var(--derm)}.blush{fill:var(--blush);opacity:.42}.horn{fill:var(--horn);stroke:none}.fat{fill:var(--fat)}
.cell{fill:var(--blush);stroke:var(--ink);stroke-width:1}.pigd{fill:var(--pig)}.pig{fill:var(--vessel)}.pigt{fill:var(--pig);opacity:.34}.fluid{fill:var(--fluid)}.cream{fill:var(--horn)}
.blood{fill:var(--vessel);opacity:.8}.capf{fill:var(--slate)}.tube{fill:var(--horn)}.tubeb{fill:var(--slate)}.sig{fill:var(--skin);stroke:var(--ink);stroke-width:1}.face{fill:var(--epi)}.lip{fill:var(--blush);opacity:.75}.papule{fill:var(--vessel)}
.nail{fill:var(--horn);stroke:var(--ink);stroke-width:1}.bone{fill:var(--horn)}.cloth{fill:var(--horn)}.hairf{fill:var(--pig)}.hat{fill:var(--slate)}.cheek{fill:var(--blush);opacity:.4}.shade{fill:var(--slate);opacity:.2}.sunf{fill:var(--skin)}
"""


def palette() -> str:
    block = lambda colours: "".join(f"--il-{name}:{value};" for name, value in colours.items())
    return (f"/* tiles:start (_gen_tiles.py) */:root{{{block(LIGHT)}}}"
            f":root[data-theme=\"dark\"]{{{block(DARK)}}}/* tiles:end */")


def styles() -> dict[str, str]:
    """class name -> its declarations, in stylesheet order (a later rule wins)."""
    found: dict[str, dict[str, str]] = {}
    for names, rules in re.findall(r"([^{}]+)\{([^}]*)\}", STYLES):
        for name in names.split(","):
            found.setdefault(name.strip().lstrip("."), {}).update(
                rule.split(":", 1) for rule in rules.split(";") if rule)
    lines = lambda d: ";".join(f"{k}:{v}" for k, v in d.items()) + (";vector-effect:non-scaling-stroke" if "stroke" in d else "")
    return {name: re.sub(r"var\(--(?!lw)", "var(--il-", lines(d)) for name, d in found.items()}


W,H,S,E=240,200,92,120   # tile size, skin surface, bottom of epidermis

def sm(pts,closed=False,t=.5):
    n=len(pts); d=f'M{pts[0][0]:.1f} {pts[0][1]:.1f}'
    rng=range(n if closed else n-1)
    for i in rng:
        p0=pts[(i-1)%n] if closed or i>0 else pts[i]; p1=pts[i]; p2=pts[(i+1)%n]
        p3=pts[(i+2)%n] if closed or i+2<n else p2
        c1=(p1[0]+(p2[0]-p0[0])*t/3,p1[1]+(p2[1]-p0[1])*t/3); c2=(p2[0]-(p3[0]-p1[0])*t/3,p2[1]-(p3[1]-p1[1])*t/3)
        d+=f'C{c1[0]:.1f} {c1[1]:.1f} {c2[0]:.1f} {c2[1]:.1f} {p2[0]:.1f} {p2[1]:.1f}'
    return d+('Z' if closed else '')
def P(d,c,x=''): return f'<path class="{c}" d="{d}"{x}/>'
def C(x,y,r,c): return f'<circle class="{c}" cx="{x:.1f}" cy="{y:.1f}" r="{r}"/>'
def El(x,y,a,b,c,x_=''): return f'<ellipse class="{c}" cx="{x}" cy="{y}" rx="{a}" ry="{b}"{x_}/>'
def cont(d): # continue a path string without its M
    i=d.index('C'); return 'L'+d[1:i]+d[i:]

def rete_pts(x0=0,x1=W,y=E,amp=7,n=6):
    st=(x1-x0)/n; p=[(x0,y)]
    for i in range(n):
        p+= [(x0+st*(i+.5),y+amp),(x0+st*(i+1),y)]
    return p
def skin(surface=None,rete=None,w=W,h=H,blush=None,flecks=True,seed=1):
    """air / epidermis / dermis with the drawn surface line. All tiles enter and leave at y=S and y=E."""
    surface=surface or [(0,S),(w*.25,S-2),(w*.5,S+1),(w*.75,S-1),(w,S)]
    rete=rete or rete_pts(0,w,n=round(w/40))
    sd=sm(surface); rd=sm(rete); rev=sm(rete[::-1])
    o=f'<rect class="air" width="{w}" height="{h}"/>'
    o+=P(sd+f'L{w} {h}L0 {h}Z','derm')
    if blush: o+=''.join(El(*b,'blush') for b in blush)
    o+=P(sd+cont(rev)+'Z','epi')
    if flecks:
        r=random.Random(seed)
        for i in range(int(w/22)):
            x=r.uniform(8,w-26); y=r.uniform(150,h-10); l=r.uniform(9,16)
            o+=P(f'M{x:.0f} {y:.0f}q{l/2:.0f} {-r.uniform(2,4):.1f} {l:.0f} 0','fleck')
    o+=P(rd,'ln2'); o+=P(sd,'ln')
    return o
def vessel(x,top,bottom=H,w=5):
    return P(f'M{x-w} {bottom}C{x-w-3} {bottom-25} {x-w+1} {top+22} {x-w+1} {top+9}C{x-w+1} {top-2} {x+w-1} {top-2} {x+w-1} {top+9}C{x+w-1} {top+22} {x+w+3} {bottom-25} {x+w} {bottom}','ves')

def d_dermatitis():
    s=[(0,S),(30,S-2),(58,S-4)]
    o=skin([(0,S),(40,S-3),(75,S-6),(120,S-8),(165,S-6),(200,S-3),(240,S)],rete_pts(amp=11),blush=[(120,140,78,34)],seed=3)
    for x,dp,tilt in ((72,22,3),(112,30,-4),(150,20,4)):     # cracks in the barrier
        o+=P(f'M{x-6} {S-9}L{x+tilt} {S+dp}L{x+7} {S-9}Z','air'); o+=P(f'M{x-7} {S-7}C{x-3} {S+4} {x+tilt-2} {S+dp-8} {x+tilt} {S+dp}C{x+tilt+1} {S+dp-10} {x+4} {S+4} {x+8} {S-8}','ln')
    for x,y,l,a in ((84,74,20,-16),(124,70,24,10),(163,75,20,-8),(100,52,13,20),(147,49,12,-25),(186,68,12,14)): # lifting flakes
        o+=f'<g transform="translate({x} {y}) rotate({a})">'+P(f'M{-l/2} 3Q0 {-7} {l/2} 1Q0 {-1} {-l/2} 3Z','horn')+P(f'M{-l/2} 3Q0 {-7} {l/2} 1Q0 {-1} {-l/2} 3Z','ln2')+'</g>'
    for x in (52,132,186): o+=vessel(x,140)
    return o
def follicle(x,open_=5,depth=170):
    return P(f'M{x-open_} {S}C{x-4} {S+30} {x-6} {depth-20} {x-8} {depth-6}C{x-9} {depth+6} {x+9} {depth+6} {x+8} {depth-6}C{x+6} {depth-20} {x+4} {S+30} {x+open_} {S}','epi')+P(f'M{x-open_} {S}C{x-4} {S+30} {x-6} {depth-20} {x-8} {depth-6}C{x-9} {depth+6} {x+9} {depth+6} {x+8} {depth-6}C{x+6} {depth-20} {x+4} {S+30} {x+open_} {S}','ln')
def d_acne():
    su=[(0,S),(48,S-1),(74,S-8),(98,S-27),(120,S-33),(142,S-27),(166,S-8),(192,S-1),(240,S)]
    o=skin(su,[(0,E),(20,E+7),(40,E),(62,E+4),(88,E-10),(108,E-10),(120,E-10),(132,E-10),(152,E-10),(178,E+4),(200,E),(220,E+7),(240,E)],blush=[(120,134,64,50)],seed=5)
    lobes='M106 128C92 118 74 122 74 135C62 138 64 154 77 154C82 164 98 160 104 148Z'
    for f in ('',' transform="translate(240 0) scale(-1 1)"'):
        o+=P(lobes,'fat',f)+P(lobes,'ln',f)
    c='M110 61C109 76 98 96 97 122C96 148 106 160 111 172C114 182 126 182 129 172C134 160 144 148 143 122C142 96 131 76 130 61Z'
    o+=P(c,'epi')+P('M112 58C111 76 102 96 101 118C100 138 109 147 120 147C131 147 140 138 139 118C138 96 129 76 128 58C124 52 116 52 112 58Z','horn')
    for x,y in((117,78),(124,96),(114,112),(126,122),(118,136)): o+=C(x,y,2.1,'pig')
    o+=P(c.replace('Z',''),'ln')+P('M110 61Q120 50 130 61','ln')
    o+=P('M120 176C120 160 121 150 120 142','hair')
    return o
def wartpts():
    p=[]
    bumps=[(66,72),(78,55),(94,43),(111,36),(128,36),(145,43),(160,55),(171,72)]
    return bumps
def d_wart():
    b=wartpts(); d='M0 92C24 90 46 92 60 88'
    prev=(60,88)
    for x,y in b[:]:
        d+=f'C{prev[0]-3:.0f} {prev[1]-13:.0f} {x-3} {y-9} {x+2} {y+3}'; prev=(x+2,y+3)
    d+='C182 74 181 84 186 88C202 91 220 91 240 92'
    re=[(0,E),(20,E+6),(42,E+2),(62,E+20),(76,E-6),(92,E+34),(106,E-14),(120,E+40),(134,E-14),(148,E+34),(164,E-6),(178,E+20),(198,E+2),(220,E+6),(240,E)]
    o=f'<rect class="air" width="{W}" height="{H}"/>'+P(d+f'L{W} {H}L0 {H}Z','derm')+El(120,160,70,26,'blush')+P(d+cont(sm(re[::-1]))+'Z','epi')
    for x in(76,106,134,164): o+=P(f'M{x-3} {H}C{x-5} 170 {x-2} 140 {x-2} {74 if x in(106,134) else 96}C{x-1} {68 if x in(106,134) else 90} {x+2} {68 if x in(106,134) else 90} {x+3} {74 if x in(106,134) else 96}C{x+3} 140 {x+6} 170 {x+4} {H}','ves')
    for x,y in((92,68),(120,56),(148,70),(120,84),(88,92),(152,94)): o+=C(x,y,5.2,'cell')+C(x+.8,y+.4,2,'pigd')
    r=random.Random(9)
    for i in range(6):
        x=[18,46,196,214,30,206][i]; y=[160,176,158,180,186,150][i]; o+=P(f'M{x} {y}q6 -3 13 0','fleck')
    return o+P(sm(re),'ln2')+P(d,'ln')
def d_hair():
    o=skin(None,seed=8)
    for x,dep,bend,top,cl in((52,174,16,22,'hair'),(100,180,22,6,'hair'),(148,176,20,16,'hair'),(196,146,8,64,'hairt')):
        o+=follicle(x,4.5 if cl=='hair' else 3.5,dep)
        o+=P(f'M{x-6} {dep-3}C{x-6} {dep-11} {x+6} {dep-11} {x+6} {dep-3}C{x+4} {dep+3} {x-4} {dep+3} {x-6} {dep-3}Z','ves2')
        o+=P(f'M{x} {dep-8}C{x-1} {dep-40} {x} {S+20} {x+1} {S-4}C{x+3} {S-36} {x+bend*.5} {top+24} {x+bend} {top}',cl)
        o+=P(f'M{x+5} {S+22}C{x+17} {S+18} {x+20} {S+32} {x+7} {S+38}Z','fat')+P(f'M{x+5} {S+22}C{x+17} {S+18} {x+20} {S+32} {x+7} {S+38}','ln2')
    return o
def d_pigment():
    su=[(0,S),(60,S),(86,S-8),(120,S-15),(154,S-8),(180,S),(240,S)]
    re=rete_pts(amp=8); o=skin(su,re,seed=11)
    clip=sm(su)+cont(sm(re[::-1]))+'Z'
    band=[(64,E+6),(84,E-9),(120,E-17),(156,E-9),(176,E+6),(160,E+9),(140,E+3),(120,E+9),(100,E+3),(80,E+9)]
    o+=P(sm(band,True),'pigt')
    for x,y,r in((92,116,5),(106,108,5.4),(120,113,5.6),(134,107,5.2),(148,116,5),(113,124,5),(128,125,5)): o+=C(x,y,r,'pigd')
    for x in(24,212):   # melanocytes with their fine arms
        y=E+1; o+=P(f'M{x} {y}C{x-4} {y-9} {x-13} {y-10} {x-16} {y-17}M{x} {y}C{x-1} {y-11} {x+1} {y-15} {x} {y-22}M{x} {y}C{x+4} {y-9} {x+12} {y-9} {x+16} {y-17}','hairt')+El(x,y,6.5,5,'pigd')
        for a,b in((-15,-24),(1,-29),(15,-24),(-7,-19),(8,-20)): o+=C(x+a,y+b,1.5,'pigd')
    for x,y in((66,104),(76,98),(168,99),(178,105),(100,94),(140,93),(120,90)): o+=C(x,y,1.6,'pigd')
    return o+P(sm(su),'ln')
def d_cream():
    o=skin(None,seed=13)
    d='M66 91C66 80 82 79 92 80C88 70 100 64 110 67C108 56 122 47 131 41C130 51 139 53 141 62C151 61 158 70 153 79C166 78 178 82 178 91C150 95 96 95 66 91Z'
    o+=P(d,'cream')+P(d,'ln')+P('M92 80C104 86 132 86 153 79','ln2')+P('M110 67C118 72 132 70 141 62','ln2')
    for x in(88,120,152): o+=P(f'M{x} 101v15','med')+P(f'M{x-3.5} 113l3.5 4 3.5 -4','med')
    o+='<g transform="translate(150 34) rotate(-28)">'+P('M0 -7L14 -15L66 -17L66 17L14 15L0 7Z','tube')+P('M16 -15C20 -5 20 5 16 15L30 15.6C34 5 34 -5 30 -15.7Z','tubeb')+P('M0 -7L14 -15L66 -17L66 17L14 15L0 7Z','ln')+P('M61 -17V17','ln2')+P('M0 -5L-8 -5L-8 5L0 5','ln')+'</g>'
    return o
def flake(a,b,y,h,tl=0,lift=0):
    """One silvery scale: a thin blade with tapered, slightly lifted ends."""
    m=(a+b)/2; d=f'M{a:.1f} {y+tl-lift:.1f}C{a+(b-a)*.22:.1f} {y-h*.55:.1f} {a+(b-a)*.75:.1f} {y-h*.6:.1f} {b:.1f} {y-tl-lift:.1f}C{b-(b-a)*.16:.1f} {y+h*.75:.1f} {a+(b-a)*.2:.1f} {y+h*.8:.1f} {a:.1f} {y+tl-lift:.1f}Z'
    return P(d,'horn')+P(d,'ln')
def scales(x):
    """Heaped scale of a plaque: one ragged, layered crust, 130 wide, centred on x+120, sitting on y=76"""
    g=lambda d:re.sub(r'(-?\d+(?:\.\d+)?) (-?\d+(?:\.\d+)?)',lambda m:f'{float(m[1])+x:g} {m[2]}',d)
    heap=g('M50 83L43 78Q55 77 63 73L58 69Q69 68 76 63Q82 58 92 58L88 53Q99 47 113 49L118 45Q134 43 146 49L143 53Q155 53 166 58L159 62Q172 63 181 68L176 71Q187 74 197 79L190 83Q160 74 120 74Q80 74 50 83Z')
    lam=g('M63 73Q88 65 118 68M176 71Q156 66 134 69M76 63Q98 58 124 61M159 62Q147 58 134 60M92 58Q104 54 118 55M143 53Q134 51 126 52M100 71Q120 67 138 71')
    chip=g('M190 55Q198 50 206 56Q203 62 197 60Q193 59 190 55Z')
    return P(heap,'horn')+P(lam,'ln2')+P(heap,'ln')+P(chip,'horn')+P(chip,'ln')
def d_lab():
    o=skin(None,seed=71)
    for x,l in((92,38),(120,52),(148,30)):
        o+=P(f'M{x-9} 14V70C{x-9} 82 {x+9} 82 {x+9} 70V14Z','cream')+P(f'M{x-9} {78-l}V70C{x-9} 82 {x+9} 82 {x+9} 70V{78-l}Z','blood')+P(f'M{x-9} 14V70C{x-9} 82 {x+9} 82 {x+9} 70V14','ln')+P(f'M{x-11.5} 6H{x+11.5}V16H{x-11.5}Z','capf')+P(f'M{x-11.5} 6H{x+11.5}V16H{x-11.5}Z','ln')
    o+=P(f'M120 {S+2}C118 112 122 124 119 140','ves')+vessel(120,140,w=9)+vessel(56,152)+vessel(184,152)
    return o
def d_psoriasis(w=W,k=None):
    k=(w-240)/2 if k is None else k; q0=w-240-k; X=lambda x:x+k
    su=[(0,S)]+([(k*.5,S-2)] if k else [])+[(X(34),S),(X(52),S-6),(X(66),S-16),(X(120),S-19),(X(174),S-16),(X(188),S-6),(X(206),S)]+([(w-q0*.5,S-2)] if q0 else [])+[(w,S)]
    re=([p for p in rete_pts(0,k,n=max(1,round(k/40)))][:-1] if k else [])+[(X(0),E),(X(20),E+6),(X(38),E),(X(56),E+38),(X(72),E-14),(X(88),E+46),(X(104),E-18),(X(120),E+48),(X(136),E-18),(X(152),E+46),(X(168),E-14),(X(184),E+38),(X(202),E),(X(220),E+6),(X(240),E)]+([p for p in rete_pts(w-q0,w,n=max(1,round(q0/40)))][1:] if q0 else [])
    o=skin(su,re,w=w,blush=[(X(120),150,96,48)],seed=17)
    for x in(72,104,136,168):
        x=X(x); o+=P(sm([(x-3,H),(x-6,184),(x-1,168),(x-6,152),(x-3,136),(x-3,122),(x,116),(x+3,122),(x+4,136),(x+2,152),(x+7,168),(x+2,184),(x+5,H)]),'ves')
    for x,y in((40,166),(60,182),(200,164),(188,182),(214,176),(24,178)): o+=C(X(x),y,4.4,'cell')
    o+=scales(X(0))
    return o
def d_urticaria():
    su=[(0,S),(30,S-1),(54,S-14),(82,S-28),(120,S-32),(158,S-28),(186,S-14),(210,S-1),(240,S)]
    re=[(0,E),(20,E+6),(40,E),(62,E-8),(86,E-14),(120,E-18),(154,E-14),(178,E-8),(200,E),(220,E+6),(240,E)]
    o=skin(su,re,blush=[(120,150,92,40)],seed=19,flecks=False)
    for x,y in((66,128),(92,118),(120,114),(148,118),(174,128),(80,142),(106,134),(134,134),(160,142),(94,156),(146,156),(120,150)):
        o+=P(f'M{x} {y-6}C{x+5} {y} {x+4} {y+5} {x} {y+5}C{x-4} {y+5} {x-5} {y} {x} {y-6}Z','fluid')
    for x in(48,120,192): o+=vessel(x,168,w=7)
    return o
def d_zoster():
    d=f'M0 {S}C16 {S-1} 28 {S} 38 {S-2}C40 60 74 58 78 {S-8}C80 46 124 42 128 {S-12}C132 54 168 54 170 {S-6}C174 66 202 66 206 {S-1}C218 {S+1} 230 {S} 240 {S}'
    re=rete_pts(amp=5)
    o=f'<rect class="air" width="{W}" height="{H}"/>'+P(d+f'L{W} {H}L0 {H}Z','derm')+El(120,132,100,30,'blush')+P(d+cont(sm(re[::-1]))+'Z','epi')
    for x0,x1,t in((42,74,67),(82,124,55),(132,166,62),(174,202,73)):
        m=(x0+x1)/2; o+=P(f'M{x0} {S+9}C{x0-1} {t+4} {x0+7} {t} {m} {t}C{x1-7} {t} {x1+1} {t+4} {x1} {S+9}C{x1-8} {S+15} {x0+8} {S+15} {x0} {S+9}Z','fluid')+P(f'M{x0} {S+9}C{x0+8} {S+15} {x1-8} {S+15} {x1} {S+9}','ln2')
    o+=P('M-4 186C40 178 70 184 104 176C140 168 190 180 244 170','nerve')
    for a,b in((58,108),(103,110),(149,108),(188,106)):
        o+=P(f'M{a+(a-120)*-.12:.0f} 177C{a} 160 {a+5} 140 {a} {b+16}M{a+1} 142C{a+8} 134 {a+11} 130 {a+12} 124','nervet')
    return o+P(sm(re),'ln2')+P(d,'ln')
def d_blister():
    d=f'M0 {S}C22 {S-1} 38 {S} 50 {S-4}C58 20 182 20 190 {S-4}C202 {S} 220 {S+1} 240 {S}'
    o=f'<rect class="air" width="{W}" height="{H}"/>'+P(d+f'L{W} {H}L0 {H}Z','epi')
    base=[(0,E),(20,E+6),(40,E),(62,E+3),(86,E+1),(120,E+4),(154,E+1),(178,E+3),(200,E),(220,E+6),(240,E)]
    o+=P(sm(base)+f'L{W} {H}L0 {H}Z','derm')+El(120,146,84,22,'blush')
    fl=f'M58 {E+2}C54 {E-20} 60 {S-8} 70 70C84 36 156 36 170 70C180 {S-8} 186 {E-20} 182 {E+2}C160 {E+1} 80 {E+5} 58 {E+2}Z'
    o+=P(fl,'fluid')+P(fl,'ln2')
    for x,y in((88,104),(108,112),(132,108),(152,100),(120,96)): o+=C(x,y,4.4,'cell')
    for x in(44,196): o+=vessel(x,146)
    r=random.Random(4)
    for x,y in((70,168),(110,180),(150,166),(90,188),(168,186)): o+=P(f'M{x} {y}q6 -3 13 0','fleck')
    return o+P(sm(base),'ln2')+P(d,'ln')
def d_biologics():
    o=skin(None,seed=23,blush=[(120,160,90,30)])
    def Y(x,y,s,a):
        return f'<g transform="translate({x} {y}) rotate({a}) scale({s})">'+P('M-2.5 24V2L-15 -14M2.5 24V2L15 -14','ab')+P('M-20 -10L-8.5 5M20 -10L8.5 5','ab2')+'</g>'
    o+=Y(56,42,1.05,-14)+Y(124,32,1.2,8)+Y(190,46,1,20)
    for x,y in((36,16),(76,14),(103,9),(150,8),(180,20),(214,28)): o+=C(x,y,4.4,'sig')
    for x,y in((60,152),(96,168),(136,150),(176,166),(118,186),(206,150),(30,172)): o+=C(x,y,4.4,'cell')
    return o
def d_tinea():
    su=[(0,S),(30,S-3),(60,S-2),(120,S-5),(180,S-2),(210,S-3),(240,S)]
    re=rete_pts(amp=8,y=E+8); re[0]=(0,E); re[-1]=(240,E)
    o=skin(su,re,blush=[(120,160,90,28)],seed=29)
    for a,b,y,tl in((24,90,84,2),(96,160,80,-1),(166,220,84,-3),(52,120,74,1),(130,196,73,-2),(84,146,65,-4)):
        d=f'M{a} {y+tl}Q{(a+b)/2} {y-6} {b} {y-tl}L{b-4} {y+8-tl}Q{(a+b)/2} {y+3} {a+4} {y+8+tl}Z'; o+=P(d,'horn')+P(d,'ln2')
    o+=P('M14 104C40 96 58 108 84 98C108 88 128 104 154 95C182 86 204 102 228 97M58 103C66 92 74 86 80 76M108 93C116 84 128 80 136 70M154 95C162 104 172 110 186 111M84 98C92 106 100 112 112 113M190 92C196 84 202 80 210 77','hy')
    for x,y in((40,100),(70,103),(96,94),(140,99),(172,91),(212,98)): o+=P(f'M{x-1.5} {y-4}L{x+1.5} {y+4}','hyc')
    return o
def d_mouth():
    o='<rect class="face" width="240" height="200"/>'
    o+=El(120,122,66,46,'blush')+El(120,116,45,25,'face')
    lip='M78 114C90 106 104 100 112 100C116 100 118 103 120 103C122 103 124 100 128 100C136 100 150 106 162 114C150 129 136 136 120 136C104 136 90 129 78 114Z'
    o+=P(lip,'lip')+P(lip,'ln')+P('M80 114C98 117 108 113 120 115C132 113 142 117 160 114','ln')
    o+=P('M98 58C90 60 90 72 100 73C107 73 110 78 120 78C130 78 133 73 140 73C150 72 150 60 142 58','ln')+P('M112 86L113 93M128 86L127 93','ln2')+P('M104 150C112 155 128 155 136 150','ln2')
    r=random.Random(12)
    for i in range(34):
        a=i/34*2*math.pi+r.uniform(-.06,.06); k=r.uniform(.86,1.12); x=120+58*k*math.cos(a); y=119+38*k*math.sin(a)
        if y<84 and 96<x<144: continue
        o+=C(x,y,r.choice([1.8,2.3,2.8]),'papule')
    o+=P('M20 34C22 96 44 168 98 190C112 195 128 195 142 190C196 168 218 96 220 34','ln')
    return o
HAND='M84 200C82 178 74 160 66 142C58 126 46 112 38 98C33 88 44 80 52 88C62 98 70 110 80 118C78 96 72 66 70 42C69 30 84 28 87 40C91 60 95 80 99 98C99 74 98 44 100 22C101 10 116 10 117 22C118 46 118 74 119 98C123 78 128 52 134 32C138 21 152 25 150 37C146 60 142 84 139 104C144 92 152 76 160 62C166 53 178 60 174 71C166 92 158 116 154 134C150 154 150 178 152 200Z'
def d_hand():
    o='<rect class="air" width="240" height="200"/>'
    o+=f'<g transform="translate(6 2)">'+P(HAND,'epi',' transform="translate(4 3)"')
    o+=El(112,142,34,26,'blush')+El(110,62,6,26,'blush')
    o+=P(HAND.replace('Z',''),'ln')
    for d in('M74 52q6 -3 12 -1M77 66q6 -3 12 -1','M102 46q7 -2 14 0M102 62q7 -2 14 0','M134 54q7 0 12 3M131 68q7 0 12 3','M160 82q6 1 10 5','M52 104q5 -4 9 -4'): o+=P(d,'ln2')
    o+=P('M74 32q5 -4 10 0q1 6 -1 9q-4 2 -7 0q-2 -4 -2 -9ZM103 16q5 -4 11 0q1 6 -1 10q-4 2 -8 0q-2 -5 -2 -10ZM138 30q6 -2 10 3q0 6 -3 8q-5 1 -8 -2q-1 -5 1 -9ZM164 61q6 0 8 5q-1 5 -4 7q-5 -1 -6 -4q0 -5 2 -8Z','nail')
    for x,y,a in((96,136,10),(118,128,-12),(128,148,20),(104,156,-6),(88,120,30)): o+=f'<g transform="translate({x} {y}) rotate({a})">'+P('M-7 0L-2 -2L1 2L7 0M1 2L0 7','crack')+'</g>'
    return o+'</g>'
def d_nail():
    o='<rect class="air" width="240" height="200"/>'
    f='M0 74C40 72 74 70 104 72C140 72 186 76 208 92C226 106 224 134 200 146C166 160 96 158 0 156Z'
    o+=P(f,'derm')+P('M96 72C130 72 184 78 204 94C222 108 220 132 198 144C214 128 208 110 190 102C164 92 128 90 100 90Z','epi')
    o+=P('M0 112C40 108 92 106 124 112C140 116 156 118 162 122C156 130 140 132 122 132C88 134 40 132 0 134Z','bone')+P('M0 112C40 108 92 106 124 112C140 116 156 118 162 122C156 130 140 132 122 132C88 134 40 132 0 134','ln2')
    n='M88 84C120 74 176 76 216 98C218 103 214 106 209 105C174 90 126 88 94 94C86 94 82 88 88 84Z'
    o+=P(f.replace('L','L').replace('Z',''),'ln')+P(n,'nail')+P('M66 72C78 70 92 74 100 82C90 82 76 80 66 78','epi')+P('M60 71C80 69 94 74 102 82','ln')
    return o
def bodymap(h=308):
    """Standing figure, drawn as one half and mirrored. box 150 x 308"""
    half='M75 52C75 52 82 52 85 49L86 58C90 64 102 66 109 70C117 75 119 86 121 100C124 118 127 132 130 146C131 154 134 160 133 167C132 173 127 174 124 169C121 163 121 157 119 150C113 134 108 118 105 102C104 118 103 128 104 140C107 158 106 178 103 200C102 214 103 228 100 246C98 260 97 270 98 278C102 284 108 288 107 292C100 295 90 294 86 291C85 280 86 268 86 256C86 236 84 222 82 206C80 190 78 178 75 166'
    head='M75 8C62 8 56 18 57 30C58 44 66 54 75 54C84 54 92 44 93 30C94 18 88 8 75 8Z'
    hair='M56 32C52 14 62 3 76 3C90 3 98 14 94 32C92 24 88 19 82 17C74 21 62 22 56 32Z'
    sh='M103 124C94 128 84 129 75 129L75 166C78 172 79 180 80 188C88 190 97 189 104 186C107 166 106 146 103 124Z'
    top='M88 61C84 70 79 73 75 73L75 118C85 118 96 117 104 113L105 100C103 94 101 86 104 69C98 66 92 64 88 61Z'
    m=' transform="translate(150 0) scale(-1 1)"'
    o=''
    for t in('',m): o+=f'<g{t}>'+P(half+'Z','face')+P(top,'cloth')+P(sh,'cloth')+'</g>'
    o+=P(head,'face')
    for t in('',m): o+=f'<g{t}>'+P(half,'ln')+P('M88 60C84 70 79 73 75 73M75 118C85 118 96 117 104 113M75 129C84 129 94 128 103 124M80 188C88 190 97 189 104 186','ln')+'</g>'
    o+=P(hair,'hairf')+P(head,'ln')+P(hair,'ln')+P('M66 32q3 2 6 0M79 32q3 2 6 0M71 45q4 3 8 0M75 33l-1 6l2 0','ln2')
    return o

def d_plantar():
    su=[(0,S),(40,S),(62,S-6),(90,S-9),(120,S-5),(150,S-9),(178,S-6),(200,S),(240,S)]
    re=[(0,E),(20,E+6),(40,E+2),(60,E+10),(76,E+30),(92,E+22),(106,E+50),(120,E+34),(134,E+50),(148,E+22),(164,E+30),(180,E+10),(200,E+2),(220,E+6),(240,E)]
    o=skin(su,re,blush=[(120,164,72,24)],seed=31)
    h='M62 87C76 82 84 82 92 83C104 84 112 88 120 87C128 88 136 84 148 83C156 82 166 82 178 87C174 100 160 112 144 118C132 123 108 123 96 118C80 112 66 100 62 87Z'
    o+=P(h,'horn')+P(h,'ln2')
    for y,a,b in((97,76,164),(106,88,152)): o+=P(f'M{a} {y}Q120 {y+7} {b} {y}','ln2')
    for x in(92,111,130,149): o+=P(f'M{x-2} {H}C{x-7} 176 {x+3} 156 {x-2} 104M{x+3} {H}C{x-2} 176 {x+8} 156 {x+2} 104','ves')+C(x,100,3.4,'pigd')
    return o
TILES={'lab':d_lab,'plantar':d_plantar,'dermatitis':d_dermatitis,'acne':d_acne,'wart':d_wart,'hair':d_hair,'pigment':d_pigment,'cream':d_cream,'psoriasis':d_psoriasis,'urticaria':d_urticaria,'zoster':d_zoster,'blister':d_blister,'biologics':d_biologics,'tinea':d_tinea,'mouth':d_mouth,'hand':d_hand,'nail':d_nail}


def sprite() -> str:
    table = styles()
    symbols = [(name, "0 0 240 200", draw()) for name, draw in TILES.items()]
    symbols += [("plain", "0 0 240 200", skin(None, seed=81)), ("body", "0 0 150 308", bodymap())]
    out = "".join(f'<symbol id="{name}" viewBox="{box}">{shapes}</symbol>' for name, box, shapes in symbols)
    out = re.sub(r'class="([\w-]+)"', lambda m: f'style="{table[m[1]]}"', out)
    return f'<svg xmlns="http://www.w3.org/2000/svg">{out}</svg>\n'


def main() -> int:
    css = CSS.read_text(encoding="utf-8")
    marked = re.compile(r"/\* tiles:start.*?tiles:end \*/", re.S)
    if len(marked.findall(css)) != 1:
        raise SystemExit("[FAIL] assets/dn-below-fold.css needs exactly one tiles:start … tiles:end block")
    wanted = {OUT: sprite(), CSS: marked.sub(lambda _: palette(), css)}
    if "--check" in sys.argv:
        stale = [path.name for path, text in wanted.items()
                 if not path.is_file() or path.read_text(encoding="utf-8") != text]
        print(f"[FAIL] out of date: {', '.join(stale)} (run python _gen_tiles.py)" if stale
              else f"[OK] {len(TILES) + 2} pictures are current")
        return bool(stale)
    for path, text in wanted.items():
        path.write_text(text, encoding="utf-8", newline="\n")
    print(f"[OK] wrote {len(TILES) + 2} pictures, {OUT.stat().st_size} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
