# -*- coding: utf-8 -*-
"""Optional neural voices (2.2): MixerTTS / FastPitch acoustic models with a Vocos vocoder, by nipponjo
(github.com/nipponjo/tts_arabic, huggingface.co/nipponjo/tts-arabic-onnx).

Fasih ships none of it. Fasih menu > Neural voices downloads, into the user's NVDA settings folder:
  runtime   onnxruntime (Microsoft) and the Arabic text front end (tts_arabic's text module)
  models    an acoustic model (text -> mel)
  vocoders  a vocoder (mel -> sound)
Neural voices are listed only when the runtime, at least one model and at least one vocoder are installed.

Everything runs in neural_host (a separate process), never inside NVDA. A neural voice is a voice id that starts
with "neural:"; only those ids reach this module, so a compact or premium RHVoice voice can never go through a
vocoder. Their Latin text goes to Fasih's English (secondary) voice like any Arabic voice's.

Riad Assoum (رياض أَسُّوم), with PlanetBlindTech."""

import json
import os
import struct
import subprocess
import sys
import threading
import time
import importlib.util

PREFIX = "neural:"
DEFAULT_GAIN_DB = -7.0         # a model without measured gains
# measured gains of the catalogue's models, for a folder installed before its manifest carried them
KNOWN_GAINS = {"mixer128": [-11.7, -6.7, -6.5, -8.2], "mixer80": [-11.7, -6.9, -6.3, -8.0], "fastpitch": [-11.8, -7.1, -6.7, -7.7]}
MANIFEST = "neural.json"


def folder(config_path=None):
    if config_path is None:
        try:
            import globalVars
            config_path = globalVars.appArgs.configPath
        except Exception:
            config_path = os.path.expanduser("~")
    return os.path.join(config_path, "Fasih-config", "neural")


def read_manifest(base):
    """What is installed: {"runtime": {...}, "models": {key: {...}}, "vocoders": {key: {...}}} (written by the
    downloader; each entry names its files inside base)."""
    try:
        with open(os.path.join(base, MANIFEST), encoding="utf-8") as f:
            m = json.load(f)
    except (OSError, ValueError):
        m = {}
    for k in ("models", "vocoders"):
        m.setdefault(k, {})
    m.setdefault("runtime", {})
    return m


