"""Cadence Pulse voices (2.2): optional downloads (Zakaria Belhadi's engine), run inside the driver through ctypes.

Always checked: with nothing (or only part) downloaded no Cadence Pulse voice is offered; the catalogue's files and sums;
the text fixes for the Arabic voices; NVDA's rate, pitch and volume -> the engine's.
With FASIH_TEST_CADENCE (a folder with the repository's voices/ar and voices/en) and FASIH_CADENCE_LIB (the Linux
libcadence_pulse.so of the same release): both Arabic and all English voices speak, at about Aseel's and Bdl's speed,
and a stop ends a long text within a moment."""
import os, re, shutil, sys, tempfile, threading, time, importlib.util

HERE = os.path.dirname(os.path.abspath(__file__))
DRV = os.path.join(os.path.dirname(HERE), "addon_src", "synthDrivers", "fasih")
fails = 0


def check(name, ok, extra=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ("" if ok or not extra else "\n     " + str(extra)))
    fails += not ok


spec = importlib.util.spec_from_file_location("fasih_cadence_test", os.path.join(DRV, "cadence.py"))
cm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cm)
tmp = tempfile.mkdtemp()

# ---------- the catalogue ----------
names = [e[1] for e in cm.CATALOGUE]
check("catalogue: engine, Arabic, English", names == ["engine", "ar", "en"], names)
check("every file is pinned to one commit and has a SHA-256",
      all(re.match("https://raw.githubusercontent.com/notex29/cadence-pulse-android-sdk/[0-9a-f]{40}/", u)
          and re.fullmatch("[0-9a-f]{64}", s) for e in cm.CATALOGUE for u, s, _d in e[3]))
check("the licence comes with the engine", any(d.startswith("LICENSE") for _u, _s, d in cm.CATALOGUE[0][3]))
check("Cadence Pulse's own Barq is not downloaded", not any("barq" in d.lower() for e in cm.CATALOGUE for _u, _s, d in e[3]))
check("every voice has its tuning", all("%s:%d" % (e[1], n) in cm.TUNING for e in cm.CATALOGUE[1:] for n, _a, _b in e[4]["voices"]))

# ---------- nothing offered until the engine and a language are here ----------
old_lib = os.environ.pop("FASIH_CADENCE_LIB", None)
base = os.path.join(tmp, "partial")
os.makedirs(os.path.join(base, "ar"))
check("no download: no voice", cm.voices(base) == [])
open(os.path.join(base, "ar", "cadence_hnm_ar.bin"), "wb").close()
m = cm.read_manifest(base)
m["voices"]["ar"] = cm.manifest_entry(cm.CATALOGUE[1])
cm.write_manifest(base, m)
check("Arabic voices without the engine: no voice", cm.voices(base) == [])
open(os.path.join(base, "cadence_pulse_x64.dll"), "wb").close()
m["engine"] = cm.manifest_entry(cm.CATALOGUE[0])
cm.write_manifest(base, m)
v = cm.voices(base)
check("engine and Arabic: Tariq and Layla", v == [("cadence:ar:0", "Tariq", "ar"), ("cadence:ar:1", "Layla", "ar")], v)
m["voices"]["en"] = cm.manifest_entry(cm.CATALOGUE[2])
cm.write_manifest(base, m)
check("English listed but its files missing: not offered", all(lang == "ar" for _i, _l, lang in cm.voices(base)))
check("the licence is not counted as a file the engine needs", "LICENSE-Cadence-Pulse.txt" not in m["engine"]["files"])
# 2.22: the library's file name is Fasih's own, never the manifest's; files changed after the download are refused
m["engine"]["library"] = os.path.join("..", "..", "elsewhere.dll")
cm.write_manifest(base, m)
check("a library path written in the manifest is not used", cm.library_path(base) == os.path.join(base, "cadence_pulse_x64.dll"))
check("an empty (changed) engine file is refused before it is loaded", not cm.check_files(base, "engine", "engine"))
with open(os.path.join(base, "ar", "cadence_hnm_ar.bin"), "wb") as f:
    f.write(b"Arabic voice")
import hashlib as _hl
_ar = cm.CATALOGUE[1]
cm.CATALOGUE[1] = (_ar[0], _ar[1], _ar[2], [(_ar[3][0][0], _hl.sha256(b"Arabic voice").hexdigest(), _ar[3][0][2])], _ar[4])
check("a voice file as downloaded is accepted", cm.check_files(base, "voices", "ar"))
with open(os.path.join(base, "ar", "cadence_hnm_ar.bin"), "wb") as f:
    f.write(b"Arabic voicf")
check("the same file changed afterwards is refused", not cm.check_files(base, "voices", "ar"))
cm.CATALOGUE[1] = _ar
if old_lib:
    os.environ["FASIH_CADENCE_LIB"] = old_lib

