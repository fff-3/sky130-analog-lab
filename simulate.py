"""Pinned SKY130 circuit experiments. Run in fresh output directories only."""
import argparse, csv, hashlib, math, re, subprocess
from pathlib import Path
from bisect import bisect_left

F0 = 2.4e9
BOLTZ = 1.380649e-23
HERE = Path(__file__).resolve().parent
DB3 = -10*math.log10(2)
LNA = (21.094333, 0.6, 0.789836, 9.281094)
OTA = (30, 5)
def source(path, expected):
    text = path.read_text(encoding='utf-8-sig')
    if hashlib.sha256(text.encode()).hexdigest() != expected:
        raise ValueError('Expected upstream file at pinned revision: '+str(path))
    return text

def read_inputs(base):
    global root, rf, amp
    root = base/'pdk'
    if (base/'lna').is_dir() or (base/'ota').is_dir():
        rf = source(base/'lna/simulations/lna_cascode_finite_q.cir',
            '79284e62ee654cfc37e605db7e5ebecd3fa075a7110b3d7e2262e83dab2cfd39')
        rf = rf[rf.index('.option'):rf.index('.control')]
        amp = source(base/'ota/post_sim/opamp.spice',
            '24cb419c1290327e6c68b3992cca95d4d009966ceb7d746c512bdba924336f5f')
        amp = amp[amp.index('XM1 '):amp.index('**.ends')]
    else:
        rf = (HERE/'lna_core.cir').read_text().split('.option',1)[1]
        rf = '.option'+rf
        amp = (HERE/'ota_core.spice').read_text().split('XM1 ',1)[1]
        amp = 'XM1 '+amp
    assert rf.count('sky130_fd_pr__nfet_01v8') == 240 and amp.count('XM') == 13

def include(path):
    return f'.include "{(root/path).as_posix()}"'

def fet(device,corner):
    return '\n'.join(include(f'cells/{device}/sky130_fd_pr__{device}__{tag}.corner.spice')
                     for tag in ('mismatch',corner))

def passive():
    # Nominal term only: ngspice does not accept the Spectre mismatch suffix.
    cap = (root/'cells/cap_mim_m3/sky130_fd_pr__cap_mim_m3_1.model.spice').read_text()
    cap,n = re.subn(r' dev/gauss=[^\n]+','',cap)
    assert n == 1
    return '\n'.join([include('models/r+c/res_typical__cap_typical.spice'),
        include('models/r+c/res_typical__cap_typical__lin.spice'),
        '.param sky130_fd_pr__res_high_po__slope_spectre=0 sky130_fd_pr__res_high_po__con_slope_spectre=0',
        include('cells/res_xhigh_po/sky130_fd_pr__res_xhigh_po__base.model.spice'),
        include('cells/res_xhigh_po/sky130_fd_pr__res_xhigh_po_0p35.model.spice'),cap])

def rf_body(cfg):
    circuit = rf
    if cfg != LNA:
        lg,ls,cm,lm = cfg
        changes = {'CMATCH':f'{cm}p'}
        for key,nh in [('LG',lg),('LS',ls),('LMATCH',lm)]:
            changes[key] = f'{nh}n'
            changes['RLOSS_'+key] = f'{2*math.pi*F0*nh*1e-9/10:.10f}'
        for key,val in changes.items():
            circuit,n = re.subn(rf'(?m)^({key} \S+ \S+ )\S+$',lambda m:m[1]+val,circuit)
            assert n == 1
    return circuit

def lna_deck(cfg,corner):
    return '* Adapted SKY130 LNA: separate 50 ohm excitations and input noise\n'+fet('nfet_01v8',corner)+'\n'+rf_body(cfg).replace('RL out port2 50','RL out port2 50 noisy=0')+"""
.control
set wr_singlescale
set numdgt=12
op
let pdc_mw=-1800*i(vdd)
print pdc_mw
ac dec 200 100Meg 10Gig
let a=2*v(rf_in)-1
let b=2*v(out)
wrdata f.dat real(a) imag(a) real(b) imag(b)
alter vin acmag=0
alter vport2 acmag=1
ac dec 200 100Meg 10Gig
let c=2*v(rf_in)
let d=2*v(out)-1
wrdata r.dat real(c) imag(c) real(d) imag(d)
alter vin acmag=1
alter vport2 acmag=0
noise v(out) VIN dec 200 100Meg 10Gig
setplot noise2
wrdata n.dat inoise_spectrum
quit
.endc
.end
"""

