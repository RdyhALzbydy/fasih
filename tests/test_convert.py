"""Convert text to audio (2.2): reading books and documents, the audio files, and a whole conversion through the
Fasih driver. The encoders need build/audio/libfasih_audio.so (addon_src/audio/src/build.sh); the conversion needs a
Linux build of RHVoice (FASIH_TEST_RHVOICE_LIB) and an unpacked add-on (FASIH_TEST_ADDON); the files are checked with
ffprobe/ffmpeg when they are installed. Each part is skipped when what it needs is missing."""
import array, json, math, os, shutil, subprocess, sys, tempfile, threading, types, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
DRV = os.path.join(REPO, "addon_src", "synthDrivers", "fasih")
fails = 0


def check(name, ok, extra=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ("" if ok or not extra else "\n     " + str(extra)))
    fails += not ok


pkg = types.ModuleType("fasihconv"); pkg.__path__ = [DRV]; sys.modules["fasihconv"] = pkg
import importlib
book_text = importlib.import_module("fasihconv.book_text")
audio_out = importlib.import_module("fasihconv.audio_out")
tmp = tempfile.mkdtemp()

# ---------- books and documents ----------
def make(name, files):
    p = os.path.join(tmp, name)
    with zipfile.ZipFile(p, "w") as z:
        for k, v in files.items():
            z.writestr(k, v)
    return p

docx = make("a.docx", {"word/document.xml": '<w:document><w:body><w:p><w:r><w:t>الفصل الأول</w:t></w:r></w:p><w:p><w:r><w:t>قال </w:t></w:r>'
                       '<w:del><w:r><w:delText>محذوف</w:delText></w:r></w:del><w:r><w:t>المعلم &amp; الطالب</w:t></w:r></w:p></w:body></w:document>'})
check("docx: paragraphs, entities, deleted text left out", book_text.read(docx) == "الفصل الأول\nقال المعلم & الطالب", book_text.read(docx))
# Word's fields (a table of contents, page numbers, links) keep their codes in w:instrText: only their result is text
fld = lambda code, result: ('<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> %s </w:instrText></w:r>'
                            '<w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>%s</w:t></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r>' % (code, result))
docx = make("toc.docx", {"word/document.xml": '<w:document><w:body><w:p><w:hyperlink w:anchor="_Toc1"><w:r><w:t>الفصل الأول</w:t></w:r>'
                         '<w:r><w:tab/></w:r>' + fld('PAGEREF _Toc1 \\h', '3') + '</w:hyperlink></w:p><w:p><w:r><w:t>صفحة </w:t></w:r>'
                         + fld('PAGE', '7') + '<w:del><w:r><w:delInstrText> HYPERLINK "x" </w:delInstrText></w:r></w:del></w:p></w:body></w:document>'})
check("docx: field codes (table of contents, page numbers) are not read", book_text.read(docx) == "الفصل الأول\t3\nصفحة 7", repr(book_text.read(docx)))
odt = make("a.odt", {"content.xml": '<office:text><text:h>عنوان</text:h><text:p>نص<text:tab/>بعد</text:p></office:text>'})
check("odt", book_text.read(odt) == "عنوان\nنص\tبعد", repr(book_text.read(odt)))
epub = make("a.epub", {"META-INF/container.xml": '<container><rootfiles><rootfile full-path="OEBPS/c.opf"/></rootfiles></container>',
                       "OEBPS/c.opf": '<package><manifest><item id="b" href="two.xhtml"/><item id="a" href="text/one.xhtml"/></manifest>'
                                      '<spine><itemref idref="a"/><itemref idref="b"/></spine></package>',
                       "OEBPS/text/one.xhtml": "<html><head><title>x</title><style>p{}</style></head><body><h1>الأول</h1><p>نص أول</p></body></html>",
                       "OEBPS/two.xhtml": "<html><body><p>Second <b>part</b></p><script>bad()</script></body></html>"})
