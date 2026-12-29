"""Render the TT curves from simulation CSVs, with no third-party dependencies."""
import math,csv,sys
from pathlib import Path
from html import escape
folder = Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parent
def table(name):
    with (folder/(name+'.csv')).open(encoding='utf8') as f:
        return [(r.pop('case'),{k:float(v) for k,v in r.items()}) for r in csv.DictReader(f)]
rf,op,ac=map(table,('lna','ota','ac'))
def line(rows,x,y,case):
    return [(x(r),y(r)) for c,r in rows if c==case]
sky='#175fa1'
teal='#00846c'
ink='#172d40'
g=['<svg xmlns="http://www.w3.org/2000/svg" width="1140" height="1000" viewBox="0 0 1140 1000" font-family="Arial, sans-serif">',
   '<title>SKY130 | LNA matching and closed-loop amplifier compensation at TT</title>',
   '<rect width="1140" height="1000" fill="#f2f6f9"/>']
def label(x,y,s,size=14,color=ink,anchor='start',weight=400):
    g.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" text-anchor="{anchor}" font-weight="{weight}">{escape(str(s))}</text>')
label(32,42,'SKY130    /    Matching and compensation',28,weight=700)
label(33,72,'TT   ·   1.8 V   ·   ngspice 41   /   LNA at 30 °C   ·   Unity follower at 27 °C',16)
palette=[('baseline',sky,'8 4',2.5),('modified',teal,'none',2.6),('input','#c07b1a','2 7',2.2)]
for i,(name,col,dash,w) in enumerate(palette):
    a=720+i*132
    g.append(f'<path d="M{a} 55h34" stroke="{col}" stroke-width="{w}" stroke-dasharray="{dash}"/>')
    label(a+41,60,name,15)
def panel(i,title,xname,xticks,yticks,rows,xf,yf,ref=None):
    x=24+(i%2)*556
    y=100+(i//2)*294
    g.append(f'<rect x="{x}" y="{y}" width="536" height="274" rx="10" fill="white"/>')
    label(x+18,y+29,title,18,weight=700)
    label(x+512,y+29,xname,14,'#42576a','end')
    X=lambda a:x+64+448*(a-xticks[0])/(xticks[-1]-xticks[0])
    Y=lambda b:y+226-174*(b-yticks[0])/(yticks[-1]-yticks[0])
    for a in xticks:
        g.append(f'<path d="M{X(a)} {y+52}v174" stroke="#dce6ed"/>')
        label(X(a),y+249,a,13,anchor='middle')
    for b in yticks:
        g.append(f'<path d="M{x+64} {Y(b)}h448" stroke="#dce6ed"/>')
        label(x+54,Y(b)+4,b,13,anchor='end')
    if ref is not None:
        g.append(f'<path d="M{X(ref)} {y+52}v174" stroke="#8796a1" stroke-dasharray="4 4"/>')
    g.append(f'<clipPath id="p{i}"><rect x="{x+64}" y="{y+51}" width="448" height="176"/></clipPath>')
    for case,col,dash,width in palette:
        if case=='input' and i!=4:continue
        points=line(rows,xf,(lambda r:r['vin_v']) if case=='input' else yf,
                    'baseline' if case=='input' else case)
        assert len(points)>10 and all(math.isfinite(a+b) for a,b in points)
        points=[(a,b) for a,b in points if xticks[0]<=a<=xticks[-1]]
        assert len(points)>10 and all(yticks[0]<=b<=yticks[-1] for _,b in points)
        pts=' '.join(f'{X(a):.2f},{Y(b):.2f}' for a,b in points)
        g.append(f'<polyline clip-path="url(#p{i})" fill="none" stroke="{col}" stroke-width="{width}" stroke-dasharray="{dash}" points="{pts}"/>')
ghz=lambda r:r['freq_hz']/1e9
us=lambda r:r['time_s']*1e6
ticks=[1.8,2.0,2.2,2.4,2.6,2.8,3]
panel(0,'Forward gain   S21 / dB','GHz',ticks,[-12,-6,0,6,12,18],rf,ghz,lambda r:r['s21_db'],2.4)
panel(1,'Input match   S11 / dB','GHz',ticks,[-24,-18,-12,-6,0],rf,ghz,lambda r:r['s11_db'],2.4)
panel(2,'Noise figure / dB','GHz',ticks,[2,3,4,5,6,7,8],rf,ghz,lambda r:r['nf_db'],2.4)
panel(3,'Follower gain / dB','MHz',[0,2,4,6,8,10],[-15,-12,-9,-6,-3,0,3],ac,lambda r:r['freq_hz']/1e6,lambda r:r['gain_db'])
panel(4,'5 kHz follower / V','µs',[400,450,500,550,600],[0.6,0.7,0.8,0.9,1,1.1,1.2],op,us,lambda r:r['vout_v'])
panel(5,'Tracking error   Vin − Vout / mV','µs',[400,450,500,550,600],[-0.4,-0.2,0,0.2,0.4],op,us,lambda r:1000*(r['vin_v']-r['vout_v']))
g.append('</svg>')
(folder/'comparison.svg').write_text('\n'.join(g)+'\n',encoding='utf-8')


