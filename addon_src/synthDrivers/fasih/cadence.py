# -*- coding: utf-8 -*-
"""Optional Cadence Pulse voices (2.2): Zakaria Belhadi's (Notex29) small offline speech engine
(github.com/notex29/cadence-pulse-android-sdk, Cadence Pulse Binary SDK License).

Fasih ships none of it. Fasih menu > Cadence Pulse voices downloads, from the author's own repository, into the user's
NVDA settings folder (Fasih-config\\cadence):
  engine   cadence_pulse_x64.dll (one 64-bit DLL for every Cadence Pulse voice; it needs only Windows' own DLLs)
  ar       the Arabic voices: Tariq (male) and Layla (female)
  en       the English voices: Daniel and Claire, and their earlier tunings
Each file is checked against the SHA-256 below. Cadence Pulse's own diacritizer (BARQ) is not downloaded: the Arabic
voices read the text Fasih has already prepared (its numbers, abbreviations, dictionary and diacritizer, as with
every Fasih voice), turned by fix_text into the letters Cadence Pulse says as written.

A Cadence Pulse voice is a voice id that starts with "cadence:" ("cadence:ar:0" is Tariq). The Arabic ones are main
voices; the English ones read text in other languages, as secondary voices.

Riad Assoum (رياض أَسُّوم)."""

import ctypes
import hashlib
import json
import os
import queue
import re
import threading

PREFIX = "cadence:"
MANIFEST = "cadence.json"
SAMPLE_RATE = 16000

# the author's repository at the commit these files were checked at; a newer release is a new entry here
_GH = "https://raw.githubusercontent.com/notex29/cadence-pulse-android-sdk/df290ec62aaaa3259e5ecda139d17dd2ca601c4a/"
CATALOGUE = [
    # (kind, key, size in bytes, files: [(url, sha256, saved as)], extra)
    ("engine", "engine", 369029, [
        (_GH + "windows/cadence_pulse_x64.dll", "f4b276b1f372d75697269706fbed845fc0b62cd3e36dc41ce78eb479be750c9a", "cadence_pulse_x64.dll"),
        (_GH + "LICENSE", "72cf6c63770493d194065df316b80a68e3bf658a8d4186e89c98e35a6dc29e74", "LICENSE-Cadence-Pulse.txt"),
    ], {"library": "cadence_pulse_x64.dll"}),
    ("voices", "ar", 146040, [
        (_GH + "voices/ar/cadence_hnm_ar.bin", "686f249b7b1abb9b7df432f745d4ea11b1613eb0cdb04696a569444c487df744", "ar/cadence_hnm_ar.bin"),
    ], {"model": "ar/cadence_hnm_ar.bin",
        # (native voice number, name, gender)
        "voices": [(0, "Tariq", "male"), (1, "Layla", "female")]}),
    ("voices", "en", 2756299, [
        (_GH + "voices/en/cadence_hnm.bin", "6e8327093b5bb6592bbdd58cb3a0b73ef6d6141da58e4dbb7200acd354f360fe", "en/cadence_hnm.bin"),
        (_GH + "voices/en/cadence_hnm_dict.bin", "d8e723c1c003c86b0ac4717b2d0b6c444a6b9c2bdb996fd128ad7dd2f556e6ca", "en/cadence_hnm_dict.bin"),
    ], {"model": "en/cadence_hnm.bin", "dict": "en/cadence_hnm_dict.bin",
        "voices": [(0, "Daniel", "male"), (1, "Claire", "female"), (2, "Daniel (Legacy)", "male"), (3, "Claire (Legacy)", "female")]}),
]
# measured on a passage of six sentences (about 36 s from Aseel): the speed (Cadence Pulse rate at NVDA's rate 50) and
# level (dB) that bring each voice to the voice it stands beside, before Fasih's output stage: the Arabic voices to Aseel,
# the English ones to Bdl. At rate 50 Tariq is 1.32x and Layla 1.29x slower than Aseel; Daniel and Claire are faster than Bdl.
TUNING = {
    "ar:0": (1.325, -5.6), "ar:1": (1.293, -5.6),
    "en:0": (0.881, -6.5), "en:1": (0.795, -6.9), "en:2": (0.881, -8.2), "en:3": (0.795, -8.5),
}


def folder(config_path=None):
    if config_path is None:
        try:
            import globalVars
            config_path = globalVars.appArgs.configPath
        except Exception:
            config_path = os.path.expanduser("~")
    return os.path.join(config_path, "Fasih-config", "cadence")


