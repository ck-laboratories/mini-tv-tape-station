"""Tape Station: a friendly front end for Miniverse "Real TV" tapes.

  python station.py             open it now
  python station.py --start     the same, with no console window
  python station.py --watch     wait quietly and open when the station is plugged in
  python station.py --install   start --watch every time you sign in to Windows
  python station.py --uninstall undo that

It uses the tape format, encoder and board code in core/ (the Mini Verse Real TV Flasher by section9agent,
External_Green6645 and RandomMan25XX). Everything stays on this computer: the page is only served to 127.0.0.1.
"""
from __future__ import annotations

import hashlib
import io
import json
import logging
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from PIL import Image, ImageDraw, ImageFont, ImageOps

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from core import flasher, media, tapefmt as tf  # noqa: E402

PORT = int(os.environ.get("STATION_PORT", "8766"))
WEB = HERE / "station_web"
LIB = Path(os.environ.get("STATION_HOME", HERE / "Tape Library"))
CACHE = LIB / "cache"
UPLOADS = CACHE / "uploads"
for d in (LIB, CACHE, UPLOADS):
    d.mkdir(parents=True, exist_ok=True)
logging.basicConfig(filename=CACHE / "station.log", level=logging.INFO, format="%(asctime)s %(message)s")
log = logging.getLogger("station")

KS = tf.Keystore("safe")
SIZE, SECTOR = flasher.SIZE, flasher.SECTOR
HEAD = tf.DATA_ADDR                       # boot sector, file tables and root folder
WINDOW_GONE_AFTER = 90                    # browsers slow a hidden page's timers down to about one a minute


class StationError(Exception):
    pass


class TapeGone(StationError):
    pass


# ------------------------------------------------------------------------------------------ small helpers
def load_json(p: Path, default):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def save_json(p: Path, obj):
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)


def clean_name(s: str, fallback="Untitled tape") -> str:
    s = re.sub(r"[^\w .,!'&()\-]+", " ", s or "", flags=re.UNICODE)
    return re.sub(r"\s+", " ", s).strip()[:60].strip() or fallback


def file_name(s: str) -> str:
    return re.sub(r"[^\w .\-]+", "", s, flags=re.UNICODE).strip(" .")[:60] or "tape"


def used_bytes(boot: bytes) -> int:
    """How much of the chip the tape's own file table says is in use. 0 means a blank or unknown tape."""
    if boot[510:512] != b"\x55\xaa":
        return 0
    n = int.from_bytes(boot[19:21], "little") * 512
    return n if HEAD < n <= SIZE else SIZE


