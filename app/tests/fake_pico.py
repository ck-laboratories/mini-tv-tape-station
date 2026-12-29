"""Runs the REAL board firmware (the copy the app sends) against a pretend MX25L1606E, over a pretend serial port.
Control: write commands to sim/ctl : 'in FILE' 'out' 'unplug' 'plug' 'quit'. Tape contents are written back to FILE.live"""
import os,pty,sys,time,threading,tty,types,io
D=os.path.dirname(os.path.abspath(__file__)); LINK=sys.argv[1]; CTL=sys.argv[2]
SPEED=float(os.environ.get('SIM_KBPS','2500'))*1024
class Chip:
    def __init__(s): s.mem=None; s.wel=0; s.sr=0x1c; s.busy=0; s.reads=0; s.driven=0
    def xfer(s,tx,n):
        if s.mem is None: return b'\xff'*n
        c=tx[0]; now=time.time()
        if c==0x9f: return b'\xc2\x20\x15'[:n]
        if c==5: return bytes([s.sr|(2 if s.wel else 0)|(1 if now<s.busy else 0)])*n
        if now<s.busy: return b'\xff'*n
        if c==6: s.wel=1; return b''
        a=int.from_bytes(tx[1:4],'big') if len(tx)>=4 else 0
        if c==3: s.reads+=n; return bytes(s.mem[a:a+n])
        if not s.wel: return b'\xff'*n
        s.wel=0
        if c==1: s.sr=tx[1]&0x3c; return b''
        if s.sr&0x3c: return b''                    # write protected
        if c==0x20: a&=~4095; s.mem[a:a+4096]=b'\xff'*4096; s.busy=now+.004
        elif c==0x60: s.mem[:]=b'\xff'*len(s.mem); s.busy=now+1.0
        elif c==2:
            for i,x in enumerate(tx[4:]): p=(a&~255)|((a+i)&255); s.mem[p]&=x
        return b''
chip=Chip(); path=[None]
class Pin:
    OUT=1;IN=0;PULL_UP=1;out=set()
    def __init__(s,n,mode=0,pull=None,value=None):
        s.n=n; (Pin.out.add if mode==1 else Pin.out.discard)(n)
    def init(s,*a): pass
    def value(s,*a): return 1
def fx(cs,clk,d,tx,ntx,rx,nrx,dly):
    assert (cs,clk,d)==(2,4,1) or True
    r=chip.xfer(bytes(tx),nrx) if (cs,clk,d)==(2,4,1) else b'\xff'*nrx
    rx[:nrx]=r+b'\0'*(nrx-len(r))
def session(fd):
    buf=bytearray()
    def rd(n=1):
        while len(buf)<n:
            x=os.read(fd,65536); buf.extend(x)
        r=bytes(buf[:n]); del buf[:n]; return r
    def line():
        r=b''
        while not r.endswith(b'\n'): r+=rd()
        return r
    def wr(b):
        b=bytes(b); i=0
        if len(b)>200: time.sleep(len(b)/SPEED)
        while i<len(b): i+=os.write(fd,b[i:i+4096])
    while True:
        while rd()!=b'\x01': pass
        wr(b'raw REPL; CTRL-B to exit\r\n>')
        code=b''
        while True:
            x=rd()
            if x==b'\x04': break
            code+=x
        wr(b'OK')
        src=code.decode().replace('\nmain()\n','\n_fx=_FAKE\nmain()\n'); assert '_fx=_FAKE' in src
        class O:
            def write(s,b): wr(b)
        class I:
            def readline(s): return line()
            def readinto(s,mv): x=rd(len(mv)); mv[:]=x; return len(x)
        mp=types.ModuleType('micropython'); mp.viper=lambda f:f; mp.kbd_intr=lambda x:None
        mc=types.ModuleType('machine'); mc.Pin=Pin
        import builtins; builtins.ptr8=lambda x:x; builtins.ptr32=lambda x:x
        sy=types.SimpleNamespace(stdout=types.SimpleNamespace(buffer=O()),stdin=types.SimpleNamespace(buffer=I()),implementation=types.SimpleNamespace(_machine='Raspberry Pi Pico 2 W with RP2350'))
        old={k:sys.modules.get(k) for k in('micropython','machine')}
        sys.modules.update(micropython=mp,machine=mc)
        g={'__name__':'fw'}
        exec(compile(src.replace('import sys\n','sys=_SYS\n',1),'fw','exec'),g|{'_SYS':sy,'_FAKE':fx})
def plug():
    m,s=pty.openpty(); tty.setraw(m); tty.setraw(s)
    if os.path.lexists(LINK): os.unlink(LINK)
    os.symlink(os.ttyname(s),LINK)
    def go():
        try: session(m)
        except OSError: pass
        except Exception:
            import traceback; traceback.print_exc()
    threading.Thread(target=go,daemon=True).start(); return m,s
fds=None
def save():
    if chip.mem is not None and path[0]: open(path[0]+'.live','wb').write(chip.mem)
if os.path.exists(CTL): os.unlink(CTL)
os.mkfifo(CTL)
while True:
    with open(CTL) as f: cmds=f.read().split('\n')
    for c in cmds:
        if c=='plug' and not fds: fds=plug()
        elif c=='unplug' and fds: os.unlink(LINK); [os.close(x) for x in fds]; fds=None
        elif c.startswith('in '): path[0]=c[3:]; open(os.path.join(os.path.dirname(CTL),'now'),'w').write(path[0]); chip.sr=0x1c; chip.mem=bytearray(open(c[3:],'rb').read())
        elif c=='out': save(); chip.mem=None
        elif c=='save': save()
        elif c=='quit': os._exit(0)
        if c: print('sim',c,'pins driven:',sorted(Pin.out),flush=True)
