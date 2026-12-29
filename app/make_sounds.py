"""Makes Tape Station's 8-bit songs and sound effects from scratch (original tunes, no samples)."""
import subprocess, sys, numpy as np
from pathlib import Path
SR=32000; OUT=Path(__file__).parent/'station_web'
N={'C':0,'C#':1,'D':2,'D#':3,'E':4,'F':5,'F#':6,'G':7,'G#':8,'A':9,'A#':10,'B':11}
hz=lambda m:440*2**((m-69)/12)
def note(s): return 12*(int(s[-1])+1)+N[s[:-1]]
rng=np.random.default_rng(7)
def pulse(f,n,duty=.25,vib=0,slide=0):
    t=np.arange(n)/SR; fr=f*(1+vib*np.sin(2*np.pi*5.5*t)*np.clip(t*5,0,1))*2**(slide*t)
    ph=np.cumsum(fr/SR)%1
    # band-limit by oversampling the edge a little
    return np.where(ph<duty,1.,-1.)-(2*duty-1)
def tri(f,n,slide=0):
    ph=np.cumsum(f*2**(slide*np.arange(n)/SR)/SR)%1
    return np.round((4*np.abs(ph-.5)-1)*7.5)/7.5
def noise(n,hold): return np.repeat(rng.choice([-1.,1.],n//hold+1),hold)[:n]
def env(n,a=.003,d=.12,s=.45,r=.02):
    t=np.arange(n)/SR; e=np.where(t<a,t/a,s+(1-s)*np.exp(-(t-a)/d)); k=int(r*SR); k=min(k,n)
    e[-k:]*=np.linspace(1,0,k); return e
def add(b,at,x):
    i=int(at*SR); e=min(len(b),i+len(x))
    if e>i: b[i:e]+=x[:e-i]
def kick(): n=int(.13*SR); return tri(150,n,slide=-22)*np.linspace(1,0,n)*.95
def snare(): n=int(.13*SR); return noise(n,3)*np.exp(-np.arange(n)/SR/.045)*.42
def hat(o=False): n=int((.09 if o else .03)*SR); return noise(n,1)*np.exp(-np.arange(n)/SR/(.04 if o else .012))*.16
Q={'':(0,4,7),'m':(0,3,7),'7':(0,4,10),'m7':(0,3,10),'M7':(0,4,11),'s':(0,5,7)}
def song(bpm,chords,lead,arp,bass,drums,duty=.25,swing=0,lead2=None):
    """chords: one per bar (root,quality). lead: per bar, 'note:len' in 16ths, '-' rests."""
    st=60/bpm/4; bars=len(chords); T=bars*16*st; b=np.zeros(int(T*SR)); echo=np.zeros_like(b)
    at=lambda bar,k: (bar*16+k+(swing if k%2 else 0))*st
    for i,(root,q) in enumerate(chords):
        r=note(root); tones=[r+x for x in Q[q]]
        for k,x in enumerate(bass):
            if x!='.':
                iv={'1':0,'5':7,'8':12,'3':Q[q][1],'7':10}[x]; L=1
                while k+L<16 and bass[k+L]=='.' and L<3: L+=1
                n=int(L*st*SR*.92); add(b,at(i,k),tri(hz(r-12+iv if r-12+iv>=33 else r+iv),n)*env(n,s=.85)*.42)
        for k in range(16):
            x=arp[k%len(arp)]
            if x!='.':
                m=tones[int(x)%3]+12*(int(x)//3)+12; n=int(st*SR*.8); add(b,at(i,k),pulse(hz(m),n,.125)*env(n,d=.05,s=.12)*.13)
        for seq,dt,vol,oc in ((lead,duty,.24,0),(lead2,.5,.10,0)):
            if not seq or not seq[i%len(seq)]: continue
            k=0
            for tok in seq[i%len(seq)].split():
                nm,L=tok.split(':'); L=float(L)
                if nm!='-':
                    n=int(L*st*SR*.94); x=pulse(hz(note(nm)+oc),n,dt,vib=.006 if L>=4 else 0)*env(n,d=.18,s=.5)*vol
                    add(b,at(i,int(k)),x); add(echo,at(i,int(k))+st*3,x*.28)
                k+=L
        for k,x in enumerate(drums[i%len(drums)]):
            if x in 'kK': add(b,at(i,k),kick()*.8)
            if x in 'sS': add(b,at(i,k),snare())
            if x in 'hKS': add(b,at(i,k),hat())
            if x=='o': add(b,at(i,k),hat(True))
    b+=echo; b=np.convolve(b,[.25,.5,.25],'same'); return b/np.abs(b).max()*.72
c=lambda s:[((x[:2],x[2:]) if x[1].isdigit() else (x[:3],x[3:])) for x in s.split()]
S={}
S['be-kind-rewind']=song(132,c('C3 G3 A3m F3 C3 G3 F3 G3s C3 G3 A3m F3 D3m G3 C3 G37'),
 ['E5:3 G5:3 C6:2 B5:2 G5:2 E5:4','D5:3 G5:3 B5:2 A5:2 G5:2 D5:4','C5:3 E5:3 A5:2 G5:2 E5:2 C5:4','F5:2 A5:2 C6:4 A5:2 G5:2 F5:2 D5:2',
  'E5:3 G5:3 C6:2 D6:2 E6:6','D6:3 B5:3 G5:2 A5:2 B5:6','C6:2 A5:2 F5:2 A5:2 C6:2 D6:2 C6:2 A5:2','G5:4 C6:4 B5:2 A5:2 G5:4',
  'E6:2 -:1 E6:1 D6:2 C6:2 G5:4 C6:4','D6:2 -:1 D6:1 B5:2 G5:2 D5:4 G5:4','C6:2 -:1 C6:1 B5:2 A5:2 E5:4 A5:4','A5:2 C6:2 F6:4 E6:2 D6:2 C6:4',
  'F5:2 A5:2 D6:2 F6:2 E6:2 D6:2 A5:4','G5:2 B5:2 D6:2 G6:2 F6:2 D6:2 B5:4','C6:3 E6:3 G6:2 E6:4 C6:4','B5:2 A5:2 G5:2 F5:2 D5:4 -:4'],
 '0123','1.1.5.1.1.8.5.1.',['K.h.S.h.k.K.S.ho','K.h.S.h.k.K.S.hS'],.25)
S['midnight-rental']=song(100,c('A3m7 F3M7 D3m7 E37 A3m7 F3M7 G3 E37 F3M7 G3 E3m7 A3m7 F3M7 G3 A3m7 A3m7'),
 ['A5:6 G5:2 E5:4 -:4','C6:6 A5:2 E5:4 C5:4','D5:2 F5:2 A5:4 C6:2 A5:2 F5:4','E5:4 G#5:4 B5:4 D6:4',
  'C6:6 B5:2 A5:4 E5:4','A5:2 G5:2 E5:4 C5:4 -:4','B4:2 D5:2 G5:4 A5:2 B5:2 G5:4','G#5:6 E5:2 B4:4 -:4',
  'A5:3 C6:3 E6:6 C6:4','D6:3 B5:3 G5:6 B5:4','G5:3 B5:3 E6:6 D6:4','C6:3 B5:3 A5:6 -:4',
  'F5:2 A5:2 C6:2 E6:2 D6:4 C6:4','B5:2 D6:2 G6:4 F6:2 D6:2 B5:4','A5:8 E5:4 C5:4','A5:4 -:12'],
 '0.21.02.1.30.21.','1..1..8.1..5..7.',['K...S..hk.k.S..h','K..hS...k.K.S.oh'],.5)
S['saturday-static']=song(152,c('G3 C3 G3 D3 E3m C3 D3 D3 G3 C3 G3 D3 E3m C3 D3 G3'),
 ['G5:2 B5:2 D6:2 B5:2 G6:4 D6:4','E6:2 D6:2 C6:2 E5:2 G5:4 C6:4','B5:2 D6:2 G5:2 B5:2 D5:4 G5:4','A5:2 F#5:2 D5:2 F#5:2 A5:4 D6:4',
  'B5:2 G5:2 E5:2 G5:2 B5:4 E6:4','C6:2 E6:2 G6:2 E6:2 C6:4 G5:4','A5:1 B5:1 C6:1 D6:1 F#5:4 A5:4 D6:4','D6:2 C6:2 B5:2 A5:2 F#5:4 -:4'],
 '0213','1.8.1.8.5.8.1.8.',['K.S.k.S.K.S.kKS.','K.S.k.S.K.SSk.So'],.125)
S['slow-tracking']=song(82,c('D3M7 B3m7 G3M7 A3s D3M7 B3m7 E3m7 A37 G3M7 A3 F#3m7 B3m7 E3m7 A3s D3M7 D3M7'),
 ['F#5:8 A5:4 C#6:4','D6:6 C#6:2 B5:8','B5:4 A5:4 F#5:4 D5:4','E5:10 -:6','A5:6 F#5:2 D5:8','D5:4 F#5:4 B5:8','G5:4 B5:4 E6:6 D6:2','C#6:8 A5:8',
  'D6:6 B5:2 G5:8','E6:6 C#6:2 A5:8','C#6:4 A5:4 F#5:8','F#5:4 B5:4 D6:8','E6:4 D6:4 B5:4 G5:4','A5:8 D6:4 E6:4','F#6:6 D6:2 A5:8','D6:8 -:8'],
 '0.1.2.3.4.3.2.1.','1.......5...8...',['k.......s.....h.','k.....k.s...h...'],.5,lead2=None)
def save(x,p,br='64k'):
    p.parent.mkdir(parents=True,exist_ok=True)
    subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-y','-f','f32le','-ar',str(SR),'-ac','1','-i','-','-c:a','libmp3lame','-b:a',br,str(p)],input=x.astype('<f4').tobytes(),check=True)
for k,x in S.items(): save(x,OUT/'music'/f'{k}.mp3','80k'); print(k,round(len(x)/SR,1),'s')
def seq(notes,duty=.25,vol=.3,gap=1):
    T=sum(L for _,L in notes)+.25; b=np.zeros(int(T*SR)); t=0
    for nm,L in notes:
        if nm: n=int(L*SR*gap); add(b,t,pulse(hz(note(nm)),n,duty)*env(n,d=.1,s=.4)*vol); add(b,t+.09,pulse(hz(note(nm)),n,duty)*env(n,d=.1,s=.3)*vol*.25)
        t+=L
    return b
def clunk(low=1.):
    b=np.zeros(int(.75*SR)); n=int(.05*SR); add(b,0,noise(n,2)*np.exp(-np.arange(n)/SR/.01)*.5)
    n=int(.34*SR); add(b,.05,noise(n,9)*.05*np.linspace(.4,1,n)+tri(62*low,n,slide=1.2)*.16)     # loading motor
    add(b,.40,kick()*.9); n=int(.06*SR); add(b,.41,noise(n,4)*np.exp(-np.arange(n)/SR/.014)*.55); return b
ins=clunk(); j=seq([('G5',.07),('C6',.07),('E6',.07),('G6',.16)]); x=np.zeros(int(1.4*SR)); add(x,0,ins); add(x,.52,j); 
fx={'insert':x,'eject':np.concatenate([clunk(.8)[::-1][:int(.45*SR)]*.8,seq([('E5',.08),('C5',.14)],vol=.22)]),
 'blip':seq([('A5',.035)],.5,.16)[:int(.12*SR)],'tab':seq([('E5',.04),('B5',.05)],.5,.18)[:int(.2*SR)],
 'plug':seq([('C5',.08),('E5',.08),('G5',.08),('C6',.08),('G5',.08),('C6',.24)]),
 'done':seq([('C6',.09),('C6',.09),('C6',.09),('C6',.2),('G#5',.2),('A#5',.2),('C6',.14),('A#5',.07),('C6',.4)],vol=.28),
 'oops':seq([('E4',.14),('D#4',.14),('D4',.14),('C#4',.4)],.5,.26)}
for k,x in fx.items(): save(np.clip(x,-.95,.95),OUT/'sfx'/f'{k}.mp3','64k')
