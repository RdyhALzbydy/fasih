"""Measures Fasih's own voices, as NVDA hears them, for the Phonon voices to be matched to; writes
addon_src/synthDrivers/fasih/phonon_reference.json. With --check, measures Phonon voices through the same driver and
says how far each is from the reference instead.

usage: python3 tools/phonon_reference.py ADDON_FOLDER [--check PHONON_FOLDER VOICE_ID...]
  ADDON_FOLDER: a built add-on, unzipped (bash addon_src/build_release.sh ci build/Fasih-ci.nvda-addon)
  FASIH_TEST_RHVOICE_LIB: the Linux libRHVoice.so (bash unit/build_engine.sh); for --check also FASIH_PHONON_HOST
  (addon_src/phonon_host/phonon_host) and a Phonon folder with the Linux runtime (bin/libptts_ffi.so) and models

For each language Fasih has a voice of (Arabic: Aseel, English: Bdl, French: Elise), phonon.py's calibration text is
spoken by Fasih's driver at rate 50, pitch 50 and volume 50, through its text pipeline and output stage, and measured
with phonon.py's own measures (the same code the add-on runs on a Phonon voice): loudness, time spent speaking, and the
share of the sound in the three bands Phonon's tone filters work on."""
import os, sys, types, threading, importlib, tempfile, json, time, shutil, struct

HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(HERE)
ad = sys.argv[1]
rl = os.environ.get("FASIH_TEST_RHVOICE_LIB", os.path.join(REPO, "build", "rhvoice", "b", "src", "lib", "libRHVoice.so"))
check_mode = "--check" in sys.argv
tmp = tempfile.mkdtemp()
os.environ["FASIH_NVDA_CONFIG"] = os.path.join(tmp, "cfg"); os.environ["LOCALAPPDATA"] = tmp
sys.path.insert(0, os.path.join(ad, "sapi"))
import fasih_sapi_host as h                                            # noqa: E402
h.install_stand_ins()


class Point:
    def __init__(self): self.handlers = []
    def register(self, f): self.handlers.append(f)
    def unregister(self, f): self.handlers.remove(f)
    def notify(self, **kw):
        for f in list(self.handlers): f(**kw)


done = Point(); sys.modules["synthDriverHandler"].synthDoneSpeaking = done
pkg = types.ModuleType("synthDrivers"); pkg.__path__ = [os.path.join(ad, "synthDrivers")]; sys.modules["synthDrivers"] = pkg
fasih = importlib.import_module("synthDrivers.fasih"); fasih.getLibraryPaths = lambda: [rl]
fasih._apply_quality = lambda st, packs_only=False: fasih._fill_missing_packs(st)
convert = importlib.import_module("synthDrivers.fasih.convert")
phonon = importlib.import_module("synthDrivers.fasih.phonon")


class Writer:
    def __init__(self): self.data, self.rates = [], set()
    def write(self, b, rate): self.data.append(b); self.rates.add(rate)


t = convert.Target(); s = convert.new_synth(t)


def speak(text, voice, secondary="auto", rate=50, boost=False):
    w = Writer(); t.writer = w
    convert.configure(s, voice, secondary, rate, 50, 50, boost)
    ev = threading.Event(); f = lambda synth=None: ev.set(); done.register(f)
    s.speak([text]); ok = ev.wait(120); done.unregister(f); t.writer = None
    assert ok, "speech did not end"
    pcm = b"".join(w.data); n = len(pcm) // 2
    assert w.rates <= {24000}, w.rates
    return [v / 32768.0 for v in struct.unpack("<%dh" % n, pcm[:2 * n])]


def measure(x):
    return {"lufs": round(phonon.lufs(x), 2), "speaking_s": round(phonon.speaking_seconds(x), 2),
            "bands": [round(b, 2) for b in phonon.bands(x)]}


if not check_mode:
    ref = {}
    # per language: the average of Fasih's voices of that language (Arabic: Aseel and Riad), and their gender
    for lang, sec, names in (("ar", "auto", ("Aseel", "Riad")), ("en", "Bdl", ("Aseel",)), ("fr", "Elise", ("Aseel",))):
        ms = [measure(speak(phonon.CAL_TEXT[lang], v, sec)) for v in names]
        voice = "+".join(names) if lang == "ar" else sec
        info = open(os.path.join(ad, "synthDrivers", "fasih", "data", "voices", voice.split("+")[0], "voice.info"), encoding="utf-8").read()
        ref[lang] = {"voice": voice, "gender": "female" if "gender=female" in info else "male",
                     "lufs": round(sum(m["lufs"] for m in ms) / len(ms), 2),
                     "speaking_s": round(sum(m["speaking_s"] for m in ms) / len(ms), 2),
                     "bands": [round(sum(m["bands"][i] for m in ms) / len(ms), 2) for i in range(3)]}
        print(lang, ref[lang])
    with open(os.path.join(REPO, "addon_src", "synthDrivers", "fasih", "phonon_reference.json"), "w", encoding="utf-8") as f:
        json.dump(ref, f, ensure_ascii=False, indent=1)
        f.write("\n")
else:
    i = sys.argv.index("--check")
    s._phonon.base = sys.argv[i + 1]
    s._neural_seen = (0.0, [])
    for vid in sys.argv[i + 2:]:
        lang = next((l for v, _l, l in phonon.voices(s._phonon.base) if v == vid), None)
        cal = phonon.read_manifest(s._phonon.base)["cal"].get(vid)
        if lang == "ar":
            x = speak(phonon.CAL_TEXT["ar"], vid)
        else:
            x = speak(phonon.CAL_TEXT.get(lang, phonon.CAL_TEXT["en"]), "Aseel", vid)
        got, ref = measure(x), phonon.REFERENCE.get(lang) or phonon.REFERENCE["ar"]
        print("%s (%s) calibration %s\n   loudness %.1f LUFS (Fasih %.1f), speaking %.2f s (Fasih %.2f), bands %s (Fasih %s)" % (
            vid, lang, cal, got["lufs"], ref["lufs"], got["speaking_s"], ref["speaking_s"], got["bands"], ref["bands"]))
s.terminate()
shutil.rmtree(tmp, ignore_errors=True)
