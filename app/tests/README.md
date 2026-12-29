# Tape Station tests

These run the real board code against a pretend tape chip, so no hardware is touched. Linux or WSL only, because they use a pretend serial port.

1. Copy the flasher's `core` and `data` folders into `app/`. `pip install numpy pillow pyserial imageio-ffmpeg playwright`, then `playwright install chromium`.
2. `python3 tests/make_samples.py` makes the sample files. Everything in them is colors, text and tones.
3. `python3 tests/test_engine.py` covers tapes in and out, backups, protection, recording, and pulling a tape at four points of a recording.
4. `python3 tests/test_make.py` covers pictures, video, music, titles, limits and bad files.
5. `python3 tests/test_page.py` drives the whole page in a browser.

**Not covered:** Windows startup, a real Pico, and a real tape going in slowly or at an angle. Check those by hand.
