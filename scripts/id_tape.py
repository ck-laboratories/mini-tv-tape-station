#!/usr/bin/env python3
"""
id_tape.py - ask the tape chip for its ID before you give it steady power.
Works out which way up the tape is, then feeds the
tape's + from a Pico signal pin at 3.3 V (low-drive setting) for well under a second. Reads only.

Wires for this script (unplug the Pico before you wire):
    Pico pin 1 (GP0) - A5       Pico pin 2 (GP1) - B5       Pico pin 3 (GND) - GND (B12)
    Pico pin 4 (GP2) - VCC A9   Pico pin 5 (GP3) - VCC A4
Needs: pip install pyserial. Pico 2 or Pico 2 W only (it uses RP2350 addresses).
"""
import sys
import time
from pico_pads import PRELUDE

ROLES = r'''
# pins: 0=A5 1=B5 2=A9 3=A4.  value: (+, CS, CLK, DATA)
ROLES={(0,0,1,0):(3,1,2,0),(0,0,0,1):(2,0,3,1)}
'''
DEVICE = ROLES + r'''
def pd(i): mem32[0xD0000040]=1<<i; mem32[PAD+4*i]=0x16; M[i]=0x16
def out(i,v): mem32[0xD0000018 if v else 0xD0000020]=1<<i; mem32[PAD+4*i]=0x12; M[i]=0x12; mem32[0xD0000038]=1<<i
def state():
    for i in range(4): low(i)
    time.sleep_ms(5)
    for i in range(4): up(i)
    time.sleep_ms(100)
    return tuple(rd(i) for i in range(4))
def off():
    for i in range(4): low(i)
    time.sleep_ms(20)
    for i in range(4): hiz(i)
def xfer(tx,n):
    out(CS,0); time.sleep_us(20)
    for b in tx:
        for k in range(7,-1,-1):
            out(DA,(b>>k)&1); time.sleep_us(10)
            out(CK,1); time.sleep_us(10)
            if k or b is not tx[-1]: out(CK,0)
    up(DA)
    r=[]
    out(CK,0)
    for _ in range(n):
        v=0
        for k in range(8):
            time.sleep_us(20); v=v*2+rd(DA)
            out(CK,1); time.sleep_us(10); out(CK,0)
        r.append(v)
    out(CS,1); time.sleep_us(20)
    return r
try:
    t0=time.ticks_ms(); s=None; same=0
    while time.ticks_diff(time.ticks_ms(),t0)<60000:
        n=state(); same=same+1 if n==s else 0; s=n
        if s in ROLES and same>=8: break
    print('S',*s)
    if s in ROLES and same>=8:
        V,CS,CK,DA=ROLES[s]
        off(); out(V,1); time.sleep_ms(20)
        ok=rd(V); print('PWR',ok)
        if ok:
            for i in (CS,CK,DA): pd(i)
            time.sleep_ms(5)
            print('HANG',rd(CS),rd(CK),rd(DA))
            out(CS,1); out(CK,0); up(DA); time.sleep_ms(5)
            for _ in range(3): print('ID',*xfer(b'\x9f',3))
            print('PWR2',rd(V))
finally:
    off()
print('DONE')
'''
KNOWN = {'c22015': 'MX25L1606E, 2 MB', 'c22315': 'KH25V1606F, 2 MB'}


def report(lines):
    d = {}
    for ln in lines:
        f = ln.split()
        d.setdefault(f[0], []).append(f[1:])
    s = tuple(int(x) for x in d.get('S', [[9]])[0])
    if s not in ((0, 0, 1, 0), (0, 0, 0, 1)):
        return 'No steady tape connection. Push the tape on firmly and run it again.'
    if d.get('PWR') != [['1']]:
        return 'The + pin would not come up, so I stopped. Unplug the Pico and paste this.'
    plus = 'A4' if s[2] else 'A9'
    ids = {''.join('%02x' % int(x) for x in r) for r in d.get('ID', [])}
    if len(ids) == 1 and (i := ids.pop()) in KNOWN:
        return 'PASS: chip ID %s (%s). + is %s. The tape is talking.' % (i, KNOWN[i], plus)
    return 'Tape seen (+ looks like %s) but no good ID. Paste this.' % plus


def main():
    import serial
    from serial.tools import list_ports
    found = [p for p in list_ports.comports() if p.vid == 0x2E8A]
    if not found:
        sys.exit('No Pico found. Plug it in, and close anything else that is using it.')
    with serial.Serial(found[0].device, 115200, timeout=0.2) as s:
        s.write(b'\r\x03\x03'); time.sleep(0.3); s.reset_input_buffer()
        s.write(b'\r\x01'); time.sleep(0.3)
        if b'raw REPL' not in s.read(200):
            sys.exit('The Pico did not answer. Unplug it, plug it back in and try again.')
        code = (PRELUDE + DEVICE).encode()
        for i in range(0, len(code), 256):
            s.write(code[i:i + 256]); time.sleep(0.01)
        s.write(b'\x04')
        print('Push the tape on firmly and hold it still...')
        t0, buf = time.time(), b''
        while time.time() - t0 < 75 and b'DONE' not in buf and b'Traceback' not in buf:
            buf += s.read(64)
        time.sleep(0.3); buf += s.read(2000)
        s.write(b'\x03\x02')
    txt = buf.decode(errors='replace').replace('\x04', '\n').replace('>', '')
    if 'Traceback' in txt or 'DONE' not in txt:
        sys.exit('It did not finish. Paste this:\n' + txt)
    keep = [x.strip().removeprefix('OK') for x in txt.splitlines()]
    keep = [x for x in keep if x.split()[:1] and x.split()[0] in ('S', 'PWR', 'HANG', 'ID', 'PWR2')]
    print('\n' + report(keep) + '\n\nRaw readings:\n' + '\n'.join(keep))


if __name__ == '__main__':
    main()
