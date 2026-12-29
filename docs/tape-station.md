# Tape Station guide

![The station](station.jpg)

## 1. Print the dock

- Open [`print/tape-station.3mf`](../print/tape-station.3mf). It has both parts laid out: the base sits bottom down, the lid top down.
- PLA, 0.4 mm nozzle, 0.2 mm layers, 3 walls, **no supports**. About 50 g and 1 h 40 min on a Bambu Lab A1.
- **Print [`dock-fit-piece.3mf`](../print/dock-fit-piece.3mf) first.** It's 6 g and 20 minutes. Your test board should drop into the corners, and a tape should slide in and plug in without rubbing.
- With nothing powered, push a tape in **upside down**. The wall should stop it before it reaches the plug. If it doesn't, don't use the dock.

The socket on my tape sits 1.75 mm off center, so the dock does too. That offset is what blocks a flipped tape. If yours doesn't fit, the sizes are in the [drawing](../print/station-base-drawing.pdf), and the STEP files are there to edit.

**Known issue:** the lid has a little front-to-back play. A bit of tape on the catches fixes it.

## 2. Make the wires

Ordinary jumpers work, but short ones are easier to close the lid on.

![Wire map, seen from above with the pins up](station-wire-kit.png)

- Five wires, 22 AWG stranded, **100 mm** each, with female 2.54 mm pins on both ends.
- One 4-pin housing for Pico pins 1 to 4, and six 1-pin housings.
- Strip about 2.5 mm. The small wings grip bare copper and the big wings grip insulation. Tug every crimp.
- Before you plug in USB, check with a meter that red and black aren't connected to each other.

## 3. Put it together

- Drop the test board into its corners.
- Lower the Pico onto its pegs, **pins up**, USB at the back.
- Tuck the wires behind the test board and snap the lid on. If it pushes back, a wire is in the way.

## 4. Install the app (Windows)

1. Install [Python](https://www.python.org/downloads/) 3.10 or newer. Tick **Add python.exe to PATH**.
2. Download [Mini Verse Real TV Flasher](https://github.com/section9agent/Minibrands-Real-TV-Flasher) as a ZIP from its GitHub page and unzip it.
3. Copy everything from this project's [`app/`](../app) folder into that folder, next to its `core` and `data` folders.
4. Double-click **Set up Tape Station**. It installs what it needs, sets the app to wait in the background when you sign in, and opens it.

- Tested with flasher version 1.6. The app adds Pico 2 support by itself, so the flasher's own files don't change.
- **Stop opening automatically** turns off the background start.
- On Mac or Linux, `python station.py` should work, but I haven't tried it with a real station.

## 5. Use it

- **Plug in the station.** The window opens.
- **Put a tape in.** A new tape takes about 35 seconds to start playing and 75 seconds to back up. After that it's recognized right away.
- **Make a tape.** Drop in pictures, videos or music, and press **Make my tape**. It plays on the screen first. Nothing touches the tape until you press **Record it**.
- **Under 35 seconds looks best.** A tape holds up to 1:42, with a softer picture and choppier motion.
- **My tapes** is your shelf. Click a name to change it. You can record any of them back to a tape.

**What keeps your tapes safe**
- Tapes you didn't make in the app start out **protected**. Press **Protected** to unlock one.
- It backs up a tape before recording over it, and checks every byte afterward.
- Pull a tape out too early and the app will tell you it's unfinished. Record on it again and it's fine.

Everything stays on your computer. Your tapes are in the `Tape Library` folder.

## Something's wrong

| What you see | Try this |
|---|---|
| STATION IN USE | Close Thonny, the flasher app, or anything else using the Pico |
| INSERT TAPE, but one is in | Push it in firmly. Then check the wires with `scripts/id_tape.py`, red wire on pin 5 |
| Two reads didn't match | A loose crimp or a tape that isn't seated. Reseat it, then press **Re-read** |
| The window doesn't open | Double-click **Tape Station** |