t = book_text.read(epub)
check("epub: in spine order, no head, style or script", t.split() == ["الأول", "نص", "أول", "Second", "part"], t)
rtf = os.path.join(tmp, "a.rtf")
open(rtf, "wb").write(rb"{\rtf1\ansi\ansicpg1256{\fonttbl{\f0 Arial;}}{\*\generator x;}\f0 " + b"".join(b"\\u%d?" % c for c in (1605, 1585, 1581, 1576, 1575)) + rb" \'c8\'c7\par Hello\tab there\par}")
t = book_text.read(rtf)
check("rtf: unicode, code page 1256, paragraphs, tables skipped", t == "مرحبا با\nHello\tthere", repr(t))
md = os.path.join(tmp, "a.md")
open(md, "w", encoding="utf-8").write("# العنوان\n\nنص **مهم** و[رابط](http://x) ![صورة](i.png)\n")
check("markdown: marks left out", book_text.read(md) == "العنوان\n\nنص مهم ورابط", repr(book_text.read(md)))
txt = os.path.join(tmp, "a.txt")
open(txt, "wb").write("نص بترميز ويندوز".encode("cp1256"))
check("txt in Windows Arabic", book_text.read(txt) == "نص بترميز ويندوز")
open(txt, "wb").write("نص".encode("utf-16"))
check("txt in UTF-16", book_text.read(txt) == "نص")
p = book_text.pieces("جملة أولى. جملة ثانية!\n\nفقرة " + "طويلة جدا، " * 120)
check("pieces: paragraph ends marked, long sentences cut, nothing lost",
      p[0] == ("جملة أولى. جملة ثانية!", True) and all(len(x) <= 610 for x, _e in p) and p[-1][1]
      and "".join(x for x, _e in p).replace(" ", "") == ("جملة أولى. جملة ثانية!" + "فقرة " + "طويلة جدا، " * 120).replace(" ", ""))

# ---------- audio files ----------
def probe(path):
    if not shutil.which("ffprobe"):
        return None
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,sample_rate:format=duration", "-of", "json", path],
                       capture_output=True, text=True)
    try:
        d = json.loads(r.stdout)
        return d["streams"][0]["codec_name"], int(d["streams"][0]["sample_rate"]), float(d["format"]["duration"])
    except Exception:
        return ("error", 0, 0.0)


def decoded(path):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "s16le", "-ac", "1", "-"], capture_output=True)
    return r.returncode == 0 and not r.stderr, r.stderr.decode()[:200]


tone = array.array("h", (int(8000 * math.sin(2 * math.pi * 220 * i / 24000)) for i in range(24000 * 3))).tobytes()
lib = os.path.join(REPO, "build", "audio", "libfasih_audio.so")
os.environ.setdefault("FASIH_AUDIO_LIB", lib)
for fmt, codec in (("wav", "pcm_s16le"), ("mp3", "mp3"), ("opus", "opus")):
    if fmt != "wav" and not os.path.isfile(os.environ["FASIH_AUDIO_LIB"]):
        print("skip %s (no libfasih_audio.so)" % fmt)
        continue
    out = os.path.join(tmp, "t." + fmt)
    w = audio_out.open_writer(fmt, out, None, "Fasih test")
    for k in range(0, len(tone), 4410):            # pieces of odd sizes, as the driver gives them
        w.write(tone[k:k + 4410], 24000)
    w.silence(500)
    w.write(tone[:16000 * 2], 16000)               # a voice at another rate: converted
    w.close()
    pr = probe(out)
    if pr is None:
        check("%s written" % fmt, os.path.getsize(out) > 1000)
        continue
    want = 3.0 + 0.5 + 1.0
    check("%s: %s, 24 kHz, %.2f s (want %.2f)" % (fmt, pr[0], pr[2], want), pr[0] == codec and pr[1] in (24000, 48000) and abs(pr[2] - want) < 0.1, pr)
    ok, err = decoded(out)
    check("%s decodes without errors" % fmt, ok, err)