def read_manifest(base):
    """What is installed: {"engine": {...}, "voices": {"ar": {...}, "en": {...}}}; each entry names its files in base."""
    try:
        with open(os.path.join(base, MANIFEST), encoding="utf-8") as f:
            m = json.load(f)
    except (OSError, ValueError):
        m = {}
    if not isinstance(m.get("engine"), dict):
        m["engine"] = {}
    if not isinstance(m.get("voices"), dict):
        m["voices"] = {}
    return m


def write_manifest(base, m):
    os.makedirs(base, exist_ok=True)
    tmp = os.path.join(base, MANIFEST + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(m, f, ensure_ascii=False, indent=1)
    os.replace(tmp, os.path.join(base, MANIFEST))


def entry_for(kind, key):
    return next((e for e in CATALOGUE if e[0] == kind and e[1] == key), None)


def manifest_entry(entry):
    """The manifest's record of one installed catalogue entry."""
    kind, key, _size, files, extra = entry
    e = dict(extra)
    e["files"] = [dest for _u, _s, dest in files if not dest.endswith(".txt")]
    return e


def _present(base, entry):
    return bool(entry) and bool(entry.get("files")) and all(os.path.isfile(os.path.join(base, f)) for f in entry["files"])


def library_path(base, m=None):
    m = m or read_manifest(base)
    e = m.get("engine") or {}
    if not _present(base, e):
        return None
    if os.environ.get("FASIH_CADENCE_LIB"):          # tests: the Linux build of the same engine
        return os.environ["FASIH_CADENCE_LIB"]
    # 2.22: the file name is Fasih's own, never the manifest's (a path written there could load any library into NVDA)
    return os.path.join(base, entry_for("engine", "engine")[4]["library"])


_checked = {}


def check_files(base, kind, key):
    """2.22: the installed files of a catalogue entry are hashed again before the engine loads them (once per change of
    the files), so a library or voice replaced after the download is refused instead of being run inside NVDA."""
    entry = entry_for(kind, key)
    if not entry:
        return False
    for _url, sha, dest in entry[3]:
        if dest.endswith(".txt"):
            continue
        path = os.path.join(base, dest)
        try:
            st = os.stat(path)
        except OSError:
            return False
        stamp = (st.st_size, st.st_mtime_ns)
        if _checked.get(path) == (stamp, sha):
            continue
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for block in iter(lambda: f.read(1 << 20), b""):
                h.update(block)
        if h.hexdigest() != sha:
            return False
        _checked[path] = (stamp, sha)
    return True


def voices(base):
    """[(id, label, language)] of the installed voices, e.g. ("cadence:ar:0", "Tariq", "ar"); none without the engine."""
    m = read_manifest(base)
    if not library_path(base, m):
        return []
    out = []
    for lang in ("ar", "en"):
        e = m["voices"].get(lang)
        if not _present(base, e):
            continue
        for n, name, _gender in e.get("voices", []):
            out.append(("%s%s:%d" % (PREFIX, lang, n), name, lang))
    return out


def is_cadence(voice):
    return isinstance(voice, str) and voice.startswith(PREFIX)


def parse(voice):
    """"cadence:ar:1" -> ("ar", 1)"""
    try:
        _p, lang, n = voice.split(":", 2)
        return lang, int(n)
    except ValueError:
        return "ar", 0


# --- Arabic text: Fasih's prepared text -> the letters Cadence Pulse says ---------------------------------------------
# Cadence Pulse reads every written letter (measured: each silent letter adds about 150 ms of sound), so what Fasih's
# RHVoice language knows from the spelling is written out here, with the rules Fasih's neural voices use for the same
# reason (neural.py): silent alifs dropped, hidden long vowels written (هذا، ذلك، لكن، الرحمن، الله...), the name of God
# with its long a, hamzat al-wasl said only at the start of speech. A wasl alif inside a sentence stays a plain alif,
# which Cadence Pulse passes over as it should. Its own pausal rules (ta marbuta at a pause) are left to it.

_neural = None


def _nt():
    global _neural
    if _neural is None:
        try:
            from . import neural as mod
        except ImportError:
            import importlib.util
            spec = importlib.util.spec_from_file_location("fasih_neural_text_rules", os.path.join(os.path.dirname(os.path.abspath(__file__)), "neural.py"))
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
        _neural = mod
    return _neural


_P = "[.,!?،؛؟;:]"


def fix_text(text):
    nt = _nt()
    t = re.sub("([ً-ِ])ّ", "ّ\\1", text)                 # shadda first
    t = re.sub("ُوْ?ا(?=$|\\s|" + _P + ")", "ُو", t)   # ذَهَبُوا: its alif is silent
    t = re.sub("(?:ًا|اً)(?=$|" + _P + ")", "َا", t)   # -an at a pause: -ā
    t = t.replace("ًا", "ً").replace("اً", "ً")           # inside: -an, alif silent
    t = re.sub("(?:ًى|ىً)(?=$|" + _P + ")", "َى", t)   # مُسْتَشْفًى at a pause: -ā
    t = re.sub("(?:ًى|ىً)", "ً", t)                     # inside: -an
    toks = re.split("(\\s+)", t)
    words = [k for k, tok in enumerate(toks) if tok.strip()]
    out = []
    first = True
    for k, tok in enumerate(toks):
        if not tok.strip():
            out.append(tok)
            continue
        m = re.match("^(" + _P + "*)(.*?)(" + _P + "*)$", tok)
        a, w, z = m.group(1), m.group(2), m.group(3)
        if a:
            first = True
        pause = bool(z) or k == words[-1]
        w = nt._allah(w, first)
        w = nt._said(w, pause)
        if first and w[:1] in ("ٱ", "ا") and len(w) > 2:
            if w[1] == "ل":
                w = "أَ" + w[1:]              # ٱلْ at the start of speech: أَلْ
            elif w[2] in ("ْ", "ّ"):
                w = "إِ" + w[1:]              # ٱذْهَبُوا at the start of speech: إِذْهَبُوا
        out.append(a + w.replace("ٱ", "ا") + z)
        first = bool(z)
    return "".join(out)


# --- the engine --------------------------------------------------------------------------------------------------------

_CB = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.POINTER(ctypes.c_int16), ctypes.c_int, ctypes.c_void_p)


