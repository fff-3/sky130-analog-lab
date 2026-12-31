"""Build linked Origin worksheets and plots from the published SKY130 CSVs.

Use Python with originpro on a PC where Origin is installed, or run inside a
fresh Origin project using run -pyf. This creates pages without clearing a
project. Set SKY130_DATA to the folder containing the simulation CSVs.
"""
import csv
import math
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path(os.getenv("SKY130_DATA", HERE)).resolve()
OUT = Path(os.getenv("SKY130_FIGURES", DATA / "OriginFigures")).resolve()

def read(name):
    with (DATA / name).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))

def pair(filename, key, factor):
    raw = read(filename)
    assert {r["case"] for r in raw} == {"baseline", "modified"}
    a,b = [[{k:float(v) for k,v in r.items() if k != "case"}
             for r in raw if r["case"] == name] for name in ("baseline","modified")]
    assert len(a)==len(b) and all(u[key]==v[key] for u,v in zip(a,b))
    x=[v[key]*factor for v in a]
    assert all(p<q for p,q in zip(x,x[1:]))
    return x,a,b

def columns():
    x,a,b=pair("lna.csv","freq_hz",1e-9)
    rf=[("Frequency","GHz",x)]
    for key,title,unit in [("s21_db","S21","dB"),("s11_db","S11","dB"),
                           ("nf_db","NF","dB"),("s22_db","S22","dB"),
                           ("s12_db","S12","dB"),("K","K",""),("abs_delta","AbsDelta","")]:
        for label,src in [("Base",a),("New",b)]:
            rf.append((title+" "+label,unit,[r[key] for r in src]))
    x,a,b=pair("ac.csv","freq_hz",1e-6)
    ac=[("Frequency","MHz",x)]
    for key,title,unit in [("gain_db","Gain","dB"),("phase_rad","Phase","rad")]:
        for label,src in [("Base",a),("New",b)]:
            ac.append((title+" "+label,unit,[r[key] for r in src]))
    x,a,b=pair("ota.csv","time_s",1e6)
    assert all(abs(u["vin_v"]-v["vin_v"])<1e-7 for u,v in zip(a,b))
    tr=[("Time","µs",x),("Input","V",[r["vin_v"] for r in a])]
    for label,src in [("Base",a),("New",b)]:
        tr.append(("Output "+label,"V",[r["vout_v"] for r in src]))
    for label,src in [("Base",a),("New",b)]:
        tr.append(("Error "+label,"mV",[(r["vin_v"]-r["vout_v"])*1000 for r in src]))
    for key,series in [("Radio",rf),("Gain",ac),("Wave",tr)]:
        assert all(len(y)==len(series[0][2]) and all(map(math.isfinite,y)) for _,_,y in series)
        yield key,series

def prepare():
    OUT.mkdir(exist_ok=True,parents=True)
    result=dict(columns())
    for name,series in result.items():
        with (OUT/(name+".csv")).open("w",encoding="utf-8-sig",newline="") as stream:
            w=csv.writer(stream)
            w.writerow([n+(" ("+u+")" if u else "") for n,u,_ in series])
            w.writerows(zip(*(col for _,_,col in series)))
    return result

PANELS=[
 ("LnaGain","Radio",[1,2],"Frequency (GHz)","Forward gain S21 (dB)",(1.8,3.0,0.2),(0,20,4)),
 ("LnaMatch","Radio",[3,4],"Frequency (GHz)","Input reflection S11 (dB)",(1.8,3.0,0.2),(-24,8,4)),
 ("LnaNoise","Radio",[5,6],"Frequency (GHz)","Noise figure (dB)",(1.8,3.0,0.2),(2.5,4.5,0.5)),
 ("OtaGain","Gain",[1,2],"Frequency (MHz)","Closed-loop gain (dB)",(0,10,2),(-15,6,3)),
 ("OtaWave","Wave",[2,3,1],"Time (µs)","Follower voltage (V)",(400,600,40),(0.6,1.4,0.2)),
 ("OtaError","Wave",[4,5],"Time (µs)","Input − output (mV)",(400,600,40),(-0.4,0.6,0.2))
]

def render():
    data=prepare()
    import originpro as op
    def log(s):
        with (OUT/"build.log").open("a",encoding="utf8") as f: print(s,file=f)
    log("Origin "+str(op.lt_float('@V')))
    book=op.new_book('w',lname='SKY130 simulations')
    sheets={}
    for idx,(key,series) in enumerate(data.items()):
        sh=book.add_sheet(key) if idx else book[0]
        sh.name=key
        sh.cols=len(series)
        for j,(name,unit,values) in enumerate(series):
            sh.from_list(j,values,name,unit,axis='Y' if j else 'X')
        sheets[key]=sh
        log(f"{key} {len(series)} columns / {len(series[0][2])} rows")
    graphs=[]
    for name,key,ids,xt,yt,xlim,ylim in PANELS:
        graph=op.new_graph(lname=name,template='line')
        graphs.append(graph)
        gl=graph[0]
        for k,col in enumerate(ids):
            curve=gl.add_plot(sheets[key],col,0,type='l')
            curve.color=['#184D8D','#00937D','#D78927'][k]
            curve.set_cmd('-w 1550',['-d 1','-d 0','-d 2'][k])
        gl.rescale()
        gl.xlim=xlim
        gl.ylim=ylim
        gl.axis('x').title=xt
        gl.axis('y').title=yt
        gl.lt_exec('layer.x.label.font=font(Arial);layer.y.label.font=font(Arial);xb.font=font(Arial);yl.font=font(Arial);layer.x.label.pt=18;layer.y.label.pt=18;xb.fsize=22;yl.fsize=22;legend -r;')
        leg=gl.label('legend')
        leg.text=r'\l(1) Baseline   \l(2) Modified'+(r'   \l(3) Input' if len(ids)==3 else '')
        gl.lt_exec('legend.font=font(Arial);legend.fsize=18;legend.background=0;legend.x=layer.x.from+0.50*(layer.x.to-layer.x.from);legend.y=layer.y.to-0.06*(layer.y.to-layer.y.from);')
        log(f"{name} {graph.name} {gl.xlim} {gl.ylim} {len(gl.plot_list())}")
        log(graph.save_fig(str(OUT/(name+'.png')),width=1800))
    names='+char(10)$+'.join('"'+g.name+'"' for g in graphs)
    op.lt_exec('merge_graph option:=specified graphs:='+names+' row:=3 col:=2 keep:=1 xgap:=4 ygap:=7 topmg:=5 bottommg:=6 leftmg:=5 rightmg:=5 unit:=inch width:=14 height:=16;')
    merged=op.find_graph()
    log("Merged "+merged.name+" layers="+str(len(merged)))
    if len(merged)==6:
        merged.lname="SKY130 - TT comparison"
        log(merged.save_fig(str(OUT/'comparison.png'),width=3000))
        log(merged.save_fig(str(OUT/'comparison.svg'),ratio=100))
        log(merged.save_fig(str(OUT/'comparison.pdf')))
    log("Saved "+str(op.save(str(OUT/'SKY130.opju'))))
    if op.oext:op.exit()

if __name__ == '__main__':
    if '--data-only' in sys.argv:
        print([(name,len(cols),len(cols[0][-1])) for name,cols in prepare().items()])
    else:
        try:
            render()
        except Exception:
            import traceback
            OUT.mkdir(exist_ok=True,parents=True)
            (OUT/'error.txt').write_text(traceback.format_exc(),encoding='utf8')
            raise