# ---------- text fixes for the Arabic voices (they read every letter written) ----------
cases = [
    ("ذَهَبُوا إِلَى البَيْتِ.", "ذَهَبُو"),           # silent alif after waw al-jama'a
    ("رَأَيْتُ كِتَاباً جَمِيلاً.", "كِتَابً "),       # -an inside: no alif
    ("رَأَيْتُ كِتَاباً.", "كِتَابَا."),               # -an at a pause: -ā
    ("ٱلْبَيْتُ كَبِيرٌ.", "أَلْبَيْتُ"),             # wasl at the start of speech
    ("فِي ٱلْبَيْتِ.", "فِي الْبَيْتِ"),               # wasl inside: plain alif
    ("ذَهَبَ إِلَى مُسْتَشْفًى قَرِيبٍ.", "مُسْتَشْفً "),
    ("شَد\u064e\u0651", "د\u0651\u064e"),                # shadda before its vowel
]
for src, want in cases:
    got = cm.fix_text(src)
    check("text fix: %s" % src, want in got, got)

# ---------- NVDA's settings -> the engine's ----------
r50, p50, v50 = cm.Engine.params("cadence:ar:0", 50, 50, 50)
check("rate 50: Aseel's speed", abs(r50 - cm.TUNING["ar:0"][0]) < 1e-9, r50)
check("pitch 50: the voice's own", abs(p50 - 1.0) < 1e-9)
check("volume 50: the measured level", abs(v50 - 10 ** (cm.TUNING["ar:0"][1] / 20)) < 1e-9, v50)
r100b = cm.Engine.params("cadence:ar:0", 100, 100, 100, boost=True)
check("fastest with Rate boost: kept within the engine's range", r100b[0] == cm.Engine.MAX_RATE and r100b[1] <= 2.0 and r100b[2] <= 2.0, r100b)
# volume: the curve of Fasih's RHVoice voices, the same as neural.volume_gain (cadence.py keeps its own copy of the line,
# being loaded on its own; this keeps the two in step). RHVoice's voices are not silent at volume 0 (-12 dB), so neither
# is a Cadence Pulse voice.
_ns = importlib.util.spec_from_file_location("fasih_neural_for_cadence_test", os.path.join(DRV, "neural.py"))
_neural = importlib.util.module_from_spec(_ns)
_ns.loader.exec_module(_neural)
_lvl = 10 ** (cm.TUNING["en:1"][1] / 20)
check("volume: the same curve as neural.volume_gain, at every volume",
      all(abs(cm.Engine.params("cadence:en:1", 50, 50, v)[2] - min(2.0, _neural.volume_gain(v) * _lvl)) < 1e-9
          for v in range(101)))
check("volume 0: a quarter of volume 50, as the RHVoice voices",
      abs(cm.Engine.params("cadence:en:1", 50, 50, 0)[2] - 0.25 * _lvl) < 1e-9)

# ---------- speaking (with the Linux build of the engine) ----------
src = os.environ.get("FASIH_TEST_CADENCE")
if src and os.environ.get("FASIH_CADENCE_LIB"):
    base = os.path.join(tmp, "full")
    for lang in ("ar", "en"):
        shutil.copytree(os.path.join(src, lang), os.path.join(base, lang))
    open(os.path.join(base, "cadence_pulse_x64.dll"), "wb").close()
    cm.write_manifest(base, {"engine": cm.manifest_entry(cm.CATALOGUE[0]),
                             "voices": {"ar": cm.manifest_entry(cm.CATALOGUE[1]), "en": cm.manifest_entry(cm.CATALOGUE[2])}})
    eng = cm.Engine(None, base)
    texts = {"ar": "ذَهَبَ سَامِرٌ إِلَى السُّوقِ القَدِيمِ، وَاشْتَرَى خُبْزاً سَاخِناً.",
             "en": "Samer went to the old market and bought some warm bread."}
    for voice, _label, lang in cm.voices(base):
        pcm = b"".join(eng.speak(voice, texts[lang]))
        secs = len(pcm) / 2 / cm.SAMPLE_RATE
        check("%s speaks (%.1f s)" % (voice, secs), 2.0 < secs < 7.0, secs)
    fast = len(b"".join(eng.speak("cadence:ar:0", texts["ar"], rate=100))) / len(b"".join(eng.speak("cadence:ar:0", texts["ar"])))
    check("rate 100 is about twice as fast as 50", 0.4 < fast < 0.6, fast)
    cancel = threading.Event()
    got = []
    t0 = time.time()
    for k, block in enumerate(eng.speak("cadence:ar:1", texts["ar"] * 40, cancel=cancel)):
        got.append(block)
        if k == 2:
            cancel.set()
    check("a stop ends a long text within a moment", time.time() - t0 < 2.0 and len(b"".join(got)) < 16000 * 2 * 20)
    pcm = b"".join(eng.speak("cadence:ar:0", texts["ar"]))
    check("it speaks again after a stop", len(pcm) > 16000 * 2)
    eng.close()
    check("closed: the library is let go", eng.lib is None or eng.lib.L is None)
else:
    print("skip speaking: set FASIH_TEST_CADENCE and FASIH_CADENCE_LIB")

shutil.rmtree(tmp, ignore_errors=True)
print("%d failure(s)" % fails)
if __name__ == "__main__":     # 2.23: pytest can import the file without it exiting
    sys.exit(1 if fails else 0)
