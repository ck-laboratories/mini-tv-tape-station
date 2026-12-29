# Build guide

Wire it up and prove it works. After this, the [Tape Station guide](tape-station.md) covers the printed dock and the app.

## Parts

- Raspberry Pi Pico 2 W **with header pins already on**
- USB-C male-to-female test board with pins (I used the minidodoca board, 2PH233976A)
- 5 female-to-female jumper wires, or [make your own](tape-station.md#2-make-the-wires)
- A USB cable that carries data, and a computer with Python 3.10 or newer
- A Miniverse Real TV and a **spare** tape

Check the test board first. With nothing plugged in, no two VCC pins should be connected to each other, and neither should any two GND pins. The tape uses those pins as separate signals, so boards that join them won't work.

## Wiring

![Wiring diagram](wiring-diagram.png)

| Wire | Test board | Pico | Job |
|---|---|---|---|
| red | VCC, between A3 and A5 | **pin 5** to test, then **pin 36** | + 3.3 V |
| black | GND, next to B11 | pin 3, GND | Ground |
| blue | A5 | pin 1, GP0 | Data, in and out |
| green | B5 | pin 2, GP1 | Chip select |
| yellow | VCC, between A8 and A10 | pin 4, GP2 | Clock |

- Hold the test board with the pins facing you, the male plug at the bottom and SGND on the left.
- **SGND is not the ground you want.**
- **There are two VCC pins on that row.** Red and yellow swapped puts power on the clock.
- The diagram shows the Pico from the top. In the station it lies pins up, so left and right swap. [This picture](station-wire-kit.png) shows it that way.

![The finished wiring](inside.jpg)

## Prove it

### 1. Set up the Pico
- Install [MicroPython](https://micropython.org/download/RPI_PICO2_W/). I used v1.29.0.
- On the computer: `pip install pyserial`
- Close Thonny, or anything else that is using the Pico.

### 2. Check that the tape connects
- Put the red wire on **pin 5**. Plug in the Pico and run:
  ```
  python scripts/watch_tape.py
  ```
- With it running, push the tape on, **label side up**. That's safe on pin 5, because this script only uses very weak currents. The line should change from `no tape touching` to `+ looks like A4`.
- It says `+ looks like A9`? The tape is upside down.

### 3. Ask the chip for its ID
- Leave everything where it is and run:
  ```
  python scripts/id_tape.py
  ```
- You want `PASS` and `+ is A4`. My spare tape answered `c22015`. The flasher project also lists `c22315`.
- If it doesn't pass, stop here. Don't move on to steady power.

### 4. Give it steady power
- Unplug the Pico. Move the red wire from pin 5 to **pin 36, 3V3(OUT)**.
- Never use pin 39 or 40. They carry about 5 V.
- **Until it's in the printed dock, unplug the Pico before you put a tape on.** Nothing else stops an upside-down tape.

Next: [print the dock and install the app](tape-station.md).
