# Mini TV Tape Station

Put your own videos on the tapes for a toy TV you can hold in your hand.

![A custom tape playing on the mini TV](docs/playing.gif)

The MGA Miniverse Real TV plays short shows from tiny VHS-style tapes. Each tape is a 2 MB memory chip behind a USB-C socket. This project is a 3D-printed dock and a retro app that read, back up and record those tapes, using a Raspberry Pi Pico 2 W and five wires.

| ![The printed station with a tape in it](docs/station.jpg) | ![The Tape Station app](docs/app.png) |
|---|---|
| The station. The tape only fits one way up. | The app. Pop in a tape and it plays. |

- **Pop a tape in** and it plays on screen while the app backs it up.
- **Drop in pictures, videos or music,** add titles, preview it, and record it to the tape.
- **No soldering,** as long as the Pico comes with its pins on. The TV is not modified.

## Start here

| | |
|---|---|
| [Build guide](docs/build-guide.md) | Parts, wiring, and proving the wires before a tape gets steady power |
| [Tape Station guide](docs/tape-station.md) | Print the dock, make the wire kit, install and use the app |
| [What went wrong](docs/what-went-wrong.md) | The dead ends, and what each one taught me |

## What's in the box

| Folder | |
|---|---|
| [`app/`](app) | The Tape Station app, its sounds and its tests |
| [`print/`](print) | Print files, STEP files and a [dimensioned drawing](print/station-base-drawing.pdf) |
| [`scripts/`](scripts) | Two small tools that check a tape before it gets steady power |
| [`docs/`](docs) | Guides, photos and the [wiring diagram](docs/wiring-diagram.png) |

## Before you try it

- **3.3 V only.** The socket looks like USB-C, but it isn't USB. Never connect 5 V, and never plug a tape into a charger or computer.
- **Label side up.** A flipped tape gets power on the wrong pin. The printed dock blocks that. Bare wires don't.
- **Start with a spare tape.** The app backs a tape up before it records, but a spare is still cheaper than a regret.

## What isn't here

- **The tape format code.** The app runs on top of [Mini Verse Real TV Flasher](https://github.com/section9agent/Minibrands-Real-TV-Flasher), which you download from its own page.
- **Tape backups or show footage.** Those belong to their owners. Please don't share yours either.

## How well it's tested

- **On real hardware (December 2026):** one TV, one station, one Windows 11 PC. Two tapes read and backed up, one of them recorded over several times. Recording and verifying a tape takes about 2 minutes.
- **On a simulated tape chip:** pulling a tape out mid-recording, flipping between tapes, blank tapes and bad files. The [tests](app/tests) run the real board code.
- **Not tested:** other TV or tape versions, Mac, or Linux with a real station.

## Credits

- **section9agent, External_Green6645 and RandomMan25XX** worked out the tape format and made the flasher. This project stands on their work.
- **Claude** (Anthropic) helped with the code, the CAD, the debugging and these docs.
- Fonts: VT323, Archivo and Permanent Marker, under [their own licenses](app/station_web/fonts/LICENSES.txt).

My own work here is under the [MIT License](LICENSE). Not affiliated with or endorsed by MGA Entertainment.