# ---------- 2.22: the pauses between sentences and paragraphs ----------
convert_mod = importlib.import_module("fasihconv.convert")
RATE = 24000
voiced = array.array("h", [3000, -3000] * (RATE // 10)).tobytes()            # 0.2 s of sound
tail = bytes(2 * (RATE * 150 // 1000))                                       # the voice's own 150 ms of silence
quiet_tail = array.array("h", [40, -40] * (RATE * 75 // 1000)).tobytes()    # a near-silent end counts as silence
trimmed = convert_mod.trim_tail([(RATE, voiced + quiet_tail + tail)])
check("trim_tail keeps the sound and 20 ms of the silence after it", sum(len(d) for _r, d in trimmed) == len(voiced) + 2 * RATE * 20 // 1000,
      sum(len(d) for _r, d in trimmed))
check("trim_tail drops a chunk of silence alone", len(convert_mod.trim_tail([(RATE, voiced), (RATE, tail)])) == 1)
check("trim_tail leaves silence-only speech empty", convert_mod.trim_tail([(RATE, tail)]) == [])
split = lambda t: [x for x in t.replace(". ", ".|").split("|")]
check("by_sentence: each sentence alone, the paragraph end on the last",
      convert_mod.by_sentence([("أ. ب. ج.", True), ("د.", False)], split) == [("أ.", False), ("ب.", False), ("ج.", True), ("د.", False)])


class FakeSynth:
    """Speaks each text as 0.2 s of sound and 150 ms of silence, as the voices end a sentence."""
    def __init__(self, target, point):
        self.target, self.point, self.said = target, point, []

    def speak(self, seq):
        self.said.append(seq[0])
        def go():
            self.target.writer.write(voiced, RATE)
            self.target.writer.write(tail, RATE)
            self.point.notify(synth=self)
        threading.Thread(target=go, daemon=True).start()

    def cancel(self):
        pass


class FakePoint:
    def __init__(self): self.handlers = []
    def register(self, f): self.handlers.append(f)
    def unregister(self, f): self.handlers.remove(f)
    def notify(self, **kw):
        for f in list(self.handlers): f(**kw)


class MemWriter:
    def __init__(self): self.rate, self.samples, self.data = RATE, 0, bytearray()
    def write(self, data, rate): self.data += data; self.samples += len(data) // 2
    def silence(self, ms): self.write(bytes(2 * (RATE * ms // 1000)), RATE)


def fake_run(**kw):
    pt = FakePoint()
    pairs = []
    for _k in range(2):
        t_ = convert_mod.Target()
        pairs.append((FakeSynth(t_, pt), t_))
    w = MemWriter()
    secs = convert_mod.run(pairs, "أ. ب. ج.\n\nد. هـ.", w, pt, **kw)
    return secs, sorted(x for s_, _t in pairs for x in s_.said)


def ms(x):
    return round(x * 1000)
own, said_own = fake_run(sentence_pause=None, paragraph_pause=None)
check("the voice's own pauses: a paragraph is spoken in one piece and nothing is added (%d ms)" % ms(own),
      said_own == sorted(["أ. ب. ج.", "د. هـ."]) and ms(own) == 2 * 350)
default, _s = fake_run()
check("by default a paragraph ends with 600 ms of silence in place of the voice's own (%d ms)" % ms(default),
      ms(default) == 2 * (220 + 600))
one, said_one = fake_run(sentence_pause=1000, paragraph_pause=2000)
check("a pause between sentences: each sentence alone, 1 s after each and 2 s after each paragraph (%d ms)" % ms(one),
      said_one == sorted(["أ.", "ب.", "ج.", "د.", "هـ."]) and ms(one) == 5 * 220 + 3 * 1000 + 2 * 2000)
short, _s = fake_run(sentence_pause=100, paragraph_pause=100)
check("100 ms after every sentence and paragraph: the voice's own 150 ms of silence is replaced (%d ms)" % ms(short),
      ms(short) == 5 * 220 + 5 * 100)

# 3.0: pauses follow a faster speech; a sentence the voice cannot say is left out; a stopped conversion resumes
fast, _s = fake_run(sentence_pause=1000, paragraph_pause=2000, speed=2.0)
check("at twice the speed the chosen pauses are halved (%d ms)" % ms(fast), ms(fast) == 5 * 220 + 3 * 500 + 2 * 1000)


class BadSynth(FakeSynth):
    def speak(self, seq):
        if seq[0] == "ب.":
            raise RuntimeError("cannot say it")
        FakeSynth.speak(self, seq)


def run_with(cls, **kw):
    pt = FakePoint(); pairs = []
    for _k in range(2):
        t_ = convert_mod.Target(); pairs.append((cls(t_, pt), t_))
    w = MemWriter()
    secs = convert_mod.run(pairs, "أ. ب. ج.\n\nد. هـ.", w, pt, sentence_pause=100, paragraph_pause=100, **kw)
    return secs, w, pairs
sk = []
secs, _w, _p = run_with(BadSynth, skipped=sk)
check("a sentence that cannot be said is tried again, then left out with half a second of silence (%d ms)" % ms(secs),
      sk == [(2, "ب.")] and ms(secs) == 4 * 320 + 500)
jdir = tempfile.mkdtemp()
jp = os.path.join(jdir, "j.bin")
whole_secs, whole_w, _p = run_with(FakeSynth, journal=convert_mod.Journal(jp))
check("every piece is kept for a resume", convert_mod.Journal(jp).done() == 5)
with open(jp, "r+b") as f:                     # a crash in the middle of the fourth piece
    f.truncate(convert_mod.Journal(jp).size_kept() - 10)
check("a piece cut short is not counted", convert_mod.Journal(jp).done() == 4)
secs2, w2, pairs2 = run_with(FakeSynth, journal=convert_mod.Journal(jp))
said2 = [x for s_, _t in pairs2 for x in s_.said]
check("a resumed conversion speaks only what is left and gives the same sound",
      sorted(said2) == sorted(["هـ."]) and bytes(w2.data) == bytes(whole_w.data), said2)
check("resume key: same text and settings, same key", convert_mod.resume_key("a", {"r": 1}) == convert_mod.resume_key("a", {"r": 1})
      != convert_mod.resume_key("a", {"r": 2}))
check("a Phonon voice converts with fewer copies", convert_mod.workers_wanted("phonon:ar:Bilal") <= max(1, (os.cpu_count() or 2) // 4))

# ---------- a whole conversion through the driver ----------
rl, ad = os.environ.get("FASIH_TEST_RHVOICE_LIB"), os.environ.get("FASIH_TEST_ADDON")
if rl and ad and os.path.isfile(os.environ["FASIH_AUDIO_LIB"]):
    sys.path.insert(0, os.path.join(ad, "sapi"))
    os.environ["FASIH_NVDA_CONFIG"] = tmp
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
    fasih._apply_quality = lambda st, packs_only=False: fasih._fill_missing_packs(st)   # 2.22: only the bundled voices' first files
    convert = importlib.import_module("synthDrivers.fasih.convert")
    pairs = []
    for _k in range(2):
        t_ = convert.Target()
        pairs.append((convert.new_synth(t_), t_))
    s = pairs[0][0]
    voices = list(s._get_availableVoices())
    check("the converter's voices start and list voices: %s" % voices[:4], bool(voices))
    others = [v for v in s._get_availableSecondaryvoices() if v != "auto" and not v.startswith("neural:")]
    s._set_voice(voices[0])
    for v in others:
        s._set_voice(v)
    check("a voice for other languages (%s) never becomes the voice Arabic is read with" % ", ".join(others),
          bool(others) and s._get_voice() == voices[0] and s._get_language().startswith("ar"), (s._get_voice(), s._get_language()))
    for s_, _t in pairs:
        convert.configure(s_, voices[0], "auto", 60, 50, 80, boost=False)
    text = ("الفصل الأول\n\nذهب الطالب إلى المدرسة صباحا وقرأ 3 كتب. ثم عاد إلى البيت.\n\n"
            "وفي المساء كتب رسالة إلى صديقه، وقال: Hello, my friend!\n\n") * 3
    lengths = {}
    for fmt in ("mp3", "opus", "wav"):
        out = os.path.join(tmp, "book." + fmt)
        w = audio_out.open_writer(fmt, out, None, "book")
        seen = []
        secs = convert.run(pairs if fmt != "wav" else pairs[:1], text, w, done, progress=lambda d, n: seen.append((d, n)))
        w.close()
        lengths[fmt] = secs
        pr = probe(out)
        check("%s book: %.1f s of speech, progress to the end %s" % (fmt, secs, seen[-1:]), secs > 15 and seen[-1][0] == seen[-1][1])
        if pr:
            check("%s book file: %s, %.1f s" % (fmt, pr[0], pr[2]), abs(pr[2] - secs) < 0.2 and decoded(out)[0], pr)
    check("two voices at once give the same speech as one: %s" % lengths, abs(lengths["mp3"] - lengths["wav"]) < 0.01)
    def longest_silences(path, n):
        import wave
        with wave.open(path) as f:
            r, a = f.getframerate(), array.array("h", f.readframes(f.getnframes()))
        runs, cur = [], 0
        for x in a:
            if -96 <= x <= 96:
                cur += 1
            else:
                if cur:
                    runs.append(cur * 1000 // r)
                cur = 0
        return sorted(runs, reverse=True)[:n]
    w = audio_out.open_writer("wav", os.path.join(tmp, "own.wav"))
    own_secs = convert.run(pairs, text, w, done, sentence_pause=None, paragraph_pause=None)
    w.close()
    # two paragraphs of two sentences each, every sentence long enough to be its own utterance when NVDA reads it
    two = ("ذهب الطالب إلى المدرسة صباحا وقرأ ثلاثة كتب. ثم عاد إلى البيت بعد الظهر وتناول الغداء.\n\n"
           "وفي المساء كتب رسالة طويلة إلى صديقه. وقبل أن ينام راجع دروس الغد كلها.")
    split = convert._splitter(pairs)
    check("pauses between sentences cut the text where the voice does, so the diacritizer gets the same sentences",
          split is fasih._sentences and [p for p, _e in convert.by_sentence(audio_out and book_text.pieces(two), split)]
          == [x.strip() for para in two.split("\n\n") for x in fasih._sentences(para)])
    w = audio_out.open_writer("wav", os.path.join(tmp, "paused.wav"))
    paused_secs = convert.run(pairs, two, w, done, sentence_pause=1500, paragraph_pause=3000)
    w.close()
    gaps = longest_silences(os.path.join(tmp, "paused.wav"), 4)
    check("the voice's own pauses make the book shorter than the default: %.1f s against %.1f s" % (own_secs, lengths["wav"]),
          own_secs < lengths["wav"])
    check("1.5 s between sentences and 3 s between paragraphs: longest silences %s ms" % gaps,
          sum(1 for g in gaps if 2995 <= g <= 3040) == 1 and sum(1 for g in gaps if 1495 <= g <= 1540) == 2)
    for s_, _t in pairs:
        convert.configure(s_, voices[0], "auto", 60, 50, 80, boost=True)
    w = audio_out.open_writer("wav", os.path.join(tmp, "fast.wav"))
    fast = convert.run(pairs, text, w, done)
    w.close()
    check("rate boost makes it faster: %.1f s against %.1f s" % (fast, lengths["wav"]), fast < lengths["wav"] * 0.8)
    cancel = threading.Event()
    w = audio_out.open_writer("wav", os.path.join(tmp, "stop.wav"))
    try:
        convert.run(pairs, text * 5, w, done, progress=lambda d, n: d >= 2 and cancel.set(), cancel=cancel)
        check("a stop ends the conversion", False)
    except convert.Cancelled:
        check("a stop ends the conversion", True)
    w.close()
    for s_, _t in pairs:
        s_.terminate()
else:
    print("skip the conversion (FASIH_TEST_RHVOICE_LIB, FASIH_TEST_ADDON or libfasih_audio.so missing)")

shutil.rmtree(tmp, ignore_errors=True)
print("\n%d failure(s)" % fails)
if __name__ == "__main__":     # 2.23: pytest can import the file without it exiting
    sys.exit(1 if fails else 0)
