import os,sys,time,json,urllib.request,subprocess,shutil,hashlib
R=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); H=R+'/sim/home'; shutil.rmtree(H,ignore_errors=True); LINK=R+'/sim/tty'; CTL=R+'/sim/ctl'
env=dict(os.environ,STATION_IMPORT=R+'/sim/tapes',STATION_FAKE_PORT=LINK,STATION_HOME=H,STATION_NO_WINDOW='1',STATION_PORT='8799')
sim=subprocess.Popen([sys.executable,R+'/tests/fake_pico.py',LINK,CTL],env=env); time.sleep(.6)
def ctl(c):
    with open(CTL,'w') as f: f.write(c+'\n')
app=subprocess.Popen([sys.executable,R+'/station.py'],env=env); U='http://127.0.0.1:8799'
def get(p,raw=False):
    b=urllib.request.urlopen(U+p,timeout=60).read(); return b if raw else json.loads(b)
def post(p,o=None,data=None):
    r=urllib.request.Request(U+p,data if data is not None else json.dumps(o or {}).encode(),{'X-Tape-Station':'1'})
    try: return json.loads(urllib.request.urlopen(r,timeout=60).read())
    except urllib.error.HTTPError as e: return json.loads(e.read())|{'code':e.code}
seq=0
def wait(kind,t=90):
    global seq; end=time.time()+t
    while time.time()<end:
        s=get(f'/api/state?since={seq}')
        for e in s['events']:
            seq=e['seq']; print('   ',round(time.time()-T,1),e['kind'],{k:v for k,v in e.items() if k in('text','known','blank','early','recording')},(e.get('tape') or {}).get('name'))
            if e['kind']==kind: return e
        time.sleep(.15)
    raise SystemExit(f'timeout waiting for {kind}: {get("/api/state")}')
T=time.time()
ok=lambda c,m: print(('PASS ' if c else 'FAIL ')+m) or (c or (_ for _ in ()).throw(SystemExit(1)))
try:
    for _ in range(200):
        try: get('/api/state'); break
        except OSError: time.sleep(.2)
    lib=get('/api/library'); print('start',round(time.time()-T,1),'s',[(t['name'],t['made'],t['protected'],t['seconds']) for t in lib])
    ctl('plug'); wait('online')
    time.sleep(1); ctl('save')
    # known tape
    ctl(f'in {R}/sim/tapes/road-trip-tape.bin'); e=wait('ready'); ok(e['known'],'known tape recognised')
    ctl('out'); wait('removed')
    # unknown factory tape: remove from library first by making it a different file (flip a free byte area)
    img=bytearray(open(R+'/sim/tapes/backup-old-show.bin','rb').read()); img[600]^=0; img[0x1ff000]^=0x55; img[39]^=0x5a
    open(R+'/sim/strange.bin','wb').write(img)
    ctl(f'in {R}/sim/strange.bin'); wait('playable'); inf=get('/media/now/info'); print(inf); e=wait('backedup')
    t=e['tape']; ok(t['protected'] and not t['made'],'new tape backed up and protected')
    f=[x for x in os.listdir(H) if x.endswith('.bin')]; ok(any(open(H+'/'+x,'rb').read()==bytes(img) for x in f),'backup is byte-for-byte')
    mine=[x for x in get('/api/library') if x['made']][0]
    r=post('/api/record',dict(id=mine['id'],over=t['fp'])); e=wait('trouble'); ok('protected' in e['text'],'protected tape refused')
    post('/api/protect',dict(id=t['id'],on=False))
    post('/api/record',dict(id=mine['id'],over='deadbeef')); e=wait('trouble'); ok('different tape' in e['text'],'wrong tape refused')
    ctl('save'); time.sleep(.5); ok(open(R+'/sim/strange.bin.live','rb').read()==bytes(img),'tape untouched by refusals')
    post('/api/record',dict(id=mine['id'],over=t['fp'])); e=wait('recorded',200); ctl('save'); time.sleep(.5)
    want=open([p for p in [R+'/sim/tapes/road-trip-tape.bin',R+'/sim/tapes/beach-day-tape.bin'] if hashlib.sha256(open(p,'rb').read()).hexdigest()[:20]==mine['id']][0],'rb').read()
    ok(open(R+'/sim/strange.bin.live','rb').read()==want,'recording is byte-for-byte')
    # pull the tape at different points of a recording, put it back, and record again
    other=[x for x in get('/api/library') if x['id']!=mine['id']][0]
    for at in (.30,.38,.55,.79):
        s=get('/api/state')['station']; post('/api/record',dict(id=other['id'],over=s['tape']['fp']))
        while get('/api/state')['station']['progress']<at: time.sleep(.02)
        ctl('out'); e=wait('removed'); ok(e['recording'],f'pulled at {at:.0%} is noticed'); time.sleep(.4)
        shutil.copy(open(R+'/sim/now').read()+'.live',R+f'/sim/half.bin'); ctl(f'in {R}/sim/half.bin'); e=wait('ready')
        ok(e['tape']['unfinished'] and not e.get('known'),'and is never taken for a finished tape')
        n=len(get('/api/library')); post('/api/record',dict(id=mine['id'],over=e['tape']['fp'])); wait('recorded',200); ctl('save'); time.sleep(.5)
        ok(open(R+'/sim/half.bin.live','rb').read()==want and len(get('/api/library'))==n,'and records fine the second time')
    ctl('out'); wait('removed')
    ctl(f'in {R}/sim/blank.bin'); e=wait('ready'); ok(e.get('blank'),'blank tape recognised'); 
    post('/api/record',dict(id=mine['id'],over=e['tape']['fp'])); wait('recorded',200); ctl('save'); time.sleep(.5); ok(open(R+'/sim/blank.bin.live','rb').read()==want,'blank tape recorded')
    ok(post('/api/rename',dict(id=mine['id'],name=' E.T. '))['name']=='E.T.','names keep their last dot')
    ctl('unplug'); wait('unplugged'); ctl('plug'); wait('online'); e=wait('ready'); ok(e['known'],'replug works')
    # two windows open: closing one must not let go of the tape
    get('/api/state?since=0&me=aaa'); n=get('/api/state?since=0&me=bbb')['seq']
    urllib.request.urlopen(urllib.request.Request(U+'/api/bye?me=aaa',b'{}')); time.sleep(1.5)     # bbb is still open, just between two questions
    end=time.time()+4; kinds=[]
    while time.time()<end: kinds+=[e['kind'] for e in get(f'/api/state?since={n}&me=bbb')['events']]; time.sleep(1.2)
    ok('removed' not in kinds,'closing one of two windows keeps the tape')
    for m in ('bbb','','none'): urllib.request.urlopen(urllib.request.Request(U+'/api/bye?me='+m,b'{}'))
    time.sleep(3); r=get('/api/state?since=0&me=ccc'); ok(r['station']['phase']=='starting','closing the last window frees the port')
    # outside website is refused
    r=urllib.request.Request(U+'/api/record',b'{}',{'X-Tape-Station':'1','Origin':'https://evil.example'})
    try: urllib.request.urlopen(r); ok(False,'origin')
    except urllib.error.HTTPError as x: ok(x.code==403,'other websites are refused')
    print('ALL ENGINE TESTS PASSED')
finally:
    app.kill(); sim.kill()