def write_manifest(base, m):
    os.makedirs(base, exist_ok=True)
    tmp = os.path.join(base, MANIFEST + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(m, f, ensure_ascii=False, indent=1)
    os.replace(tmp, os.path.join(base, MANIFEST))


def _present(base, entry):
    return bool(entry) and all(os.path.isfile(os.path.join(base, f)) for f in entry.get("files", []))


def runtime_library(base, m=None):
    m = m or read_manifest(base)
    rt = m.get("runtime") or {}
    if not _present(base, rt):
        return None
    return os.path.join(base, rt.get("library", "onnxruntime.dll" if os.name == "nt" else "libonnxruntime.so"))


def ready(base):
    """(manifest, installed models, installed vocoders), or None when neural voices cannot be offered yet."""
    m = read_manifest(base)
    if not runtime_library(base, m) or not os.path.isdir(os.path.join(base, "text")):
        return None
    models = {k: v for k, v in m["models"].items() if _present(base, v)}
    vocoders = {k: v for k, v in m["vocoders"].items() if _present(base, v)}
    if not models or not vocoders:
        return None
    return m, models, vocoders


def voices(base):
    """[(id, label)]: one voice per speaker of each installed model, e.g. ("neural:mixer128:0", "Mixer 1, neural")."""
    r = ready(base)
    if not r:
        return []
    _m, models, _v = r
    out = []
    for key, e in sorted(models.items(), key=lambda kv: kv[1].get("order", 50)):
        names = e.get("speakers") or ["%d" % (i + 1) for i in range(int(e.get("speaker_count", 1)))]
        for i, n in enumerate(names):
            out.append(("%s%s:%d" % (PREFIX, key, i), "%s %s" % (e.get("short", key), n)))
    return out


def is_neural(voice):
    return isinstance(voice, str) and voice.startswith(PREFIX)


def parse(voice):
    """"neural:mixer128:2" -> ("mixer128", 2)"""
    try:
        _p, model, spk = voice.split(":", 2)
        return model, int(spk)
    except ValueError:
        return voice[len(PREFIX):], 0


# --- text front end (downloaded with the runtime; loaded from the neural folder as its own package) ---
_front = {}


def front_end(base):
    """tts_arabic's text module, imported from base/text without touching sys.path for anything else."""
    path = os.path.join(base, "text")
    mod = _front.get(path)
    if mod is None:
        name = "fasih_neural_text"
        spec = importlib.util.spec_from_file_location(name, os.path.join(path, "__init__.py"),
                                                      submodule_search_locations=[path])
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
        _front[path] = mod
    return mod


_AR_LETTER = None


def token_ids(base, text):
    """Diacritized Arabic -> the models' token ids. As ClaritySynth found, a sentence that ends in
    a letter gets " ." so its last word is not cut short (the host trims the silence this adds)."""
    import re
    global _AR_LETTER
    if _AR_LETTER is None:
        _AR_LETTER = re.compile("[ء-ي][ً-ْٰ]*\\s*$")
    t = fix_text(text)
    t = re.sub("[^ء-ْٰ .,;:!?،؛؟\n]", " ", t)
    t = re.sub("[،؛;:]", ",", t).replace("؟", "?")
    t = re.sub("\\s+", " ", t).strip()
    if not t:
        return []
    if _AR_LETTER.search(t):
        t += " ."
    fe = front_end(base)
    try:
        tokens = fe.arabic_to_tokens(t)
    except Exception:
        return []
    return [fe.phon_to_id[p] for p in tokens if p in fe.phon_to_id]


_P = "[.,!?،؛؟;:]"
_ALLAH = None


def _allah(word, first):
    """The name of God in any of its written forms -> a spelling the front end reads right: its phonetiser knows only
    the bare word, and read بِٱللَّهِ without its bi- and وَٱللَّهِ with a short a."""
    global _ALLAH
    import re
    if _ALLAH is None:
        _ALLAH = re.compile("^([وفتب][َِ]?)?(لِ?)?[ٱا]?"
                            "لل?[َّٰ]*ا?ه([ً-ْ]*)$")
    m = _ALLAH.match(word)
    if not m:
        return word
    pre, lam, end = m.group(1) or "", m.group(2), m.group(3)
    core = word[len(pre) + len(lam or ""):]
    if lam is None and "لل" not in core:
        return word
    if lam:                                           # لِلَّهِ, وَلِلَّهِ
        return pre + "لِلَّاه" + end
    if pre:                                           # بِٱللَّهِ, وَٱللَّهِ, تَٱللَّهِ, فَٱللَّهُ
        return pre + "للَّاه" + end
    # alone: hamzat al-wasl is said only at the start of speech
    return ("أَ" if first else "ٱ") + "للَّاه" + end


def fix_text(text):
    """Fasih's diacritized text -> what the neural front end reads correctly (2.2):
    - the name of God with a prefix (bi-, wa-, fa-, ta-, li-) keeps its prefix and its long a;
    - hamzat al-wasl at the start of speech, or after a pause, is said (أَل / إِ); elsewhere it is silent as written;
    - the silent alif after waw al-jama'a (ذَهَبُوا) and after fathatan (كِتَابًا) is not read;
    - -an on alif maqsura (مُسْتَشْفًى) is read as a pause would (mustashfā)."""
    import re
    t = re.sub("ُوْ?ا(?=$|\\s|" + _P + ")", "ُو", text)
    t = t.replace("ًا", "ً").replace("اً", "ً")
    t = re.sub("ًى(?=$|\\s|" + _P + ")", "َى", t)
    out = []
    first = True
    for tok in re.split("(\\s+)", t):
        if not tok.strip():
            out.append(tok)
            continue
        m = re.match("^(" + _P + "*)(.*?)(" + _P + "*)$", tok)
        a, w, z = m.group(1), m.group(2), m.group(3)
        if a:
            first = True
        w = _allah(w, first)
        if first and w[:1] in ("ٱ", "ا") and len(w) > 2:
            if w[1] == "ل":
                w = "أَ" + w[1:]            # ٱلْ at the start of speech: أَلْ
            elif w[2] == "ْ":
                w = "إِ" + w[1:]            # ٱذْهَبُوا at the start of speech: إِذْهَبُوا
        out.append(a + w.replace("ٱ", "ا") + z)
        first = bool(z)
    return "".join(out)


class Host:
    """One neural_host process for an (acoustic model, vocoder) pair; restarted when it dies."""

    def __init__(self, exe, base, model, vocoder):
        self.exe, self.base, self.model, self.vocoder = exe, base, model, vocoder
        self.proc = None
        self.lock = threading.Lock()
        self.rate = int(vocoder.get("rate", 22050))

    def _start(self):
        flags = 0x08000000 if os.name == "nt" else 0          # CREATE_NO_WINDOW
        threads = max(1, min(4, (os.cpu_count() or 2) - 1))
        p = subprocess.Popen(
            [self.exe, runtime_library(self.base), os.path.join(self.base, self.model["files"][0]),
             os.path.join(self.base, self.vocoder["files"][0]), str(int(self.vocoder.get("hop", 256))), str(threads)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=flags, bufsize=0)
        head = _read(p.stdout, 4)
        if struct.unpack("<I", head)[0] != 1:
            _stop(p)
            raise RuntimeError("the neural voice could not be loaded")
        self.proc = p

    def ensure(self):
        if self.proc is None or self.proc.poll() is not None:
            self._start()

    def speak(self, ids, speaker=0, pace=1.0, pitch_mul=1.0, pitch_add=0.0, denoise=0.025, gain=1.0, cancel=None, tempo=1.0):
        """Yields 16-bit mono PCM blocks at self.rate; a set cancel event ends it at the next block."""
        if not ids:
            return
        with self.lock:
            self.ensure()
            p = self.proc
            req = b"S" + struct.pack("<Ififffff", len(ids), pace, speaker, pitch_mul, pitch_add,
                                     denoise, gain, tempo) + struct.pack("<%dq" % len(ids), *ids)
            try:
                p.stdin.write(req)
                p.stdin.flush()
                stopped = False
                while True:
                    if cancel is not None and cancel.is_set() and not stopped:
                        p.stdin.write(b"C")
                        p.stdin.flush()
                        stopped = True
                    (n,) = struct.unpack("<I", _read(p.stdout, 4))
                    if n == 0:
                        return
                    if n == 0xFFFFFFFF:
                        raise RuntimeError("the neural voice could not read this text")
                    data = _read(p.stdout, 2 * n)
                    if not stopped:
                        yield data
            except (OSError, EOFError, struct.error):
                _stop(p)
                self.proc = None
                raise

    def close(self):
        p, self.proc = self.proc, None
        if p is not None:
            try:
                p.stdin.write(b"Q")
                p.stdin.flush()
                p.wait(timeout=2)
            except Exception:
                _stop(p)


def _read(f, n):
    buf = b""
    while len(buf) < n:
        chunk = f.read(n - len(buf))
        if not chunk:
            raise EOFError
        buf += chunk
    return buf


def _stop(p):
    for step in (p.kill, lambda: p.wait(timeout=2), p.stdin.close, p.stdout.close):
        try:
            step()
        except Exception:
            pass


def host_exe(module_dir):
    """neural_host ships with Fasih (it is only a runner; it holds no voice)."""
    if os.environ.get("FASIH_NEURAL_HOST"):            # tests: the Linux build
        return os.environ["FASIH_NEURAL_HOST"]
    name = "neural_host.exe" if os.name == "nt" else "neural_host"
    for d in (module_dir, os.path.join(module_dir, "..", "..", "neural_host")):
        p = os.path.join(d, name)
        if os.path.isfile(p):
            return os.path.abspath(p)
    return None


class Engine:
    """The driver's handle: picks the vocoder, keeps one host, maps NVDA's rate/pitch/volume."""

    def __init__(self, module_dir, base=None):
        self.module_dir = module_dir
        self.base = base or folder()
        self.hosts = {}

    def vocoder_for(self, vocoders, wanted=None):
        if wanted in vocoders:
            return wanted
        return sorted(vocoders, key=lambda k: vocoders[k].get("order", 50))[0]

    def host(self, voice, vocoder=None):
        r = ready(self.base)
        if not r:
            raise RuntimeError("neural voices are not installed")
        _m, models, vocoders = r
        model, _spk = parse(voice)
        if model not in models:
            raise RuntimeError("this neural voice is not installed")
        vk = self.vocoder_for(vocoders, vocoder or _m.get("vocoder"))
        key = (model, vk)
        h = self.hosts.get(key)
        if h is None:
            for other in list(self.hosts):
                self.hosts.pop(other).close()            # one model in memory at a time
            exe = host_exe(self.module_dir)
            if not exe:
                raise RuntimeError("neural_host is missing")
            h = self.hosts[key] = Host(exe, self.base, models[model], vocoders[vk])
        return h

    MAX_PACE = 1.5          # the models stay clear up to about this; faster is done by WSOLA in neural_host
    BOOST = 2.3             # Rate boost, measured on Fasih's own voices (Aseel, Riad, Khaled Premium): 2.2 to 2.4x

    @classmethod
    def params(cls, rate, pitch, volume, boost=False):
        """NVDA's 0..100 -> (pace, tempo, pitch_mul, gain). The speed is that of Fasih's other voices at the same rate:
        measured, they take 1.95x as long at 0 and 0.52x at 100 as at 50 (2 ** ((rate - 50) / 50)), and Rate boost makes
        them 2.3x faster again; at 50 the models already speak at Fasih's pace. The model's own pace goes up to 1.5x (it
        slurs beyond), the rest is time-scaled by WSOLA, which keeps the pitch and the voice."""
        speed = 2.0 ** ((rate - 50) / 50.0)
        if boost:
            speed *= cls.BOOST
        pace = min(speed, cls.MAX_PACE)
        tempo = speed / pace
        pitch_mul = 2.0 ** ((pitch - 50) / 120.0)
        gain = (volume / 50.0) ** 1.5 if volume < 50 else 1.0 + (volume - 50) / 100.0
        return pace, tempo, pitch_mul, max(0.0, gain)

    def speak(self, voice, text, rate=50, pitch=50, volume=50, boost=False, cancel=None, vocoder=None):
        h = self.host(voice, vocoder)
        _model, spk = parse(voice)
        ids = token_ids(self.base, text)
        pace, tempo, pm, gain = self.params(rate, pitch, volume, boost)
        # 2.2: as loud as Fasih's other voices (about -19.5 LUFS after the output filter): these models come out 6 to
        # 10 dB louder, by speaker, so each catalogue entry carries its speakers' measured gains
        gains = self.host_entry(voice).get("gain_db") or KNOWN_GAINS.get(parse(voice)[0], [])
        gain *= 10.0 ** ((gains[spk] if spk < len(gains) else DEFAULT_GAIN_DB) / 20.0)
        for block in h.speak(ids, spk, pace, pm, 0.0, 0.025, gain, cancel, tempo):
            yield block

    def host_entry(self, voice):
        r = ready(self.base)
        return (r[1].get(parse(voice)[0]) if r else None) or {}

    def sample_rate(self, voice, vocoder=None):
        return self.host(voice, vocoder).rate

    def close(self):
        for h in self.hosts.values():
            h.close()
        self.hosts = {}
