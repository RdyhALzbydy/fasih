"""German, Norwegian and Turkish (2.2).  run: python3 tests/test_more_langs.py
The text front ends always run. The engine readings run when the Linux engine is built (unit/build_engine.sh) and the
languages too (lang_more/build_lang.sh, or tools/make_lang_packs.py, which leaves them in build/lang_pack_<code>)."""
import glob, os, re, shutil, subprocess, sys, tempfile
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "scripts"))
import de_prep, nb_prep, tr_prep
fails = 0


def check(name, got, want):
    global fails
    ok = got == want
    fails += not ok
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else "\n     got  %s\n     want %s" % (got, want)))


# German: numbers, years, ordinals with their endings, dates, times, money, decimals, abbreviations
for src, want in [("21", "ein und zwanzig"), ("1.250", "ein tausend zwei hundert fünfzig"), ("1999", "neunzehn hundert neun und neunzig"),
                  ("2026", "zwei tausend sechs und zwanzig"), ("am 3. Oktober", "am dritten Oktober"), ("der 1. Mai", "der erste Mai"),
                  ("zum 7. Mal", "zum siebten Mal"), ("der 20. Juni", "der zwanzigste Juni"), ("um 14:30 Uhr", "um vierzehn Uhr dreißig"),
                  ("3,50 €", "drei Euro fünfzig"), ("3,5", "drei Komma fünf"), ("5 %", "fünf Prozent"), ("z.B.", "zum Beispiel"),
                  ("1 Million", "eine Million"), ("3000000", "drei Millionen")]:
    check("de " + src, de_prep.prepare(src), want)
# Norwegian
for src, want in [("21", "tjueen"), ("105", "hundre og fem"), ("1999", "nitten nittini"), ("2026", "to tusen og tjueseks"),
                  ("17. mai", "syttende mai"), ("kl. 14.30", "klokka fjorten tretti"), ("3,50 kr", "tre kroner og femti øre"),
                  ("1 250", "tusen to hundre og femti"), ("f.eks.", "for eksempel"), ("5 %", "fem prosent")]:
    check("nb " + src, nb_prep.prepare(src), want)
# Turkish: numbers, ordinals by vowel harmony, a suffix after a number, percent before the number
for src, want in [("21", "yirmi bir"), ("1.250", "bin iki yüz elli"), ("3. sınıf", "üçüncü sınıf"), ("21. yüzyıl", "yirmi birinci yüzyıl"),
                  ("2. kat", "ikinci kat"), ("6. gün", "altıncı gün"), ("2023'te", "iki bin yirmi üçte"), ("%50", "yüzde elli"),
                  ("3,5", "üç virgül beş"), ("14:30", "on dört otuz"), ("12.10.2026", "on iki Ekim iki bin yirmi altı")]:
    check("tr " + src, tr_prep.prepare(src), want)

# 2.23 (issue 14): training labels: the language's preparation first, then only sentence ends become commas
import sentence_ends as _se
_nsm = {"ends_to_commas": _se.ends_to_commas}
check("labels: German ordinal", _nsm["ends_to_commas"](de_prep.prepare("Am 3. Oktober kommt er.")), "Am dritten Oktober kommt er.")
check("labels: German thousands", _nsm["ends_to_commas"](de_prep.prepare("Das kostet 1.250 Euro. Wirklich.")), "Das kostet ein tausend zwei hundert fünfzig Euro, Wirklich.")
check("labels: English abbreviations stay", _se.ends_to_commas("Mr. Smith arrived at 5 p.m. today. He left."), "Mr. Smith arrived at 5 p.m. today, He left.")
check("labels: Arabic sentence ends", _se.ends_to_commas("ذهب إلى المدرسة. ثم عاد؟ نعم.", "\u060c"), "ذهب إلى المدرسة، ثم عاد، نعم.")
check("de: a decimal with a point", de_prep.prepare("Das wiegt 1.5 kg."), "Das wiegt eins Komma fünf Kilogramm.")
check("de: thousands stay", de_prep.prepare("Das kostet 1.250 Euro."), "Das kostet ein tausend zwei hundert fünfzig Euro.")

# 2.23 (issue 13): while a Fasih Turkish voice is installed, RHVoice's Turkish language and voices (same name) are not
# loaded; with only Fasih's language pack, or none, RHVoice's load as before
import types as _ty
_drv = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "addon_src", "synthDrivers", "fasih", "__init__.py"), encoding="utf-8").read()
_nsd = {"os": os, "log": _ty.SimpleNamespace(info=lambda *a: None, warning=lambda *a: None)}
exec(_drv[_drv.index("def _info_value"):_drv.index("SHARED_LANGUAGE_FILES = ")], _nsd)
_td = tempfile.mkdtemp()
def _mk(n, sub, lang=None, voice=None):
    p = os.path.join(_td, n, sub); os.makedirs(p, exist_ok=True)
    if lang:
        open(os.path.join(p, "language.info"), "w").write("name=%s\n" % lang)
    if voice:
        open(os.path.join(p, "voice.info"), "w").write("name=x\nlanguage=%s\n" % voice)
    return (n, p)