class _Lib(object):
    """cadence_pulse_x64.dll, with one engine per language, loaded when a Cadence Pulse voice first speaks."""

    def __init__(self, path):
        self.path = path
        L = self.L = ctypes.CDLL(path)
        vp, cp, f = ctypes.c_void_p, ctypes.c_char_p, ctypes.c_float
        for pre in ("cadence_", "cadence_ar_"):
            getattr(L, pre + "destroy").argtypes = [vp]
            getattr(L, pre + "reset").argtypes = [vp]
            getattr(L, pre + "cancel").argtypes = [vp]
            getattr(L, pre + "set_voice").argtypes = [vp, ctypes.c_int]
            getattr(L, pre + "set_voice").restype = ctypes.c_int
            for p in ("rate", "pitch", "inflection", "volume"):
                getattr(L, pre + "set_" + p).argtypes = [vp, f]
            getattr(L, pre + "synthesize_stream").argtypes = [vp, cp, _CB, vp]
            getattr(L, pre + "synthesize_stream").restype = ctypes.c_int
        L.cadence_create.argtypes = [cp, cp]
        L.cadence_create.restype = vp
        L.cadence_ar_create.argtypes = [cp]
        L.cadence_ar_create.restype = vp
        self.handles = {}

    def handle(self, lang, base, entry):
        h = self.handles.get(lang)
        if h is None:
            model = os.path.join(base, entry["model"]).encode("utf-8")
            if lang == "ar":
                h = self.L.cadence_ar_create(model)
            else:
                h = self.L.cadence_create(model, os.path.join(base, entry["dict"]).encode("utf-8"))
            if not h:
                raise RuntimeError("the Cadence Pulse %s voices could not be loaded" % lang)
            self.handles[lang] = h
        return h

    def close(self):
        for lang, h in list(self.handles.items()):
            (self.L.cadence_ar_destroy if lang == "ar" else self.L.cadence_destroy)(h)
        self.handles = {}
        if os.name == "nt":
            # let go of the DLL, so Fasih menu > Cadence Pulse voices can remove or replace it without restarting NVDA
            try:
                # 2.23: a private kernel32, so NVDA's shared ctypes.windll.kernel32 is not changed for every add-on
                k32 = ctypes.WinDLL("kernel32")
                k32.FreeLibrary.argtypes = [ctypes.c_void_p]
                k32.FreeLibrary(self.L._handle)
            except Exception:
                pass
        self.L = None


class _Host(object):
    """What the driver's speaking code needs of a voice's runner (as for neural voices): a lock, ensure(), the rate."""

    rate = SAMPLE_RATE

    def __init__(self, engine, voice):
        self.engine, self.voice = engine, voice
        self.lock = threading.Lock()

    def ensure(self):
        self.engine._handle(self.voice)


