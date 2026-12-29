"""Drives the page the way a person would, against the pretend station."""
import os,sys,time,subprocess,shutil
from playwright.sync_api import sync_playwright
R=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); H=R+'/sim/home3'; S=R+'/sim/shots'; shutil.rmtree(H,ignore_errors=True); os.makedirs(S,exist_ok=True)
L,C=R+'/sim/tty3',R+'/sim/ctl3'
env=dict(os.environ,STATION_IMPORT=R+'/sim/tapes',STATION_FAKE_PORT=L,STATION_HOME=H,STATION_NO_WINDOW='1',STATION_PORT='8797',SIM_KBPS='700')
sim=subprocess.Popen([sys.executable,R+'/tests/fake_pico.py',L,C],env=env,stdout=subprocess.DEVNULL)
app=subprocess.Popen([sys.executable,R+'/station.py'],env=env,stdout=subprocess.DEVNULL); time.sleep(2)
def ctl(c):
    with open(C,'w') as f: f.write(c+'\n')
def ok(c,m):
    print(('PASS ' if c else 'FAIL ')+m,flush=True)
    if not c: raise SystemExit(1)
try:
  with sync_playwright() as p:
    b=p.chromium.launch(args=['--autoplay-policy=no-user-gesture-required']); pg=b.new_page(viewport=dict(width=1364,height=880)); errs=[]
    pg.on('pageerror',lambda e:errs.append(str(e))); pg.on('console',lambda m:errs.append(m.text) if m.type=='error' else None)
    shot=lambda n: pg.screenshot(path=f'{S}/{n}.png')
    popt=lambda t,ms=60000: pg.wait_for_function('t=>!document.getElementById("pop").hidden&&document.getElementById("popT").textContent.includes(t)',arg=t,timeout=ms)
    osd=lambda t,ms=60000: pg.wait_for_function('t=>["osdL","osdM","osdB","osdR"].some(i=>document.getElementById(i).textContent.includes(t))',arg=t,timeout=ms)
    pg.goto('http://127.0.0.1:8797/'); osd('PLUG IN'); pg.wait_for_timeout(600); shot('1-unplugged')
    ctl('plug'); popt('Station connected'); osd('INSERT TAPE'); pg.wait_for_timeout(4500); shot('2-empty')
    ok(pg.evaluate('!juke.a.paused'),'8-bit music plays while idle')
    ctl(f'in {R}/sim/strange.bin'); popt('Tape in'); pg.wait_for_timeout(500); shot('3-inserted'); osd('READING'); pg.wait_for_timeout(300)
    osd('PLAY ▶'); osd('BACKING UP'); pg.wait_for_timeout(1500); shot('4-playing')
    ok(pg.evaluate('player.playing&&deckA.currentTime>0.5&&juke.a.paused'),'tape plays by itself and the music stops')
    popt('Backed up'); pg.wait_for_timeout(4600)
    pg.click('#tabShelf'); pg.locator('.case .rec:not([disabled])').nth(1).click(); popt('Hold on'); ok(not pg.evaluate('document.getElementById("ask").open'),'an original tape will not record until you unprotect it'); pg.click('#pop'); pg.click('#tabMake')
    ctl('out'); popt('Tape out'); pg.wait_for_timeout(2200)
    ctl(f'in {R}/sim/tapes/beach-day-tape.bin'); popt('Beach day'); osd('PLAY'); pg.wait_for_timeout(1500); shot('5-known')
    ok(pg.evaluate('player.shown>3&&g.getImageData(320,256,1,1).data[3]==255'),'known tape plays at once')
    pg.click('#kPlay'); ok(pg.evaluate('!player.playing'),'pause'); pg.click('#kPlay')
    pg.evaluate('deckA.currentTime=15.5'); osd('THE END',9000); shot('6-end')
    # make one
    pg.fill('#name','Summer 1994'); pg.set_input_files('#files',[R+'/sim/in/tall.jpg',R+'/sim/in/clip.mp4',R+'/sim/in/bad.jpg'])
    popt('Hold on'); pg.click('#pop'); pg.wait_for_function('clips.length==2')
    pg.click('#addTitle'); pg.locator('#clips textarea').fill('SUMMER\n1994'); pg.locator('#clips li').nth(2).get_by_title('Move earlier').click(); pg.locator('#clips li').nth(1).get_by_title('Move earlier').click()
    ok(pg.evaluate('clips.map(c=>c.kind).join()')=='title,image,video','clips reorder')
    pg.select_option('#song','midnight-rental'); pg.locator('#clips li').nth(1).locator('input').fill('5'); pg.keyboard.press('Tab'); pg.wait_for_timeout(200); shot('7-make')
    ok('0:16' in pg.inner_text('#gaugeText'),'length adds up: '+pg.inner_text('#gaugeText'))
    pg.click('#go'); pg.wait_for_timeout(1500); shot('8-making'); pg.wait_for_selector('#made:not([hidden])',timeout=90000); osd('PREVIEW'); pg.wait_for_timeout(1200); shot('9-preview')
    pg.click('#recMade'); pg.wait_for_timeout(300); shot('10-ask'); pg.click('#askGo'); osd('● REC'); pg.wait_for_timeout(2500); shot('11-recording')
    popt('It’s a tape',120000); pg.wait_for_timeout(600); shot('12-done'); ctl('save'); time.sleep(.5)
    live=open(R+'/sim/tapes/beach-day-tape.bin.live','rb').read(); made=[f for f in os.listdir(H) if f.startswith('Summer')]
    ok(open(H+'/'+made[0],'rb').read()==live,'the tape holds exactly what was previewed')
    pg.wait_for_timeout(7200); pg.click('#tabShelf'); pg.wait_for_timeout(700); shot('13-shelf')
    # put another one back on, but pull it out halfway
    pg.locator('.case .rec:not([disabled])').nth(1).click(); pg.click('#ask button[value=no]'); ok(pg.evaluate('station.phase')=='ready','changing your mind records nothing')
    pg.locator('.case .rec:not([disabled])').nth(1).click(); pg.click('#askGo'); pg.wait_for_function('station.phase=="recording"&&station.progress>.45',timeout=60000); ctl('out'); popt('The tape came out'); shot('14-pulled')
    ctl('unplug'); popt('Station unplugged'); osd('PLUG IN')
    pg.set_viewport_size(dict(width=520,height=900)); pg.wait_for_timeout(400); pg.click('#tabMake'); shot('15-narrow'); ok(pg.evaluate('document.documentElement.scrollWidth<=innerWidth+1'),'no sideways scroll when narrow')
    pg.set_viewport_size(dict(width=1100,height=700)); pg.wait_for_timeout(300); shot('16-small')
    errs=[e for e in errs if '400' not in e]; ok(not errs,'no page errors '+str(errs[:3])); print('ALL PAGE TESTS PASSED')
finally: app.kill(); sim.kill()