_RL = _mk("RHVoice-language-Turkish", "langdata", "Turkish"); _FP = _mk("RHVoice-language-fasih-turkish", "data", "Turkish")
_RV = _mk("RHVoice-voice-Turkish-Seda", "data", voice="Turkish"); _FV = _mk("RHVoice-voice-fasih-ayse", "data", voice="Turkish")
_AV = _mk("RHVoice-voice-fasih-khaled", "data", voice="Arabic")
_f = lambda P: [os.path.basename(os.path.dirname(x)) for x in _nsd["_without_shadowed_languages"](P)]
check("Turkish: both voices: RHVoice's language and voice left out", _f([_RL, _FP, _RV, _FV, _AV]), ["RHVoice-language-fasih-turkish", "RHVoice-voice-fasih-ayse", "RHVoice-voice-fasih-khaled"])
check("Turkish: only Fasih's pack: RHVoice's as before", _f([_RL, _FP, _RV, _AV]), ["RHVoice-language-Turkish", "RHVoice-voice-Turkish-Seda", "RHVoice-voice-fasih-khaled"])
check("Turkish: no Fasih pack: unchanged", _f([_RL, _RV, _AV]), ["RHVoice-language-Turkish", "RHVoice-voice-Turkish-Seda", "RHVoice-voice-fasih-khaled"])
check("Turkish: only Fasih's", _f([_FP, _FV, _AV]), ["RHVoice-language-fasih-turkish", "RHVoice-voice-fasih-ayse", "RHVoice-voice-fasih-khaled"])
check("Turkish: a Fasih voice without the pack still keeps RHVoice's language out", _f([_RL, _RV, _FV, _AV]), ["RHVoice-voice-fasih-ayse", "RHVoice-voice-fasih-khaled"])
_RV2 = _mk("RHVoice-voice-multi", "data"); _mk("RHVoice-voice-multi", "data/a", voice="Russian"); _mk("RHVoice-voice-multi", "data/b", voice="turkish")
check("Turkish: every voice folder of an add-on is looked at, in any case", _f([_RL, _FP, _RV2, _FV]), ["RHVoice-language-fasih-turkish", "RHVoice-voice-fasih-ayse"])
shutil.rmtree(_td, ignore_errors=True)

# the engine's readings
LABELS = os.path.join(REPO, "build", "rhvoice", "b", "src", "utils", "RHVoice-make-hts-labels")


def phones(langdir, code, text):
    tmp = tempfile.mkdtemp()
    try:
        os.makedirs(os.path.join(tmp, "data", "languages"))
        os.makedirs(os.path.join(tmp, "cfg"))
        shutil.copytree(langdir, os.path.join(tmp, "data", "languages", os.path.basename(langdir)))
        with open(os.path.join(tmp, "w.ssml"), "w", encoding="utf-8") as f:
            f.write('<speak xml:lang="%s">\n<s>%s</s>\n</speak>\n' % (code, text))
        os.makedirs(os.path.join(tmp, "o"))
        subprocess.run([LABELS, "-p", "u", os.path.join(tmp, "w.ssml"), os.path.join(tmp, "o")], capture_output=True,
                       env=dict(os.environ, RHVOICE_DATA_PATH=os.path.join(tmp, "data"), RHVOICE_CONFIG_PATH=os.path.join(tmp, "cfg")))
        out = []
        for f in sorted(glob.glob(os.path.join(tmp, "o", "*.lab"))):
            for line in open(f, encoding="utf-8"):
                m = re.search(r"-(.+?)\+", line)
                if m and m.group(1) != "pau":
                    out.append(m.group(1))
        return " ".join(out)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


CASES = {
    "de": [("die", "D II"), ("Bundesverfassungsgericht", "B U N D AX S F EH RV F A S U NG S G AX R I C T"), ("Haustür", "H AU S T YY RV"),
           ("schön", "SH OE N")],
    "nb": [("jeg", "J AEJ"), ("og", "OA"), ("Oslo", "OH SJ L OH")],
    "tr": [("dağlara", "D AA L A R A"), ("Ankara'da", "A N K A R A D A"), ("çiçek", "TSH I TSH E K")],
}
if os.path.exists(LABELS):
    for code, cases in CASES.items():
        d = next((p for p in (os.path.join(REPO, "build", "lang_pack_" + code), os.path.join(REPO, "build", "lang_" + code))
                  if os.path.isfile(os.path.join(p, "lex.fst")) or os.path.isfile(os.path.join(p, "g2p.fst"))), None)
        if d is None:
            print("skip %s engine readings: the language is not built" % code)
            continue
        name = open(os.path.join(d, "language.info"), encoding="utf-8").read().split("name=")[1].split()[0]
        tmpd = tempfile.mkdtemp()
        shutil.copytree(d, os.path.join(tmpd, name))
        for word, want in cases:
            check("engine %s %s" % (code, word), phones(os.path.join(tmpd, name), code, word), want)
        shutil.rmtree(tmpd, ignore_errors=True)
else:
    print("skip engine readings: the Linux engine is not built")
print("%d failure(s)" % fails)
if __name__ == "__main__":     # 2.23: pytest can import the file without it exiting
    sys.exit(1 if fails else 0)
