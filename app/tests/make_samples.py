"""Makes every file the tests need, out of nothing but colors and tones. Run it once, from anywhere."""
import os, subprocess, sys
from pathlib import Path
APP = Path(__file__).resolve().parent.parent; SIM = APP / 'sim'; IN = SIM / 'in'; TAPES = SIM / 'tapes'
for d in (IN, TAPES): d.mkdir(parents=True, exist_ok=True)
os.environ.update(STATION_HOME=str(SIM / 'maker')); sys.path.insert(0, str(APP))
import station
from PIL import Image
ff = lambda *a: subprocess.run([station.media.ffmpeg_path(), '-loglevel', 'error', '-y', *a], check=True)
ff('-f', 'lavfi', '-i', 'testsrc2=s=1280x720:r=30:d=8', '-f', 'lavfi', '-i', 'sine=440:d=8', '-c:v', 'libx264', '-c:a', 'aac', '-shortest', str(IN / 'clip.mp4'))
ff('-f', 'lavfi', '-i', 'sine=330:d=20', str(IN / 'tune.mp3'))
ff('-f', 'lavfi', '-i', 'testsrc=s=600x900:d=3:r=10', '-an', str(IN / 'silent.mov'))
Image.effect_mandelbrot((1200, 1600), (-2, -1.5, 1, 1.5), 80).convert('RGB').save(IN / 'tall.jpg')
(IN / 'bad.jpg').write_bytes(b'hello'); (IN / 'note.pdf').write_bytes(b'%PDF-1.4 hi')
def tape(out, **spec):
    t = station.make_tape(lambda f, l: None, spec); (TAPES / out).write_bytes(station.LIBRARY.image(t['tape']['id'])); print(out)
title = lambda text, ink, s: dict(kind='title', text=text, ink=ink, seconds=s)
tape('road-trip-tape.bin', clips=[title('ROAD TRIP', 'teal', 6), title('DAY TWO', 'black', 6)], music=dict(song='midnight-rental'))
tape('beach-day-tape.bin', clips=[title('BEACH DAY', 'sunset', 8), title('THE END', 'blue', 8.3)], music=dict(song='saturday-static'))
tape('backup-old-show.bin', clips=[title('OLD SHOW', 'black', 9)], music=dict(song='slow-tracking'))
(SIM / 'blank.bin').write_bytes(b'\xff' * station.SIZE)
x = bytearray((TAPES / 'backup-old-show.bin').read_bytes()); x[0x1ff000] ^= 0x55; x[39] ^= 0x5a; (SIM / 'strange.bin').write_bytes(x)      # a tape nobody has seen before