def ota_deck(cfg,corner):
    side,length=cfg
    net=amp.replace('W=30 L=30 MF=1',f'W={side} L={side} MF=1').replace(
        '0p35 L=5 mult',f'0p35 L={length} mult')
    return f"""* Adapted Tiny Tapeout schematic, unity follower, deterministic MOS corner
{include('models/parameters/invariant.spice')}
{fet('nfet_01v8',corner)}
{fet('pfet_01v8',corner)}
{passive()}
.option scale=1e-6 wnflag=1 reltol=1e-5
.temp 27
VDD VDD 0 1.8
VSS VSS 0 0
VEN EN 0 1.8
Iref 0 Iref 5u
Vin Vp 0 DC 0.9 AC 1 SIN(0.9 0.2 5k)
Vfb Vout Vn 0
CL Vout 0 25p
{net}
.control
set wr_singlescale
set numdgt=12
op
let vq=v(vout)
let ivdd_ua=-1e6*i(vdd)
print vq ivdd_ua
ac dec 100 10 100Meg
wrdata ac.dat db(vout) ph(vout)
tran 100n 600u 0 100n
wrdata tr.dat v(vp) v(vout)
quit
.endc
.end
"""

def ng(exe,path,deck):
    path.mkdir(parents=True,exist_ok=False)
    (path/'test.cir').write_text(deck,encoding='utf-8')
    subprocess.run([exe,'-n','-b','-o','run.log','test.cir'],cwd=path,
                   check=True,stdout=subprocess.DEVNULL)
    log=(path/'run.log').read_text(errors='replace')
    if re.search(r'(?i)\berror\b|aborted|fatal|no such vector',log):
        raise RuntimeError(path/'run.log')
    return lambda key: float(re.search(rf'(?mi)^{key}\s*=\s*(\S+)',log)[1])

def rows(path,name):
    data=[list(map(float,row.split())) for row in (path/name).read_text().splitlines() if row.strip()]
    assert data and all(math.isfinite(x) for row in data for x in row)
    assert all(i[0]<j[0] for i,j in zip(data,data[1:]))
    return data

def at(data,x):
    i=bisect_left(data,x,key=lambda r:r[0])
    if i<len(data) and data[i][0]==x:return data[i][1:]
    assert 0<i<len(data),x
    a,b=data[i-1],data[i]
    return [u+(v-u)*(x-a[0])/(b[0]-a[0]) for u,v in zip(a[1:],b[1:])]

def db(z):return 20*math.log10(abs(z))
def rf_sample(f,r,n):
    a,b,c,d=[complex(*z) for z in (f[:2],f[2:],r[:2],r[2:])]
    det=a*d-b*c
    K=(1-abs(a)**2-abs(d)**2+abs(det)**2)/(2*abs(b*c))
    F=1+(n[0]**2/(4*BOLTZ*50)-303.15)/290
    return [db(b),db(a),db(d),db(c),10*math.log10(F),K,abs(det)]

def eval_rf(exe,path,cfg,corner='tt'):
    read=ng(exe,path,lna_deck(cfg,corner))
    f,r,n=[rows(path,k+'.dat') for k in 'frn']
    assert len(f)==len(r)==len(n)==401
    curve=[]
    for a,b,c in zip(f,r,n):
        assert a[0]==b[0]==c[0]
        curve.append([a[0]]+rf_sample(a[1:],b[1:],c[1:]))
    vals=rf_sample(at(f,F0),at(r,F0),at(n,F0))
    vals[4]=at(curve,F0)[4] # Interpolate NF in dB as in the source sweep.
    good=sum(k>1 and d<1 for *_,k,d in curve)
    return [*vals[:5],read('pdc_mw'),min(z[-2] for z in curve),max(z[-1] for z in curve),good],curve

def eval_ota(exe,path,cfg,corner='tt'):
    read=ng(exe,path,ota_deck(cfg,corner))
    ac=rows(path,'ac.dat')
    tr=rows(path,'tr.dat')
    assert abs(tr[-1][0]-600e-6)<1e-10
    target=ac[0][1]+DB3
    (x,y,_),(u,v,_)=next((a,b) for a,b in zip(ac,ac[1:]) if a[1]>=target>b[1])
    bw=x*(u/x)**((target-y)/(v-y))
    cycle=[[t*1e-7,*at(tr,t*1e-7)] for t in range(4000,6000)]
    out=[z[2] for z in cycle]
    err=math.sqrt(sum((i-o)**2 for t,i,o in cycle)/len(cycle))
    return [read('vq'),read('ivdd_ua'),bw/1e3,max(z[1] for z in ac)-ac[0][1],
            (max(out)-min(out))*1e3,err*1e3],cycle,ac


