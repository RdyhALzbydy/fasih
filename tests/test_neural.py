"""Neural voices (2.2): optional downloads run by neural_host, never inside NVDA.

Always checked: with nothing (or only part) downloaded no neural voice is offered; text pieces and token ids.
With FASIH_TEST_NEURAL (a neural folder laid out as the downloader leaves it, with a Linux libonnxruntime.so),
FASIH_NEURAL_HOST (addon_src/neural_host/neural_host), FASIH_TEST_RHVOICE_LIB and FASIH_TEST_ADDON: the driver lists
the neural voices tagged "neural", one speaks Arabic with its Latin text read by Fasih's English voice, a stop ends
it, and a compact voice never starts the neural host."""
import json, os, shutil, sys, tempfile, threading, time, types, importlib, importlib.util

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
DRV = os.path.join(REPO, "addon_src", "synthDrivers", "fasih")
fails = 0


def check(name, ok, extra=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ("" if ok or not extra else "\n     " + str(extra)))
    fails += not ok


spec = importlib.util.spec_from_file_location("fasih_neural_test", os.path.join(DRV, "neural.py"))
neural = importlib.util.module_from_spec(spec)
spec.loader.exec_module(neural)
tmp = tempfile.mkdtemp()

# ---------- nothing neural until everything needed is downloaded ----------
base = os.path.join(tmp, "empty")
check("no download: no neural voice", neural.voices(base) == [] and neural.ready(base) is None)
os.makedirs(os.path.join(base, "text"))
os.makedirs(os.path.join(base, "models"))
for f in ("onnxruntime.dll", "text/__init__.py", "models/m.onnx"):
    open(os.path.join(base, f), "wb").close()
neural.write_manifest(base, {"runtime": {"files": ["onnxruntime.dll", "text/__init__.py"], "library": "onnxruntime.dll"},
                             "models": {"m": {"files": ["models/m.onnx"], "speaker_count": 2}}, "vocoders": {}})
check("runtime and a model but no vocoder: still no neural voice", neural.voices(base) == [])
neural.write_manifest(base, {"runtime": {"files": ["onnxruntime.dll", "text/__init__.py"], "library": "onnxruntime.dll"},
                             "models": {"m": {"files": ["models/m.onnx"], "speaker_count": 2, "short": "M"}},
                             "vocoders": {"v": {"files": ["vocoders/v.onnx"]}}})
check("a vocoder in the list but not on disk: no neural voice", neural.voices(base) == [])
check("only ids that start with neural: are neural", neural.is_neural("neural:m:1") and not neural.is_neural("Riad")
      and not neural.is_neural("Neural Riad") and neural.parse("neural:mixer128:3") == ("mixer128", 3))
p = neural.Engine.params(50, 50, 50)
check("rate, pitch and volume at 50 leave the model as it is: %s" % (p,), p == (1.0, 1.0, 1.0, 1.0))
p = neural.Engine.params(100, 50, 50, True)
check("Rate boost at 100: the model at most 1.5x, the rest by WSOLA: %s" % (p,), p[0] == 1.5 and abs(p[0] * p[1] - 4.6) < 0.01)

for src, want in (("بِٱللَّهِ", "بِللَّاهِ"), ("وَٱللَّهِ", "وَللَّاهِ"), ("لِلَّهِ", "لِلَّاهِ"), ("ٱللَّهُ أَكْبَرُ", "أَللَّاهُ أَكْبَرُ"),
                  ("سُبْحَانَ ٱللَّهِ", "سُبْحَانَ اللَّاهِ"), ("ذَهَبُوا.", "ذَهَبُو."), ("اذْهَبْ", "إِذْهَبْ"),
                  ("قَالَ، ٱلْوَلَدُ", "قَالَ، أَلْوَلَدُ"), ("مُسْتَشْفًى", "مُسْتَشْفَى"), ("اللهو", "أَللهو"),
                  ("رَأَيْتُ مُسْتَشْفًى كَبِيرًا", "رَأَيْتُ مُسْتَشْفً كَبِيرَا"), ("وَٱلرَّحْمَٰنُ", "وَالرَّحْمَانُ"),
                  ("قَالَ هَذَا ٱلرَّجُلُ", "قَالَ هَاذَا الرَّجُلُ"), ("وَلِذَلِكَ نَجَحْنَا", "وَلِذَالِكَ نَجَحْنَا"),
                  ("وَلَكِنَّهُ", "وَلَاكِنَّهُ"), ("جَاءَ عَمْرٌو", "جَاءَ عَمْر"), ("عَمْرٌو جَاءَ", "عَمْرٌ جَاءَ"), ("أُولَئِكَ هُمْ", "أُلَائِكَ هُمْ"),
                  ("ذَهَبْنَا إِلَى ٱلسُّوقِ", "ذَهَبْنَا إِلَى السُّوقِ")):
    got = neural.fix_text(src)
    nfc = lambda x: __import__("unicodedata").normalize("NFC", x)
    check("front end fix: %s -> %s" % (src, want), nfc(got) == nfc(want), got)