class Engine(object):
    """The driver's handle on the Cadence Pulse voices (one per Fasih instance)."""

    RAW = False                 # its sound goes through Fasih's output stage like Fasih's own voices
    MAX_RATE = 4.0              # Cadence Pulse's fastest
    BOOST = 2.3                 # Rate boost, as for Fasih's other voices
    TAIL_MS = 100               # the silence it leaves after a sentence, taken off the pause the driver adds

    def __init__(self, module_dir=None, base=None):
        self.base = base or folder()
        self.lib = None
        self.lock = threading.Lock()
        self.hosts = {}

    def _handle(self, voice):
        lang, _n = parse(voice)
        m = read_manifest(self.base)
        path = library_path(self.base, m)
        e = m["voices"].get(lang)
        if not path or not _present(self.base, e):
            raise RuntimeError("this Cadence Pulse voice is not installed")
        if not check_files(self.base, "voices", lang) or not (os.environ.get("FASIH_CADENCE_LIB")
                                                              or check_files(self.base, "engine", "engine")):
            raise RuntimeError("a Cadence Pulse file is not the one that was downloaded; download it again")
        e = dict(entry_for("voices", lang)[4])           # the voice files by Fasih's own names, never the manifest's
        if self.lib is None or self.lib.path != path:
            if self.lib is not None:
                self.lib.close()
            self.lib = _Lib(path)
        return self.lib.handle(lang, self.base, e)

    def host(self, voice):
        h = self.hosts.get(voice)
        if h is None:
            h = self.hosts[voice] = _Host(self, voice)
        return h

    @classmethod
    def params(cls, voice, rate, pitch, volume, boost=False):
        """NVDA's 0..100 -> Cadence Pulse's (rate, pitch, volume), at the speed and level of Fasih's other voices: they
        take 1.95x as long at 0 and 0.52x at 100 as at 50, and Rate boost makes them 2.3x faster again."""
        lang, n = parse(voice)
        speed1, level_db = TUNING.get("%s:%d" % (lang, n), (1.0, 0.0))
        speed = 2.0 ** ((rate - 50) / 50.0) * speed1
        if boost:
            speed *= cls.BOOST
        # NVDA's volume on the curve of Fasih's RHVoice voices, as neural.volume_gain (cadence.py is also loaded on its
        # own, so the two lines are kept in step by tests/test_cadence.py rather than imported)
        v = max(0.0, min(100.0, float(volume)))
        gain = 0.25 + 0.015 * v if v < 50 else v / 50.0
        gain *= 10.0 ** (level_db / 20.0)
        return (max(0.4, min(cls.MAX_RATE, speed)), max(0.5, min(2.0, 2.0 ** ((pitch - 50) / 120.0))),
            max(0.0, min(2.0, gain)))

    def speak(self, voice, text, rate=50, pitch=50, volume=50, boost=False, cancel=None):
        """Yields 16-bit mono PCM blocks at 16 kHz while the engine speaks (on a thread of its own); a set cancel event
        stops it within a few milliseconds."""
        lang, n = parse(voice)
        if lang == "ar":
            text = fix_text(text)
        if not text.strip():
            return
        data = text.encode("utf-8")
        q = queue.Queue()
        stop = threading.Event()
        pre = "cadence_ar_" if lang == "ar" else "cadence_"

        def on_pcm(pcm, count, _user):
            if stop.is_set() or (cancel is not None and cancel.is_set()):
                return 1
            q.put(ctypes.string_at(pcm, 2 * count))
            return 0
        cb = _CB(on_pcm)

        def run():
            try:
                with self.lock:
                    h = self._handle(voice)
                    L = self.lib.L
                    getattr(L, pre + "reset")(h)
                    getattr(L, pre + "set_voice")(h, n)
                    r, p, v = self.params(voice, rate, pitch, volume, boost)
                    getattr(L, pre + "set_rate")(h, r)
                    getattr(L, pre + "set_pitch")(h, p)
                    getattr(L, pre + "set_volume")(h, v)
                    rc = getattr(L, pre + "synthesize_stream")(h, data, cb, None)
                q.put(None if rc >= 0 else RuntimeError("Cadence Pulse could not read this text (%d)" % rc))
            except Exception as e:
                q.put(e)
        t = threading.Thread(target=run, name="FasihCadence", daemon=True)
        t.start()
        try:
            while True:
                x = q.get()
                if x is None:
                    return
                if isinstance(x, Exception):
                    raise x
                yield x
        finally:
            stop.set()
            t.join(5.0)

    def sample_rate(self, voice):
        return SAMPLE_RATE

    def close(self):
        with self.lock:
            if self.lib is not None:
                self.lib.close()
                self.lib = None
        self.hosts = {}
