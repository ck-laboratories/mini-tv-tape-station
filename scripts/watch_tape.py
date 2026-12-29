#!/usr/bin/env python3
"""
watch_tape.py - live view of the tape pins. Leave it running while you pull the tape off,
put it on label side up, then turn it over.
Uses only the Pico's weak pull-ups, so it is safe to plug and unplug the tape while it runs.

Wires for this script (unplug the Pico before you wire):
    Pico pin 1 (GP0) - A5       Pico pin 2 (GP1) - B5       Pico pin 3 (GND) - GND (B12)
    Pico pin 4 (GP2) - VCC A9   Pico pin 5 (GP3) - VCC A4
Needs: pip install pyserial. Pico 2 or Pico 2 W only (it uses RP2350 addresses).
"""
import sys
import time
from pico_pads import PRELUDE

LIVE = r'''
def state():
    for i in range(4): low(i)
    time.sleep_ms(5)
    for i in range(4): up(i)
    time.sleep_ms(100)
    return tuple(rd(i) for i in range(4))
last=None; prev=None; same=0
t0=time.ticks_ms()
while time.ticks_diff(time.ticks_ms(),t0)<SECS*1000:
    s=state()
    same = same+1 if s==prev else 0
    prev=s
    if same>=5 and s!=last:
        last=s; print('S',*s)
for i in range(4): hiz(i)
print('DONE')
'''

# order: A5 B5 A9 A4. The + pin is loaded by the chip, CS and DATA hang off it, CLK stays free (high).
MEANING = {
    (1, 1, 1, 1): 'no tape touching',
    (0, 0, 1, 0): 'TAPE, right way up: + looks like A4',
    (0, 0, 0, 1): 'TAPE, upside down: + looks like A9',
}


def meaning(s):
    return MEANING.get(tuple(s), 'mixed (moving, or not fully on)')


def main(secs=90):
    import serial
    from serial.tools import list_ports
    found = [p for p in list_ports.comports() if p.vid == 0x2E8A]
    if not found:
        sys.exit('No Pico found. Plug it in, and close Thonny if it is open.')
    with serial.Serial(found[0].device, 115200, timeout=0.2) as s:
        s.write(b'\r\x03\x03'); time.sleep(0.3); s.reset_input_buffer()
        s.write(b'\r\x01'); time.sleep(0.3)
        if b'raw REPL' not in s.read(200):
            sys.exit('The Pico did not answer. Unplug it, plug it back in and try again.')
        code = ('SECS=%d\n' % secs + PRELUDE + LIVE).encode()
        for i in range(0, len(code), 256):
            s.write(code[i:i + 256]); time.sleep(0.01)
        s.write(b'\x04')
        print('Live for %d seconds. Hold each position about 5 seconds:' % secs)
        print('  1) tape OFF   2) tape ON, label side up   3) tape ON, MGA side up\n')
        t0, buf = time.time(), b''
        try:
            while time.time() - t0 < secs + 10:
                buf += s.read(64)
                while b'\n' in buf:
                    ln, buf = buf.split(b'\n', 1)
                    f = ln.decode(errors='replace').strip().removeprefix('OK').split()
                    if f and f[0] == 'S':
                        v = [int(x) for x in f[1:5]]
                        print('%5.1fs   A5=%d B5=%d A9=%d A4=%d   %s' % (time.time() - t0, *v, meaning(v)), flush=True)
                    elif f == ['DONE']:
                        print('\nFinished.'); return
                if b'Traceback' in buf:
                    time.sleep(.5); sys.exit((buf + s.read(2000)).decode(errors='replace'))
        except KeyboardInterrupt:
            print('\nStopped.')
        finally:
            s.write(b'\x03'); time.sleep(0.2); s.write(b'\x02')


if __name__ == '__main__':
    main()