RF_NEW=(21,0.3,0.79,9.28)
OTA_NEW=(25,6)

def hspice_gain(exe,path,cfg):
    """Cross-check the two TT gain points in HSPICE; never ship a model file."""
    path.mkdir(parents=True,exist_ok=False)
    def model(tag):
        return (root/f'cells/nfet_01v8/sky130_fd_pr__nfet_01v8__{tag}.spice').read_text()
    raw=model('mismatch.corner')+model('tt.corner').split('.include')[0]+model('tt.pm3')
    converted=raw.replace('{',"'").replace('}',"'").replace('.param  l = 1 w',
        '+ l = 1 w').replace('+ \n+ l =','+ l =')
    (path/'models.inc').write_text(converted)
    (path/'rf.sp').write_text("* SKY130 gain check\n.include 'models.inc'\n"+rf_body(cfg)+"""
.option measdgt=8
.op
.ac lin 3 2.399G 2.401G
.measure ac gain find vdb(out) at=2.4G
.print ac vdb(out)
.end
""")
    subprocess.run([exe,'-i','rf.sp','-o','rf'],cwd=path,check=True,stdout=subprocess.DEVNULL)
    if 'job concluded' not in (path/'rf.lis').read_text(errors='replace').lower():
        raise RuntimeError(path/'rf.lis')
    return float((path/'rf.ma0').read_text().splitlines()[-1].split()[0])+db(2)

def save(folder,filename,columns,records):
    with (folder/filename).open('w',encoding='utf-8',newline='') as fh:
        writer=csv.writer(fh,lineterminator='\n')
        writer.writerow(columns.split())
        for row in records:
            writer.writerow([f'{v:.10g}' if isinstance(v,float) else v for v in row])

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('inputs',type=Path,help='Parent of pdk and optional pinned checkouts lna and ota')
    parser.add_argument('output',type=Path,help='New working directory outside of repository')
    parser.add_argument('--ng',default='ngspice')
    parser.add_argument('--hs',help='optional HSPICE executable')
    parser.add_argument('--corners',action='store_true',help='also run SS and FF MOS corners')
    args=parser.parse_args()
    read_inputs(args.inputs.resolve())
    out=args.output.resolve()
    if out==HERE or HERE in out.parents:parser.error('Keep private simulation files outside the repository')
    out.mkdir(parents=True,exist_ok=False)
    lna,ota,ac,rf_table,op_table,hs=[],[],[],[],[],[]
    for corner in (['tt','ss','ff'] if args.corners else ['tt']):
        for case,cfg,cc in [('baseline',LNA,OTA),('modified',RF_NEW,OTA_NEW)]:
            job=out/(corner+'_'+case)
            vals,curve=eval_rf(args.ng,job/'lna',cfg,corner)
            rf_table.append([case,corner,*cfg,*vals])
            metrics,cycle,freq=eval_ota(args.ng,job/'ota',cc,corner)
            op_table.append([case,corner,*cc,*metrics])
            print(rf_table[-1],op_table[-1],flush=True)
            if corner=='tt':
                lna.extend([case,*r] for r in curve)
                ota.extend([case,*r] for r in cycle[::5])
                ac.extend([case,*r] for r in freq)
                if args.hs:
                    check=hspice_gain(args.hs,job/'hs',cfg)
                    hs.append([case,check,vals[0],check-vals[0]])
    save(out,'lna.csv','case freq_hz s21_db s11_db s22_db s12_db nf_db K abs_delta',lna)
    save(out,'ota.csv','case time_s vin_v vout_v',ota)
    save(out,'ac.csv','case freq_hz gain_db phase_rad',ac)
    save(out,'rf_summary.csv','case corner lg_nh ls_nh cm_pf lm_nh s21_db s11_db s22_db s12_db nf_db pdc_mw k_min delta_max stable_points',rf_table)
    save(out,'ota_summary.csv','case corner mim_side_um r_length_um vout_dc_v ivdd_ua bw_khz peak_db pp_mv rms_error_mv',op_table)
    if hs:save(out,'crosscheck.csv','case hspice_db ngspice_db difference_db',hs)

if __name__=='__main__':main()