def sample_spots(used: int) -> list[int]:
    lo, hi = HEAD, max(HEAD + 512, (used or SIZE) - 512)
    return [(lo + (hi - lo) * k // 11) // 512 * 512 for k in range(12)]


def fingerprint(read) -> str:
    """Tells tapes apart after reading about 30 KB. read(address, count) returns bytes."""
    head = read(0, HEAD)
    h = hashlib.sha256(head)
    for a in sample_spots(used_bytes(head)):
        h.update(read(a, 512))
    return h.hexdigest()[:20]


# ------------------------------------------------------------------------------------------------ library
class Library:
    """Every tape image we have, by content. library.json holds the names and settings."""

    def __init__(self):
        self.lock = threading.RLock()
        self.file = LIB / "library.json"
        self.items: dict[str, dict] = load_json(self.file, {})
        self.media: dict[str, dict] = {}
        self.items = {k: v for k, v in self.items.items() if Path(self.path(v)).is_file()}

    @staticmethod
    def path(item) -> Path:
        p = Path(item["file"])
        return p if p.is_absolute() else LIB / p

    def save(self):
        with self.lock:
            save_json(self.file, self.items)

    def import_folder(self, folder: Path):
        """First run: put the tape files that already sit next to the program on the shelf (they are not moved)."""
        files = sorted(folder.glob("*.bin"), key=lambda f: (f.name.lower().startswith("backup"), f.stat().st_mtime))
        for f in files:
            if f.stat().st_size != SIZE:
                continue
            img = f.read_bytes()
            if used_bytes(img[:512]) and self.key(img) not in self.items:
                made = not f.name.lower().startswith("backup")
                name = re.sub(r"[-_]+", " ", re.sub(r"[-_]tape$", "", f.stem)) if made else None
                self.add(img, name.capitalize() if name else None, made, keep=f)

    @staticmethod
    def key(img: bytes) -> str:
        return hashlib.sha256(img).hexdigest()[:20]

    def add(self, img: bytes, name: str | None, made: bool, keep: Path | None = None) -> dict:
        key = self.key(img)
        with self.lock:
            if key in self.items:
                return self.items[key]
            info = dict(id=key, fp=fingerprint(lambda a, n: img[a:a + n]), made=made, protected=not made,
                        added=time.time(), tag=None, seconds=None, frames=0, fps=10, playable=False)
            try:
                d = tf.decode_dump(img, KS, check=False)
                info.update(tag=d.tag, seconds=round(len(d.frames) / max(1, d.fps), 1), frames=len(d.frames),
                            fps=d.fps, playable=bool(d.frames))
            except Exception as e:
                log.info("tape %s can't be played: %s", key, e)
            info["name"] = clean_name(name or (f"Tape {info['tag']}" if info["tag"] else "Mystery tape"))
            if keep:
                info["file"] = str(keep)
            else:
                base = f"{file_name(info['name'])} {time.strftime('%Y-%m-%d %H%M%S')}"
                info["file"], n = base + ".bin", 2
                while (LIB / info["file"]).exists():
                    info["file"], n = f"{base} {n}.bin", n + 1
                tmp = LIB / (info["file"] + ".part")
                tmp.write_bytes(img)
                os.replace(tmp, LIB / info["file"])
            self.items[key] = info
            self.save()
            return info

    def by_fp(self, fp):
        with self.lock:
            return next((v for v in self.items.values() if v["fp"] == fp), None)

    def image(self, key) -> bytes:
        return self.path(self.items[key]).read_bytes()

    def get_media(self, key) -> dict:
        """Audio plus frames, ready for the page. Frames that are damaged repeat the last good one."""
        with self.lock:
            if key in self.media:
                return self.media[key]
        m = make_media(self.image(key))
        with self.lock:
            while len(self.media) > 5:
                self.media.pop(next(iter(self.media)))
            self.media[key] = m
        return m


def make_media(img: bytes) -> dict:
    d = tf.decode_dump(img, KS, check=False)
    good, frames, bad = None, [], 0
    for jp in d.frames:
        try:
            im = Image.open(io.BytesIO(jp))
            im.load()
            end = jp.rfind(b"\xff\xd9")
            good = jp[:end + 2] if end > 0 else jp
        except Exception:
            bad += 1
        frames.append(good)
    frames = [f or next((x for x in frames if x), b"") for f in frames]
    blob = b"".join(len(f).to_bytes(4, "little") + f for f in frames)
    thumb = b""
    if frames and frames[0]:
        im = Image.open(io.BytesIO(frames[min(len(frames) - 1, len(frames) // 3)])).convert("RGB")
        b = io.BytesIO()
        im.transpose(Image.Transpose.ROTATE_90).resize((320, 256), Image.Resampling.LANCZOS).save(b, "JPEG", quality=85)
        thumb = b.getvalue()
    return dict(fps=d.fps, count=len(frames), bad=bad, frames=blob, audio=d.mp3, thumb=thumb,
                seconds=round(len(frames) / max(1, d.fps), 1))


LIBRARY = Library()
CONFIG_FILE = LIB / "config.json"
CONFIG = load_json(CONFIG_FILE, {})


# ------------------------------------------------------------------------------------------------- events
class Bus:
    """What the page needs to know. It asks for everything newer than the last event it has seen."""

    def __init__(self):
        self.lock = threading.Lock()
        self.seq = 0
        self.events = []
        self.windows: dict[str, float] = {}      # each open window and when it last asked for news

    def say(self, kind, **data):
        with self.lock:
            self.seq += 1
            self.events = self.events[-60:] + [dict(seq=self.seq, kind=kind, **data)]
        log.info("event %s %s", kind, {k: v for k, v in data.items() if k != "tape"})

    def since(self, n):
        with self.lock:
            return [e for e in self.events if e["seq"] > n]

    def hello(self, window):
        with self.lock:
            self.windows.pop("opening", None)
            self.windows[window] = time.time()

    def bye(self, window):
        with self.lock:
            self.windows.pop(window, None)

    def quiet_for(self):
        with self.lock:
            return time.time() - max(self.windows.values(), default=0.0)

    def page_open(self):
        return self.quiet_for() < WINDOW_GONE_AFTER


BUS = Bus()


# ------------------------------------------------------------------------------------------ the Pico + tape
PEEK = """elif c == 'PEEK':          # added by Tape Station: read the chip ID, then let go of the wires again
                t = Bus(a[0], a[1], a[2], fast, dly)
                i, j = jedec(t), jedec(t)
                t.release()
                say('OK ' + (i.hex() if i == j else '000000'))
            elif c == 'ID':"""


# The Pico 2 (RP2350) keeps its pin registers at different places from the RP2040: word number there -> here.
RP2350_REGISTERS = {"5": "6", "6": "8", "9": "14", "10": "16"}     # set high, set low, output on, output off


def station_firmware(src: str) -> str:
    """The flasher project's board code, plus what this station needs.

    PEEK: between looks for a tape, no pin is driven at all.
    Pico 2: a second copy of the fast routine with the Pico 2's register numbers, used only on that chip."""
    src = src.replace("\r\n", "\n")
    body = re.search(r"^@micropython\.viper\ndef _fx\(.*?\n(?=\n\n)", src, re.M | re.S)
    if "elif c == 'ID':" not in src or not body:
        raise StationError("core/tapefw.py isn't a version this works with. Tape Station was tested with flasher 1.6.")
    if "RP2350" not in src:
        moved = re.sub(r"sio\[(\d+)\] =", lambda m: f"sio[{RP2350_REGISTERS[m[1]]}] =", body[0]).replace("def _fx(", "def _fx2350(")
        pick = "\n\nIS_2350 = 'RP2350' in getattr(sys.implementation, '_machine', '')\nif IS_2350:\n    _fx = _fx2350\n"
        src = src[:body.end()] + "\n\n" + moved + pick + src[body.end():]
        if src.count("\n    dly = 2\n") != 1:
            raise StationError("core/tapefw.py isn't a version this works with. Tape Station was tested with flasher 1.6.")
        src = src.replace("\n    dly = 2\n", "\n    dly = 6 if IS_2350 else 2     # the Pico 2 runs faster, so wait longer per clock\n")
    return src.replace("elif c == 'ID':", PEEK, 1)


def prepare_firmware():
    out = CACHE / "station_fw.py"
    out.write_bytes(station_firmware((HERE / "core" / "tapefw.py").read_text(encoding="utf-8")).encode())
    flasher.FW = out


def pico_ports():
    from serial.tools import list_ports
    fake = os.environ.get("STATION_FAKE_PORT")
    if fake:
        return [dict(device=fake, serial="FAKE")] if os.path.exists(fake) else []
    return [dict(device=p.device, serial=p.serial_number or p.device) for p in list_ports.comports() if p.vid == 0x2E8A]


def our_port():
    ports = pico_ports()
    mine = CONFIG.get("station")
    if mine:
        return next((p for p in ports if p["serial"] == mine), None)
    return ports[0] if ports else None


class Station(threading.Thread):
    """Owns the serial port. One thing at a time: look for a tape, read it, or record it."""

    def __init__(self):
        super().__init__(daemon=True)
        self.board = None
        self.phase = "unplugged"          # unplugged, busy, starting, empty, reading, backing, ready, recording
        self.label = ""
        self.progress = 0.0
        self.tape = None                  # library item, or a dict with just a name while it's being read
        self.fp = None
        self.jobs: queue.Queue = queue.Queue()
        self.pins = load_json(HERE / "tape_pins.json", dict(cs=1, clk=2, data=0))
        self.plugged = False
        self.writing = False
        self.serial = None
        self.last_error = ""

    # -- what the page sees
    def state(self):
        t = self.tape
        return dict(phase=self.phase, label=self.label, progress=round(self.progress, 4),
                    tape=public(t) if t else None, plugged=self.plugged, error=self.last_error)

    def set(self, phase, label="", progress=0.0):
        self.phase, self.label, self.progress = phase, label, progress

    # -- wire level
    def peek(self) -> bool:
        p = self.pins
        return self.board.cmd(f"PEEK {p['cs']} {p['clk']} {p['data']}", 5).split()[1] in flasher.KNOWN

    def grab(self):
        p = self.pins
        self.board.cmd(f"PINS {p['cs']} {p['clk']} {p['data']}", 5)

    def still_there(self):
        if self.board.cmd("ID", 5).split()[1] not in flasher.KNOWN:
            raise TapeGone("The tape came out.")

    def read(self, a, n):
        return self.board.read(a, n)

    def read_span(self, a, b, out: bytearray, report):
        while a < b:
            n = min(32768, b - a)
            out[a:a + n] = self.read(a, n)
            self.still_there()             # a pulled tape reads as all ones, so ask for the chip ID after each piece
            a += n
            report(a)

    # -- main loop
    def run(self):
        while True:
            try:
                self.step()
            except TapeGone:
                self.gone()
            except Exception as e:
                log.exception("station")
                self.last_error = str(e)
                self.drop()
                time.sleep(1.5)

    def drop(self):
        if self.board:
            try:
                self.board.close()
            except Exception:
                pass
        self.board = None
        if self.tape:
            self.tape = self.fp = None
            BUS.say("removed")

    def gone(self):
        was = self.phase
        self.tape = self.fp = None
        self.set("empty")
        BUS.say("removed", early=was in ("reading", "backing", "recording"), recording=was == "recording")

    def step(self):
        port = our_port()
        if bool(port) != self.plugged:
            self.plugged = bool(port)
            BUS.say("plugged" if port else "unplugged")
            if port:
                self.last_error = ""
                if not BUS.page_open():
                    open_window()
        if not port:
            self.drop()
            self.set("unplugged")
            time.sleep(1.0)
            return
        if not BUS.page_open():            # nobody is looking: leave the port free for other programs
            self.drop()
            self.set("starting", "Waiting for the window")
            time.sleep(1.0)
            return
        if not self.board:
            self.set("starting", "Waking up the station")
            try:
                b = flasher.Board(port["device"])
            except flasher.FlashError as e:
                self.set("busy", "Another program is using the station")
                self.last_error = str(e)
                time.sleep(2.0)
                return
            self.board = b
            b.start()
            self.last_error = ""
            self.serial = port["serial"]
            self.set("empty")
            BUS.say("online")
        try:
            job = self.jobs.get_nowait()
        except queue.Empty:
            job = None
        if job:
            self.do_job(job)
            return
        here = self.peek()
        if here and not self.tape:
            time.sleep(0.35)               # let the plug settle, then make sure
            if self.peek():
                self.tape_in()
                return
        elif not here and self.tape:
            time.sleep(0.15)
            if not self.peek():
                self.gone()
        time.sleep(0.4)

    # -- a tape went in
    def tape_in(self, fresh=False):
        self.set("reading", "Looking at the tape", 0.0)
        if not CONFIG.get("station"):          # a tape answered, so this Pico is the station and not some other project
            CONFIG["station"] = self.serial
            save_json(CONFIG_FILE, CONFIG)
        if not fresh:
            BUS.say("inserted")
        self.grab()
        fp = fingerprint(self.read)
        self.still_there()
        known = None if fresh else LIBRARY.by_fp(fp)
        if known:
            self.tape, self.fp = known, fp
            self.set("ready")
            BUS.say("ready", tape=public(known), known=True)
            return
        boot = self.read(0, 512)
        used = used_bytes(boot)
        self.fp = fp
        if boot == b"\xff" * 512 and any(self.read(a, 512) != b"\xff" * 512 for a in sample_spots(SIZE)):
            self.still_there()
            self.unfinished()
            BUS.say("ready", tape=public(self.tape))
            return
        self.tape = dict(id=None, name="New tape" if used else "Blank tape", protected=True, made=False)
        self.fp = fp
        first = bytearray(b"\xff" * SIZE)
        span = used or SIZE

        def part1(a):
            self.set("reading", "Reading the tape", a / span)
        self.read_span(0, span, first, part1)
        if not used:
            if first.count(0xFF) == SIZE:
                self.tape = dict(id=None, name="Blank tape", protected=False, made=False, blank=True)
                self.set("ready")
                BUS.say("ready", tape=public(self.tape), blank=True)
                return
        else:
            preview = dict(id="now", name="New tape", protected=True, made=False)
            try:
                LIBRARY.media["now"] = make_media(bytes(first))
                self.tape = preview
                BUS.say("playable")
            except Exception as e:
                log.info("can't play this tape yet: %s", e)
        total = (SIZE - span) + SIZE

        def part2(a):
            self.set("backing", "Backing up", (a - span) / total)
        self.set("backing", "Backing up", 0.0)
        self.read_span(span, SIZE, first, part2)
        again = bytearray(SIZE)

        def part3(a):
            self.set("backing", "Double-checking the backup", (SIZE - span + a) / total)
        self.read_span(0, SIZE, again, part3)
        if again != first:
            self.set("ready")
            BUS.say("trouble", text="Two reads of this tape didn't match, so I didn't save a backup. Push the tape in firmly, "
                                    "or take it out and put it back.")
            return
        item = LIBRARY.add(bytes(first), None, False)
        self.tape = item
        self.set("ready")
        BUS.say("backedup", tape=public(item))

    def unfinished(self):
        self.tape = dict(id=None, name="Unfinished recording", protected=False, made=True, unfinished=True)
        self.set("ready")

    # -- recording
    def do_job(self, job):
        self.writing = False
        try:
            if job["do"] == "reread":
                if not self.tape:
                    raise StationError("There's no tape in the station.")
                self.tape_in(fresh=True)
            elif job["do"] == "record":
                self.record(job)
        except TapeGone:
            raise
        except (StationError, flasher.FlashError) as e:
            if isinstance(e, flasher.FlashError) and not self.peek():
                raise TapeGone("The tape came out.") from e
            if self.writing:                   # it stopped partway, so what's on the tape is neither one nor the other
                self.grab()
                self.fp = fingerprint(self.read)
                self.unfinished()
                e = StationError("The recording stopped partway. Push the tape in firmly and record again. "
                                 "What was on it before is safe on your shelf.")
            self.set("ready" if self.tape else "empty")
            BUS.say("trouble", text=str(e))

    def record(self, job):
        item = LIBRARY.items.get(job["id"])
        if not item:
            raise StationError("That tape isn't on the shelf any more.")
        if not self.tape:
            raise StationError("Put a tape in first.")
        if self.fp != job["over"]:
            raise StationError("That's a different tape from the one you agreed to record over. Nothing was changed.")
        if self.tape.get("protected"):
            raise StationError("This tape is protected. Cover its tab first.")
        image = LIBRARY.image(job["id"])
        if len(image) != SIZE:
            raise StationError("That file isn't a whole tape. Nothing was changed.")
        self.set("recording", "Checking the tape", 0.0)
        b = self.board
        self.grab()
        if fingerprint(self.read) != self.fp:
            raise StationError("The tape changed while I was looking. Nothing was recorded. Take it out and put it back.")
        cur = bytearray(SIZE)
        self.read_span(0, SIZE, cur, lambda a: self.set("recording", "Checking the tape", 0.15 * a / SIZE))
        leftover = bool(self.tape.get("unfinished"))        # part of a tape that is already on the shelf
        if not leftover and cur.count(0xFF) != SIZE and LIBRARY.key(bytes(cur)) not in LIBRARY.items:
            again = bytearray(SIZE)
            self.read_span(0, SIZE, again, lambda a: self.set("recording", "Backing it up first", 0.15 + 0.1 * a / SIZE))
            if again != cur:
                raise StationError("I couldn't get a clean backup of this tape, so nothing was recorded. Reseat it and try again.")
            LIBRARY.add(bytes(cur), None, False)
        spots = range(0, SIZE, SECTOR)
        todo = [a for a in spots if cur[a:a + SECTOR] != image[a:a + SECTOR]]
        if todo:
            self.writing = True
            if int(b.cmd("SR").split()[1], 16) & 0x3C:
                b.cmd("UNPROTECT")
            # The first sector is what makes a tape readable. It goes first when erasing and last when writing, so a
            # recording that gets cut short can never pass for a finished tape.
            todo = [a for a in todo if a] + [0]
            erase = [0] + [a for a in todo[:-1] if any((x & y) != y for x, y in zip(cur[a:a + SECTOR], image[a:a + SECTOR]))]
            if len(erase) > 200:
                self.set("recording", "Erasing (about 20 seconds)", 0.27)
                b.cmd("ERASECHIP", timeout=120)
                todo = [a for a in spots if a and image[a:a + SECTOR] != b"\xff" * SECTOR] + [0]
            else:
                for i, a in enumerate(erase):
                    b.cmd(f"ERASE4K {a}")
                    self.set("recording", "Erasing", 0.25 + 0.1 * (i + 1) / len(erase))
            for i, a in enumerate(todo):
                b.write_sector(a, image[a:a + SECTOR])
                if i % 16 == 0:
                    self.still_there()
                self.set("recording", "Recording", 0.35 + 0.45 * (i + 1) / len(todo))
        back = bytearray(SIZE)
        self.read_span(0, SIZE, back, lambda a: self.set("recording", "Checking every byte", 0.80 + 0.2 * a / SIZE))
        bad = [a for a in spots if back[a:a + SECTOR] != image[a:a + SECTOR]]
        for a in bad:
            b.cmd(f"ERASE4K {a}")
            b.write_sector(a, image[a:a + SECTOR])
        if any(self.read(a, SECTOR) != image[a:a + SECTOR] for a in bad):
            raise StationError("Some of the recording didn't stick.")
        self.tape, self.fp = item, item["fp"]
        self.set("ready")
        BUS.say("recorded", tape=public(item))


def public(t):
    keys = ("id", "name", "made", "protected", "seconds", "frames", "fps", "tag", "playable", "added", "blank", "unfinished")
    d = {k: t.get(k) for k in keys}
    if t is STATION.tape:
        d["fp"] = STATION.fp
    return d


# ------------------------------------------------------------------------------------------ making a tape
W, H = 640, 512                              # four times the TV's 160 x 128
FILES: dict[str, dict] = {}
JOBS: dict[str, dict] = {}
MAKE_LOCK = threading.Lock()
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff", ".jfif"}
INKS = {"blue": ((20, 30, 190), (255, 255, 255)), "black": ((12, 12, 14), (255, 240, 200)),
        "sunset": ((226, 78, 44), (255, 236, 196)), "teal": ((10, 110, 112), (255, 226, 120))}


def take_upload(name: str, stream, length: int) -> dict:
    ext = Path(name).suffix.lower()[:8]
    fid = uuid.uuid4().hex[:12]
    dst = UPLOADS / f"{fid}{ext if re.fullmatch(r'[.][a-z0-9]+', ext) else ''}"
    left = length
    with open(dst, "wb") as f:
        while left > 0:
            chunk = stream.read(min(1 << 20, left))
            if not chunk:
                break
            f.write(chunk)
            left -= len(chunk)
    try:
        if left:
            raise StationError("The file didn't arrive in one piece. Try again.")
        rec = dict(id=fid, name=Path(name).name[:80], path=str(dst))
        if ext in IMAGE_EXT:
            im = ImageOps.exif_transpose(Image.open(dst)).convert("RGB")
            im.thumbnail((1600, 1600))
            im.save(UPLOADS / f"{fid}.still.png")
            rec.update(kind="image", path=str(UPLOADS / f"{fid}.still.png"))
            thumb = im
        else:
            try:
                info = media.probe(str(dst))
            except media.MediaError:
                raise StationError(f"I can't open {Path(name).name}. "
                                   + ("Save it as a JPG or PNG first." if ext in (".heic", ".heif", ".avif", ".svg") else
                                      "Try an MP4, MOV, JPG, PNG, MP3 or WAV."))
            cover = ext in (".mp3", ".m4a", ".flac", ".ogg", ".opus", ".aac", ".wma", ".wav")
            if info["has_video"] and not cover:
                rec.update(kind="video", duration=round(info["duration"], 2), sound=info["has_audio"])
                t = CACHE / f"{fid}.png"
                media._run(["-ss", f"{min(1.0, info['duration'] / 3):.2f}", "-i", str(dst), "-frames:v", "1", "-vf", "scale=320:-2", str(t)])
                thumb = Image.open(t).convert("RGB")
                t.unlink(missing_ok=True)
            elif info["has_audio"]:
                rec.update(kind="audio", duration=round(info["duration"], 2))
                thumb = None
            else:
                raise StationError(f"There's no picture or sound in {Path(name).name}.")
        if thumb is not None:
            thumb = ImageOps.fit(thumb, (200, 160))
            b = io.BytesIO()
            thumb.save(b, "JPEG", quality=82)
            rec["thumb"] = b.getvalue()
    except StationError:
        dst.unlink(missing_ok=True)
        raise
    except Exception as e:
        dst.unlink(missing_ok=True)
        log.exception("upload")
        raise StationError(f"I can't open {Path(name).name}.") from e
    FILES[fid] = rec
    return {k: v for k, v in rec.items() if k not in ("path", "thumb")}


def draw_card(text: str, ink: str, dst: Path):
    """A title card in the style of a VCR's on-screen text."""
    bg, fg = INKS.get(ink, INKS["blue"])
    im = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(im)
    text = (text or "").strip()[:140] or "MY TAPE"
    for size in (150, 128, 108, 92, 78, 66, 56, 48):
        font = ImageFont.truetype(str(WEB / "fonts" / "VT323.ttf"), size)
        lines = []
        for para in text.split("\n"):
            line = ""
            for word in para.split():
                if d.textlength((line + " " + word).strip(), font=font) <= W - 80 or not line:
                    line = (line + " " + word).strip()
                else:
                    lines.append(line)
                    line = word
            lines.append(line)
        step = int(size * 0.86)
        if len(lines) * step <= H - 90 and all(d.textlength(x, font=font) <= W - 60 for x in lines):
            break
    y = (H - len(lines) * step) // 2 - size // 10
    for x in lines:
        w = d.textlength(x, font=font)
        d.text(((W - w) / 2 + 5, y + 5), x, font=font, fill=tuple(c // 3 for c in bg))
        d.text(((W - w) / 2, y), x, font=font, fill=fg)
        y += step
    im.save(dst)


def num(v, lo, hi, default):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return default
    return default if v != v else max(lo, min(hi, v))


def picture_filter(fit: str) -> str:
    if fit == "fit":
        s = f"scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2"
    else:
        s = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}"
    return s + ",setsar=1"


ENC = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "12", "-pix_fmt", "yuv420p", "-r", "30",
       "-c:a", "pcm_s16le", "-ar", "44100", "-ac", "2"]


def make_tape(progress, spec: dict) -> dict:
    clips = list(spec.get("clips") or [])[:40]
    music, music_path = spec.get("music") or {}, None
    if music.get("song"):
        song = re.sub(r"[^a-z0-9-]", "", str(music["song"]))
        music_path = WEB / "music" / f"{song}.mp3"
    elif music.get("file") in FILES:
        music_path = Path(FILES[music["file"]]["path"])
    if music_path and not music_path.is_file():
        raise StationError("I can't find that song any more. Pick it again.")
    if not clips and not music_path:
        raise StationError("Add a picture, a video, a title or some music first.")
    fit = "fit" if spec.get("fit") == "fit" else "crop"
    zoom, look = bool(spec.get("zoom")), bool(spec.get("vhs"))
    with tempfile.TemporaryDirectory(dir=CACHE) as td:
        td = Path(td)
        parts = []
        if not clips:                            # music on its own gets a picture made from the sound
            length = num(spec.get("seconds"), 2, tf.LONG_MAX_SECONDS, 30.0)
            if music.get("file"):
                left = FILES[music["file"]]["duration"] - num(music.get("start"), 0, 1e6, 0)
                length = max(1.0, min(length, left))
            out = td / "p0.mov"
            src = ["-stream_loop", "-1"] if music.get("song") else []
            media._run(src + ["-ss", f"{num(music.get('start'), 0, 1e6, 0):.2f}", "-i", str(music_path),
                              "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-filter_complex",
                              f"[0:a]volume=7,showfreqs=s=20x{H // 8}:mode=bar:ascale=cbrt:fscale=log:win_size=1024:colors=0xFFC72C|0xFF6B35,"
                              f"scale={W}:{H}:flags=neighbor,fps=30,setsar=1[v]",
                              "-map", "[v]", "-map", "1:a", "-t", f"{length:.2f}"] + ENC + [str(out)])
            parts.append(out)
        for i, c in enumerate(clips):
            progress(0.02 + 0.28 * i / len(clips), f"Clip {i + 1} of {len(clips)}")
            out = td / f"p{i}.mov"
            kind = c.get("kind")
            silent = ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]
            if kind == "video":
                f = FILES.get(c.get("file"))
                if not f:
                    raise StationError("One of the videos is missing. Add it again.")
                a = num(c.get("start"), 0, f["duration"], 0)
                b = num(c.get("end"), 0, f["duration"], f["duration"])
                if b - a < 0.3:
                    raise StationError(f"The clip from {f['name']} is too short. Give it at least a second.")
                sound = f["sound"] and not c.get("mute")
                media._run(["-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", f["path"]] + silent +
                           ["-map", "0:v:0", "-map", "0:a:0" if sound else "1:a", "-vf", picture_filter(fit) + ",fps=30",
                            "-af", "apad", "-t", f"{b - a:.3f}"] + ENC + [str(out)])
            else:
                secs = num(c.get("seconds"), 0.5, tf.LONG_MAX_SECONDS, 4.0)
                if kind == "title":
                    still = td / f"card{i}.png"
                    draw_card(str(c.get("text") or ""), str(c.get("ink") or "blue"), still)
                    vf = f"scale={W}:{H},setsar=1,fps=30"
                else:
                    f = FILES.get(c.get("file"))
                    if not f:
                        raise StationError("One of the pictures is missing. Add it again.")
                    still = Path(f["path"])
                    vf = picture_filter(fit) + ",fps=30"
                    if zoom:
                        n = max(2, int(secs * 30))
                        z = f"1+0.12*on/{n}" if i % 2 == 0 else f"1.12-0.12*on/{n}"
                        vf = (picture_filter(fit).replace(f"{W}:{H}", f"{W * 3}:{H * 3}") +
                              f",zoompan=z='{z}':x='(iw-iw/zoom)/2':y='(ih-ih/zoom)/2':d=1:s={W}x{H}:fps=30,setsar=1")
                media._run(["-loop", "1", "-framerate", "30", "-t", f"{secs:.3f}", "-i", str(still)] + silent +
                           ["-map", "0:v", "-map", "1:a", "-vf", vf, "-t", f"{secs:.3f}"] + ENC + [str(out)])
            parts.append(out)
        progress(0.32, "Splicing it together")
        lst = td / "list.txt"
        lst.write_text("".join(f"file '{p.name}'\n" for p in parts))
        cut = td / "cut.mov"
        media._run(["-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(cut)])
        dur = media.probe(str(cut))["duration"]
        if dur > tf.LONG_MAX_SECONDS + 0.05:
            raise StationError(f"That's {dur:.0f} seconds. A tape holds {tf.LONG_MAX_SECONDS:.0f} at most, so trim something.")
        if dur < 1:
            raise StationError("That's under a second. Make it a little longer.")
        src = cut
        if look or music_path:
            src = td / "mixed.mov"
            inp, fc = ["-i", str(cut)], []
            if look:                             # worn-tape look: colour bleed, soft wobble, a little noise
                fc.append("[0:v]rgbashift=rh=4:bh=-4,eq=saturation=1.35:contrast=1.06:gamma=1.04,noise=alls=9:allf=t,"
                          "drawbox=y='mod(t*90,620)-60':h=26:c=white@0.10:t=fill[v]")
            if music_path:
                if music.get("song"):
                    inp += ["-stream_loop", "-1"]
                inp += ["-ss", f"{num(music.get('start'), 0, 1e6, 0):.2f}", "-i", str(music_path)]
                vol = num(music.get("volume"), 0, 1, 0.8)
                own = num(music.get("clips"), 0, 1, 1.0)
                fc.append(f"[0:a]volume={own:.2f}[c];[1:a]aresample=44100,volume={vol:.2f},apad[m];"
                          f"[c][m]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]")
            media._run(inp + ["-filter_complex", ";".join(fc), "-map", "[v]" if look else "0:v",
                              "-map", "[a]" if music_path else "0:a", "-t", f"{dur:.3f}"] + ENC + [str(src)])
        progress(0.42, "Recording the sound")
        tf.LAYOUT = "safe"
        _, fps, per = tf.plan_repeat(dur, 1, "auto")
        length = min(per, tf.MAX_FRAMES) / fps
        fade = min(num(spec.get("fade"), 0, 3, 1.0), length / 3)
        has_sound = bool(music_path) or any(c.get("kind") == "video" and not c.get("mute") and FILES.get(c.get("file"), {}).get("sound") for c in clips)
        mp3 = media.encode_mp3(str(src), 0, length, has_sound, True, fade)
        progress(0.48, "Shrinking it to mini TV size")
        frames = media.extract_frames(str(src), 0, length, "stretch", fps=fps, fade_out=fade)
        if not frames:
            raise StationError("No picture came out of that. Try a different file.")
    best = media.fit_quality(frames, len(mp3), progress=lambda f: progress(0.52 + 0.36 * f, "Fitting it on the tape"),
                             ks=KS, fps=fps, qmin=10 if length > tf.MAX_SECONDS else 30)
    if not best:
        raise StationError("There's too much detail to fit. Make it shorter.")
    q, jp = best
    progress(0.9, "Winding the tape")
    img, _ = tf.build_image(mp3, jp, tf.DEFAULT_TITLE, KS, srcs=frames, q0=q, fps=fps)
    item = LIBRARY.add(img, clean_name(spec.get("name"), "My tape"), True)
    return dict(tape=public(item), quality=q, fps=fps)


def start_make(spec) -> str:
    jid = uuid.uuid4().hex[:10]
    job = JOBS[jid] = dict(state="running", progress=0.0, label="Getting ready", result=None, error=None)

    def progress(f, label):
        job.update(progress=max(job["progress"], float(f)), label=label)

    def run():
        with MAKE_LOCK:
            try:
                job.update(result=make_tape(progress, spec), state="done", progress=1.0)
            except (StationError, tf.TapeError) as e:
                job.update(state="error", error=str(e))
            except media.MediaError as e:
                log.error("make: %s", e)
                job.update(state="error", error="One of those files gave me trouble. Try saving it as an MP4, JPG or MP3.")
            except Exception:
                log.exception("make")
                job.update(state="error", error="Something went wrong while making the tape. The details are in Tape Library, cache, station.log.")
    threading.Thread(target=run, daemon=True).start()
    return jid


# ------------------------------------------------------------------------------------------- the web page
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css", ".js": "text/javascript", ".mp3": "audio/mpeg",
         ".ttf": "font/ttf", ".woff2": "font/woff2", ".png": "image/png", ".jpg": "image/jpeg", ".svg": "image/svg+xml", ".ico": "image/x-icon"}


class Page(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def allowed(self):
        """Only this computer's own page may talk to the station, never some other website."""
        host = self.headers.get("Host", "")
        origin = self.headers.get("Origin")
        good = {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}
        return host in good and (not origin or origin.split("//")[-1] in good)

    def send(self, code, body, ctype="application/json", extra=()):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in extra:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def json(self, obj, code=200):
        self.send(code, json.dumps(obj).encode())

    def ranged(self, data, ctype):
        m = re.match(r"bytes=(\d+)-(\d*)", self.headers.get("Range") or "")
        if m and int(m[1]) < len(data):
            a, b = int(m[1]), min(int(m[2] or len(data) - 1), len(data) - 1)
            return self.send(206, data[a:b + 1], ctype, [("Content-Range", f"bytes {a}-{b}/{len(data)}"), ("Accept-Ranges", "bytes")])
        self.send(200, data, ctype, [("Accept-Ranges", "bytes")])

    def do_GET(self):
        u = urlparse(self.path)
        p = unquote(u.path)
        try:
            if not self.allowed():
                return self.json(dict(error="no"), 403)
            if p == "/api/state":
                q = parse_qs(u.query)
                BUS.hello(q.get("me", [""])[0][:40])
                since = int(q.get("since", ["0"])[0])
                return self.json(dict(station=STATION.state(), events=BUS.since(since), seq=BUS.seq))
            if p == "/api/library":
                with LIBRARY.lock:
                    items = sorted(LIBRARY.items.values(), key=lambda t: -t["added"])
                    return self.json([public(t) for t in items])
            if p.startswith("/api/job/"):
                j = JOBS.get(p.rsplit("/", 1)[1])
                return self.json(j) if j else self.json(dict(error="no such job"), 404)
            m = re.fullmatch(r"/media/(now|[0-9a-f]{20})/(info|frames|audio|thumb)", p)
            if m:
                key, what = m.groups()
                if key != "now" and key not in LIBRARY.items or key == "now" and "now" not in LIBRARY.media:
                    return self.json(dict(error="That tape isn't on the shelf."), 404)
                x = LIBRARY.get_media(key)
                if what == "info":
                    return self.json({k: x[k] for k in ("fps", "count", "bad", "seconds")})
                if what == "frames":
                    return self.send(200, x["frames"], "application/octet-stream")
                if what == "thumb":
                    return self.send(200, x["thumb"], "image/jpeg")
                return self.ranged(x["audio"], "audio/mpeg")
            m = re.fullmatch(r"/upload/([0-9a-f]{12})/(thumb|file)", p)
            if m and m[1] in FILES:
                f = FILES[m[1]]
                if m[2] == "thumb":
                    return self.send(200, f.get("thumb", b""), "image/jpeg")
                return self.stream(Path(f["path"]))
            f = (WEB / ("index.html" if p == "/" else p.lstrip("/"))).resolve()
            if f.is_relative_to(WEB.resolve()) and f.is_file():
                return self.ranged(f.read_bytes(), TYPES.get(f.suffix, "application/octet-stream"))
            self.json(dict(error="not found"), 404)
        except (ConnectionError, BrokenPipeError):
            pass
        except Exception as e:
            log.exception("get %s", p)
            self.json(dict(error=str(e)), 500)

    def stream(self, path: Path):
        size = path.stat().st_size
        m = re.match(r"bytes=(\d+)-(\d*)", self.headers.get("Range") or "")
        a = min(int(m[1]), size - 1) if m else 0
        b = min(int(m[2]) if m and m[2] else size - 1, size - 1, a + (8 << 20) if m else size - 1)
        self.send_response(206 if m else 200)
        self.send_header("Content-Type", "video/mp4" if path.suffix in (".mp4", ".mov", ".m4v") else "application/octet-stream")
        self.send_header("Content-Length", str(b - a + 1))
        self.send_header("Accept-Ranges", "bytes")
        if m:
            self.send_header("Content-Range", f"bytes {a}-{b}/{size}")
        self.end_headers()
        with open(path, "rb") as f:
            f.seek(a)
            left = b - a + 1
            while left > 0:
                chunk = f.read(min(1 << 18, left))
                if not chunk:
                    break
                self.wfile.write(chunk)
                left -= len(chunk)

    def do_POST(self):
        u = urlparse(self.path)
        p = u.path
        n = int(self.headers.get("Content-Length") or 0)
        try:
            if not self.allowed():
                self.close_connection = True
                return self.json(dict(error="no"), 403)
            if p == "/api/bye":                  # the window closed
                self.rfile.read(n)
                BUS.bye(parse_qs(u.query).get("me", [""])[0][:40])
                return self.json(dict(ok=True))
            if self.headers.get("X-Tape-Station") != "1":
                self.close_connection = True
                return self.json(dict(error="no"), 403)
            if p == "/api/upload":
                name = parse_qs(u.query).get("name", ["file"])[0]
                try:
                    return self.json(take_upload(name, self.rfile, n))
                except StationError:
                    self.close_connection = True
                    raise
            body = json.loads(self.rfile.read(n) or b"{}")
            if p == "/api/show":
                if BUS.quiet_for() > 2:   # otherwise it's already on screen
                    open_window()
                return self.json(dict(ok=True))
            if p == "/api/make":
                return self.json(dict(job=start_make(body)))
            if p == "/api/record":
                if STATION.phase != "ready":
                    raise StationError("Wait until the tape is ready, then try again." if STATION.tape else "Put a tape in first.")
                STATION.jobs.put(dict(do="record", id=str(body.get("id")), over=body.get("over")))
                return self.json(dict(ok=True))
            if p == "/api/reread":
                STATION.jobs.put(dict(do="reread"))
                return self.json(dict(ok=True))
            if p in ("/api/rename", "/api/protect"):
                with LIBRARY.lock:
                    t = LIBRARY.items.get(body.get("id"))
                    if not t:
                        raise StationError("That tape isn't on the shelf yet. Wait for the backup to finish.")
                    if p.endswith("rename"):
                        t["name"] = clean_name(body.get("name"), t["name"])
                    else:
                        t["protected"] = bool(body.get("on"))
                    LIBRARY.save()
                return self.json(public(t))
            if p == "/api/folder":
                if os.name == "nt":
                    os.startfile(LIB)            # type: ignore[attr-defined]
                return self.json(dict(ok=True))
            self.json(dict(error="not found"), 404)
        except StationError as e:
            self.json(dict(error=str(e)), 400)
        except (ConnectionError, BrokenPipeError):
            pass
        except Exception as e:
            log.exception("post %s", p)
            self.json(dict(error=str(e)), 500)


# ------------------------------------------------------------------------------------------- the window
SERVER = None


def open_window():
    """Its own window, no address bar. Edge comes with Windows; Chrome works the same way."""
    with BUS.lock:                               # give it time to load before deciding nobody is looking
        BUS.windows["opening"] = time.time()
    if os.environ.get("STATION_NO_WINDOW"):
        return
    url = f"http://127.0.0.1:{SERVER.server_port}/"
    roots = [os.environ.get(k, "") for k in ("ProgramFiles(x86)", "ProgramFiles", "LocalAppData")]
    for tail in ("Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe"):
        for r in roots:
            exe = Path(r, tail)
            if r and exe.is_file():
                subprocess.Popen([str(exe), f"--app={url}", f"--user-data-dir={CACHE / 'window'}", "--window-size=1380,920",
                                  "--autoplay-policy=no-user-gesture-required", "--no-first-run", "--no-default-browser-check"])
                return
    webbrowser.open(url)


def ask_running_copy() -> bool:
    import urllib.request
    try:
        r = urllib.request.Request(f"http://127.0.0.1:{PORT}/api/show", b"{}", {"X-Tape-Station": "1"})
        return urllib.request.urlopen(r, timeout=3).status == 200
    except Exception:
        return False


def startup_link() -> Path:
    return Path(os.environ["APPDATA"], "Microsoft/Windows/Start Menu/Programs/Startup/Tape Station.lnk")


def install(on: bool):
    if os.name != "nt":
        sys.exit("Opening by itself is only set up for Windows.")
    link = startup_link()
    if not on:
        link.unlink(missing_ok=True)
        print("Done. Tape Station won't start by itself any more.")
        return
    pyw = Path(sys.executable).with_name("pythonw.exe")
    q = lambda s: "'" + str(s).replace("'", "''") + "'"
    ps = (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut({q(link)});$s.TargetPath={q(pyw if pyw.exists() else sys.executable)};"
          f"$s.Arguments={q(chr(34) + str(HERE / 'station.py') + chr(34) + ' --watch')};$s.WorkingDirectory={q(HERE)};$s.Save()")
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True)
    print("Done. Tape Station now waits in the background and opens when you plug the station in.")


STATION = Station()


def main():
    global SERVER
    if "--install" in sys.argv or "--uninstall" in sys.argv:
        return install("--install" in sys.argv)
    if "--start" in sys.argv:                    # open it without leaving a black console window behind
        pyw = Path(sys.executable).with_name("pythonw.exe")
        subprocess.Popen([str(pyw if pyw.exists() else sys.executable), str(HERE / "station.py")], cwd=HERE,
                         creationflags=getattr(subprocess, "DETACHED_PROCESS", 0), stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return
    watch = "--watch" in sys.argv
    try:
        ThreadingHTTPServer.allow_reuse_address = os.name != "nt"     # on Windows this would let two copies share the port
        SERVER = ThreadingHTTPServer(("127.0.0.1", PORT), Page)
    except OSError:
        if not watch and not ask_running_copy():
            sys.exit(f"Port {PORT} is taken by another program. Set STATION_PORT to a different number and try again.")
        return
    for old in UPLOADS.iterdir():                # uploads only matter while the window is open
        old.unlink(missing_ok=True)
    prepare_firmware()
    if not LIBRARY.items:
        LIBRARY.import_folder(Path(os.environ.get("STATION_IMPORT", HERE)))
    threading.Thread(target=SERVER.serve_forever, daemon=True).start()
    if not watch:
        open_window()
    else:
        STATION.plugged = False
    STATION.start()
    print(f"Tape Station is running at http://127.0.0.1:{SERVER.server_port}/  (Ctrl+C stops it)")
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        STATION.drop()


if __name__ == "__main__":
    main()