t = neural._long_final_naa("l a n aa _+_ m u E a l _dbl_ i m _+_ < i n _dbl_ a n aa . _+_ _eos_".split())
check("-nā inside a sentence and a long a at a pause are lengthened: %s" % " ".join(t),
      " ".join(t) == "l a n aa aa _+_ m u E a l _dbl_ i m _+_ < i n _dbl_ a n aa aa . _+_ _eos_")
nb = os.environ.get("FASIH_TEST_NEURAL")
if nb:
    ids = neural.token_ids(nb, "مَرحَبًا بِكُم")
    check("token ids for diacritized Arabic (%d)" % len(ids), len(ids) > 8)
    check("text with no Arabic gives no ids", neural.token_ids(nb, "Hello 123") == [])
    fe = neural.front_end(nb)
    check("نَشَرَتْ is not read from the irregular-word table (it was English \"nit\")",
          " ".join(fe.symbols[i] for i in neural.token_ids(nb, "نَشَرَتْ")).startswith("n a $ a r a t"))
    sym = lambda t: " ".join(fe.symbols[i] for i in neural.token_ids(nb, t))
    check("كَانَ and وَاحِدٌ keep their long a; وَٱسْتَمَعَ does not get one: " + sym("كَانَ وَاحِدٌ وَاسْتَمَعَ"),
          sym("كَانَ وَاحِدٌ وَاسْتَمَعَ").startswith("k aa n a _+_ w aa H i d u n _+_ w a s t"))

rl, ad = os.environ.get("FASIH_TEST_RHVOICE_LIB"), os.environ.get("FASIH_TEST_ADDON")
if nb and rl and ad and os.environ.get("FASIH_NEURAL_HOST"):
    cfg = os.path.join(tmp, "cfg")
    os.makedirs(os.path.join(cfg, "Fasih-config"))
    os.symlink(nb, os.path.join(cfg, "Fasih-config", "neural"))
    sys.path.insert(0, os.path.join(ad, "sapi"))
    os.environ["FASIH_NVDA_CONFIG"] = cfg
    os.environ["LOCALAPPDATA"] = tmp
    import fasih_sapi_host as h
    h.install_stand_ins()

    class Point:
        def __init__(self): self.handlers = []
        def register(self, f): self.handlers.append(f)
        def unregister(self, f): self.handlers.remove(f)
        def notify(self, **kw):
            for f in list(self.handlers): f(**kw)
    done = Point()
    sys.modules["synthDriverHandler"].synthDoneSpeaking = done
    synth_pkg = types.ModuleType("synthDrivers"); synth_pkg.__path__ = [os.path.join(ad, "synthDrivers")]
    sys.modules["synthDrivers"] = synth_pkg
    fasih = importlib.import_module("synthDrivers.fasih")
    fasih.getLibraryPaths = lambda: [rl]
    fasih._apply_quality = lambda st, packs_only=False: None
    convert = importlib.import_module("synthDrivers.fasih.convert")
    t = convert.Target()
    s = convert.new_synth(t)
    vs = s._get_availableVoices()
    nv = [v for v in vs if v.startswith("neural:")]
    check("the driver lists the neural voices: %s" % nv[:4], len(nv) >= 4)
    en = [v for v in s._get_availableSecondaryvoices() if v.startswith("neural:")]
    check("English neural voices are secondary voices, not main ones: %s" % en,
          all(neural.voices(nb) and v not in vs for v in en) and (not os.path.isfile(os.path.join(nb, "models", "en-mixer128.json")) or en))
    check("each neural voice is tagged neural, and no other voice is",
          all(vs[v].displayName.endswith(", neural") for v in nv)
          and not any("neural" in vs[v].displayName for v in vs if v not in nv), [vs[v].displayName for v in vs])
    q = s._SynthDriver__tts_queue

    def speak(voice, text, rate=50):
        ev = threading.Event()
        convert.configure(s, voice, "auto", rate, 50, 50, boost=False)
        player = s._SynthDriver__player
        rates = []
        orig = player.set_sample_rate
        player.set_sample_rate = lambda r: (rates.append(r), orig(r))
        f = lambda synth=None: ev.set()
        done.register(f)
        s.speak([text])
        ev.wait(60)
        done.unregister(f)
        player.set_sample_rate = orig
        return rates

    compact = [v for v in vs if not v.startswith("neural:")][0]
    speak(compact, "ذهب الطالب إلى المدرسة.")
    check("a compact voice never starts the neural host", s._neural.hosts == {})
    rates = speak(nv[0], "ذهب الطالب إلى المدرسة، وقال: Hello my friend.")
    check("a neural voice speaks Arabic at its vocoder's rate and its Latin text with the English voice: %s" % rates,
          22050 in rates and any(r != 22050 for r in rates))
    check("the neural host stays loaded for the next sentence", len(s._neural.hosts) == 1)
    s.terminate()
else:
    print("skip the driver part (FASIH_TEST_NEURAL, FASIH_NEURAL_HOST, FASIH_TEST_RHVOICE_LIB or FASIH_TEST_ADDON missing)")

shutil.rmtree(tmp, ignore_errors=True)
print("\n%d failure(s)" % fails)
sys.exit(1 if fails else 0)
