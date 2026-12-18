"""Cadence Pulse voices in the driver (2.2), with the Linux builds of RHVoice and of Cadence Pulse.

Needs FASIH_TEST_RHVOICE_LIB, FASIH_TEST_ADDON (a built add-on folder), FASIH_TEST_CADENCE (the Cadence Pulse
repository's voices folder) and FASIH_CADENCE_LIB (its libcadence_pulse.so). Tariq and Layla are offered as Fasih's voice
and the English voices as secondary voices; Tariq reads Arabic with its Latin text read by Daniel or by Fasih's English
voice; an English Cadence Pulse voice is never taken as the main voice."""
import os, sys, types, threading, importlib, tempfile, time, shutil
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(HERE)
rl, ad, cs = os.environ.get("FASIH_TEST_RHVOICE_LIB"), os.environ.get("FASIH_TEST_ADDON"), os.environ.get("FASIH_TEST_CADENCE")
if not (rl and ad and cs and os.environ.get("FASIH_CADENCE_LIB")):
    print("skipped (FASIH_TEST_RHVOICE_LIB, FASIH_TEST_ADDON, FASIH_TEST_CADENCE or FASIH_CADENCE_LIB missing)"); sys.exit(0)
fails = 0
def check(name, ok, extra=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ("" if ok or not extra else "\n     " + str(extra))); fails += not ok
tmp = tempfile.mkdtemp(); cb = os.path.join(tmp, "cfg", "Fasih-config", "cadence")
for lang in ("ar", "en"):
    shutil.copytree(os.path.join(cs, lang), os.path.join(cb, lang))
open(os.path.join(cb, "cadence_pulse_x64.dll"), "wb").close()
sys.path.insert(0, os.path.join(REPO, "addon_src", "synthDrivers", "fasih"))
import cadence
cadence.write_manifest(cb, {"engine": cadence.manifest_entry(cadence.CATALOGUE[0]),
    "voices": {"ar": cadence.manifest_entry(cadence.CATALOGUE[1]), "en": cadence.manifest_entry(cadence.CATALOGUE[2])}})
os.environ["FASIH_NVDA_CONFIG"] = os.path.join(tmp, "cfg"); os.environ["LOCALAPPDATA"] = tmp
sys.path.insert(0, os.path.join(ad, "sapi"))
import fasih_sapi_host as h
h.install_stand_ins()
class Point:
    def __init__(self): self.handlers = []
    def register(self, f): self.handlers.append(f)
    def unregister(self, f): self.handlers.remove(f)
    def notify(self, **kw):
        for f in list(self.handlers): f(**kw)
done = Point(); sys.modules["synthDriverHandler"].synthDoneSpeaking = done
pkg = types.ModuleType("synthDrivers"); pkg.__path__ = [os.path.join(ad, "synthDrivers")]; sys.modules["synthDrivers"] = pkg
fasih = importlib.import_module("synthDrivers.fasih"); fasih.getLibraryPaths = lambda: [rl]; fasih._apply_quality = lambda st, packs_only=False: fasih._fill_missing_packs(st)   # 2.22: only the bundled voices' first files
convert = importlib.import_module("synthDrivers.fasih.convert")
t = convert.Target(); s = convert.new_synth(t)
check("the driver has the Cadence Pulse engine", s._cadence is not None)
s._cadence.base = cb
s.__dict__.pop("_neural_voices_cache", None)
voices = s._get_availableVoices()
check("Tariq and Layla are offered, tagged Cadence Pulse",
      "cadence:ar:0" in voices and "cadence:ar:1" in voices and "Cadence Pulse" in voices["cadence:ar:0"].displayName,
      list(voices))
check("the English voices are not offered as Fasih's voice", not any(v.startswith("cadence:en:") for v in voices))
sec = s._get_availableSecondaryvoices()
check("the English voices are offered as secondary voices", all("cadence:en:%d" % n in sec for n in range(4)), list(sec))
def speak(text, voice, secondary):
    """-> (finished, {sample rate: seconds of sound played at it})"""
    ev = threading.Event(); convert.configure(s, voice, secondary, 50, 50, 50)
    p = s._SynthDriver__player; heard = {}; cur = [None]
    o_rate, o_play = p.set_sample_rate, p.play
    def set_rate(r):
        cur[0] = r; return o_rate(r)
    def play(b, *a, **k):
        if any(b):
            heard[cur[0]] = heard.get(cur[0], 0) + len(b) / 2 / cur[0]
        return o_play(b, *a, **k)
    p.set_sample_rate, p.play = set_rate, play
    f = lambda synth=None: ev.set(); done.register(f); s.speak([text]); ok = ev.wait(60); done.unregister(f)
    p.set_sample_rate, p.play = o_rate, o_play
    return ok, {r: round(v, 2) for r, v in heard.items()}
speak("مرحبا.", "Aseel", "Bdl")          # the engine's own first warm-up words are not counted below
text = "ذهب الطالب إلى المدرسة في الساعة 7:30، وقال: Hello my friend."
ok, heard = speak(text, "cadence:ar:0", "cadence:en:0")
check("Tariq with Daniel: the whole sentence, all from Cadence Pulse (16 kHz): %s" % heard, ok and list(heard) == [16000] and heard[16000] > 3)
ok, heard = speak(text, "cadence:ar:1", "Bdl")
check("Layla with Fasih's English voice: both are heard: %s" % heard, ok and heard.get(16000, 0) > 2 and len(heard) == 2)
ok, heard = speak(text, "Aseel", "cadence:en:1")
check("Aseel with Claire: both are heard: %s" % heard, ok and 0.5 < heard.get(16000, 0) < 3 and len(heard) == 2)
s._set_voice("cadence:ar:0")
s._set_voice("cadence:en:0")
check("an English Cadence Pulse voice is not taken as the main voice", s._get_voice() == "cadence:ar:0")
os.remove(os.path.join(cb, "ar", "cadence_hnm_ar.bin"))       # removed while in use
time.sleep(3.2)
convert.configure(s, None, "Bdl", 50, 50, 50)
ok, heard = speak("ذهب الطالب إلى المدرسة.", "cadence:ar:0", "Bdl")
check("Tariq removed while in use: a Fasih voice reads instead: %s" % heard, ok and heard.get(24000, 0) > 1 and 16000 not in heard)
s.terminate()
shutil.rmtree(tmp, ignore_errors=True)
print("\n%d failure(s)" % fails)
if __name__ == "__main__":     # 2.23: pytest can import the file without it exiting
    sys.exit(1 if fails else 0)
