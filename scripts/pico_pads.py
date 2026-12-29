"""MicroPython code shared by watch_tape.py and id_tape.py. It is sent to the Pico over USB.

Talks to the pads directly. RP2350 inputs leak when they sit at a middle voltage (erratum E9),
so every input stays switched off except for the instant it is read.
"""
PRELUDE = r'''
from machine import Pin, mem32
import time, micropython
PAD=0x40038004
@micropython.viper
def _rd(i:int, pad:int)->int:
    p=ptr32(0x40038004); s=ptr32(0xD0000000)
    p[i]=pad|0x40
    v=0
    v=0
    v=0
    r=s[1]
    p[i]=pad
    return (r>>i)&1
M=[0]*4
def hiz(i): mem32[0xD0000040]=1<<i; mem32[PAD+4*i]=0x12; M[i]=0x12
def up(i): mem32[0xD0000040]=1<<i; mem32[PAD+4*i]=0x1A; M[i]=0x1A
def low(i): mem32[PAD+4*i]=0x12; M[i]=0x12; mem32[0xD0000020]=1<<i; mem32[0xD0000038]=1<<i
def rd(i): return _rd(i,M[i])
for i in range(4): Pin(i,Pin.OUT,value=0)
'''
