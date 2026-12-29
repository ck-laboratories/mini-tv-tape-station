"""Makes tapes from real files through the same web calls the page uses. Checks length, sound and picture."""
import os,sys,time,json,urllib.request,subprocess,shutil,io
R=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); H=R+'/sim/home2'; shutil.rmtree(H,ignore_errors=True)
env=dict(os.environ,STATION_IMPORT=R+'/sim/tapes',STATION_FAKE_PORT=R+'/sim/none',STATION_HOME=H,STATION_NO_WINDOW='1',STATION_PORT='8798'); U='http://127.0.0.1:8798'
app=subprocess.Popen([sys.executable,R+'/station.py'],env=env)
def call(p,o=None,data=None):
    r=urllib.request.Request(U+p,data if data is not None else (json.dumps(o).encode() if o is not None else None),{'X-Tape-Station':'1'})
    try: return json.loads(urllib.request.urlopen(r,timeout=120).read())
    except urllib.error.HTTPError as e: return json.loads(e.read())
def up(n): return call('/api/upload?name='+n,data=open(R+'/sim/in/'+n,'rb').read())
def make(name,**k):
    t=time.time(); j=call('/api/make',dict(name=name,**k))['job']
    while True:
        s=call('/api/job/'+j)
        if s['state']!='running': break
        time.sleep(.2)
    if s['error']: return s['error']
    x=s['result']['tape']; i=call(f"/media/{x['id']}/info"); a=urllib.request.urlopen(U+f"/media/{x['id']}/audio").read()
    open(R+f'/sim/{name}.mp3','wb').write(a); open(R+f'/sim/{name}.jpg','wb').write(urllib.request.urlopen(U+f"/media/{x['id']}/thumb").read())
    v=subprocess.run(['ffmpeg','-hide_banner','-i',R+f'/sim/{name}.mp3','-af','volumedetect','-f','null','-'],capture_output=True,text=True).stderr
    mv=float(v.split('mean_volume: ')[1].split(' ')[0]); print(name,i,'q',s['result']['quality'],'fps',s['result']['fps'],'mean dB',mv,'took',round(time.time()-t,1),'s'); return i|dict(db=mv)
def ok(c,m):
    print(('PASS ' if c else 'FAIL ')+m); 
    if not c: raise SystemExit(1)
try:
    for _ in range(100):
        try: call('/api/library'); break
        except OSError: time.sleep(.2)
    v,t,s,p=up('clip.mp4'),up('tune.mp3'),up('silent.mov'),up('tall.jpg'); print(v,t,s,p)
    ok((v['kind'],t['kind'],s['kind'],p['kind'])==('video','audio','video','image'),'file kinds')
    print(up('bad.jpg'),up('note.pdf')); ok('error' in up('bad.jpg'),'bad file refused')
    mix=[dict(kind='title',text='SUMMER 1994',ink='blue',seconds=3),dict(kind='video',file=v['id'],start=2,end=6),dict(kind='image',file=p['id'],seconds=4),dict(kind='video',file=s['id'],start=0,end=3)]
    r=make('mix',clips=mix,music=dict(song='be-kind-rewind',volume=.6),zoom=True,vhs=True); ok(abs(r['seconds']-14)<.3 and r['db']>-30,'mixed tape: 14 s with sound')
    r=make('nosound',clips=[mix[2]]); ok(r['seconds']==4 and r['db']<-60,'picture alone is silent')
    r=make('clipsound',clips=[mix[1]]); ok(r['db']>-30,"video keeps its own sound")
    r=make('muted',clips=[mix[1]|dict(mute=True)]); ok(r['db']<-60,'muted video is silent')
    r=make('songonly',clips=[],music=dict(file=t['id'],start=5),seconds=30); ok(abs(r['seconds']-15)<.3,'music alone stops when the song does')
    r=make('visual',clips=[],music=dict(song='saturday-static'),seconds=35); ok(r['seconds']==35,'built-in song loops to fill')
    r=make('long',clips=[mix[2]|dict(seconds=100)],fit='fit',music=dict(song='slow-tracking')); ok(abs(r['seconds']-100)<.5,'100 s tape')
    r=make('toolong',clips=[mix[2]|dict(seconds=60)]*2); ok('at most' in r,'too long refused: '+str(r))
    ok('first' in make('empty',clips=[]),'empty refused'); print('ALL MAKE TESTS PASSED')
finally: app.kill()
