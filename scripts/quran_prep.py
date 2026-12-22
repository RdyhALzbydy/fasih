"""Qur'anic text -> ordinary fully vowelled spelling that says the same thing (3.1).

It takes the Uthmani script as Tanzil writes it, as the King Fahd Complex writes it (its own sukun and tanween
characters, the hamza as a separate sign, an ordinary sukun on a letter that is never pronounced), and as the mushafs of
India and Pakistan write it; and the pause signs and shaddas of assimilation of any of them. Checked, for
3.1, on every verse of the Qur'an in five spellings against an independent reading of its harakat."""
import re

try:
    from . import ar_prep
except ImportError:
    import ar_prep

L = "\u0621-\u063a\u0641-\u064a\u0671"                 # letters
V = "\u064b-\u0652"                                    # harakat
F, D, K, SH, SK = "\u064e", "\u064f", "\u0650", "\u0651", "\u0652"
SIGNS = re.compile("[\u0610-\u0617\u0653-\u065e\u0670\u0671\u06d6-\u06ed\u08d3-\u08e2\u08f0-\u08f2]")
# what only the mushafs of India and Pakistan write: their pause letters, a haraka on a bare alif, a standing alif on one,
# a sukun on a long vowel's own letter
_ASIAN = re.compile("[\u0610-\u0617\u0658\u08d3-\u08e2]|\u0627[\u0656\u0670]|\u0627[\u064e-\u0650](?=.*\u06e1)|\u06e1.*\u0627[\u064e-\u0650]|\u0650\u064a\u06e1|\u064f\u0648\u06e1|"
                    "\u0647[\u0656\u0657]", re.S)

# the letters that open some suras (الٓمٓ، كٓهيعٓصٓ، يسٓ) are said by their names
_NAMES = {"ا": "أَلِفْ", "ل": "لَامْ", "م": "مِيمْ", "ص": "صَادْ", "ر": "رَا", "ك": "كَافْ", "ه": "هَا", "ي": "يَا",
          "ع": "عَيْنْ", "ط": "طَا", "س": "سِينْ", "ح": "حَا", "ق": "قَافْ", "ن": "نُونْ"}
_OPENING = set("الم المص الر المر كهيعص طه طسم طس يس ص حم عسق ق ن".split())


def _compose(t):
    """One spelling for each letter: shadda before its haraka, and the hamza with its seat in one character."""
    t = re.sub("([\u064b-\u0650\u0656\u0657\u065e\u0670\u08f0-\u08f2])\u0651", "\u0651\\1", t)
    m = "([\u064b-\u0653\u0656\u0657\u065e\u0670\u06e1\u08f0-\u08f2]*)"
    t = re.sub("\u0640" + m + "[\u0654\u0655]", "\u0626\\1", t)             # on the line, inside a word: سُـِٔلَ
    t = re.sub("\u0627" + m + "\u0655", "\u0625\\1", t)
    seat = {"\u0627": "\u0623", "\u0648": "\u0624", "\u064a": "\u0626", "\u0649": "\u0626"}
    t = re.sub("([\u0627\u0648\u064a\u0649])" + m + "[\u0654\u0655]", lambda x: seat[x.group(1)] + x.group(2), t)
    t = re.sub("(?<=\u0631)\u064e\u0670\u0654[\u0652\u06e1]?(?=\u062a\u064f)", "\u064e\u0623\u0652", t)        # فَٱدَّٰرَٰٔتُمْ
    t = re.sub("\u064e\u0670\u0654", "\u0622", t)                            # ٱلَٰٔنَ
    t = re.sub("([%s])" % V + "[\u0654\u0655]", "\u0621\\1", t)
    t = t.replace("\u0654", "\u0621").replace("\u0655", "").replace("\u0640", "")
    t = re.sub("\u0626\u064e?\u0670|\u0626\u064e\u0627", "\u0622", t)                            # ٱلْـَٔاخِرَة
    return re.sub("\u0623\u064e?\u0653", "\u0622", t)


def _asian(t):
    """The spelling of the mushafs of India and Pakistan: a hamza that starts a word is written as a haraka on the alif, a
    long vowel's letter has a sukun, and a standing kasra and an inverted damma are long i and u."""
    t = re.sub("[\u0615\u08dd-\u08df]", "\u06da", t)                        # ط، قف، وقفة: a pause
    t = re.sub("[\u0610-\u0614\u0616\u0617\u0658\u08d3-\u08dc\u08e0-\u08e2]", "", t).replace("\u06e1", SK)
    t = re.sub("(?<![%s%s])\u06e8|(?<=[\u064b-\u064d])\u06e8|\u06e8(?=\\s)" % (L, V), "", t)   # the n joining a tanween
    t = re.sub("(\u0644[\u064e\u0650]?\u0644)\u0651\u0670(?=\u0647)", "\\1\u0651\u064e", t)         # اللّٰه، لِلّٰه
    t = re.sub("(?<![%s%s])\u0627\u0650?\u06e8" % (L, V), "\u0627", t)
    t = re.sub("\u0647\u0657(?![%s])" % L, "\u0647\u064f\u06e5", t)                   # لَهٗ: as لَهُۥ
    t = re.sub("\u0647\u0656(?![%s])" % L, "\u0647\u0650\u06e6", t)
    t = re.sub("\u0657\u0648?", "\u064f\u0648", t)
    t = re.sub("\u0656[\u064a\u0649]?", "\u0650\u064a", t)
    t = re.sub("\u0627\u0670(?:[\u064a\u0649](?![%s%s\u0670]))?" % (L, V), "\u0622", t)       # اٰمَنُوا، رَاٰي
    t = re.sub("\u0627\u0656\u064a?", "\u0625\u0650\u064a", t)                         # اٖلٰفِهِمْ
    t = re.sub("(?<=[\u064e\u0652])\u0627\u064b", "\u0623\u064b", t)                 # مَلْجَاً، خِطْاً
    t = re.sub("\u0670[\u064a\u0649]\u0652?(?![%s%s\u0670])" % (L, V), "\u064e\u0649", t)       # عَلٰي
    t = re.sub("\u0670[\u064a\u0649](?=[%s])" % L, "\u064e\u0627", t)              # مُرْسٰىهَا
    t = re.sub("\u0670\u0648(?![%s\u0670])\u0627?" % V, "\u064e\u0627", t)               # الصَّلٰوة، الرِّبٰوا
    t = re.sub("(?<=[\u064e\u064b])\u064a(?![%s%s])" % (L, V), "\u0649", t)
    t = re.sub("\u064e?\u0670", "\u064e\u0627", t)
    t = re.sub("(\u064f)\u0648\u0652", "\\1\u0648", t)
    t = re.sub("(\u0650)\u064a\u0652", "\\1\u064a", t)
    t = re.sub("(?<![%s%s])\u0627\u064e(?=\u0644(?:\u0651[\u064e\u0670]?[\u0630\u062a]|\u0644?\u0651\u064e?\u0647|\u0644\u0651|[%s]\u0651))" % (L, V, L), "\u0627", t)
    t = re.sub("(?<=[\u064e\u0650])\u0627(?=\u064a[\u0652\u06e1])", "", t)                             # وَجِايْٓءَ
    t = re.sub("\u0627(?=[\u064c\u064e\u064f\u0652])", "\u0623", t)
    return re.sub("\u0627(?=[\u064d\u0650])", "\u0625", t)


_PAUSE = "\u0002"      # a pause made from a sign, until the end: the writer's own commas are left as they are


def _stops(t):
    """Pause signs: a pause at م قلى ج and at a saktah; none at صلى لا ∴, where the reading goes on."""
    t = re.sub("(?<=[\u064b\u064c\u064d\u08f0-\u08f2\u064e\u0627\u0646\u0644\u0652\u06e1\u0647])\u06dc(?=[\\s\u06d6-\u06da]|$)", _PAUSE, t)
    t = re.sub("\\s*[\u06d7\u06d8\u06da]", _PAUSE, t)
    return re.sub("(?:\\s*" + _PAUSE + ")+", _PAUSE, t)


def vowelled(t):
    letters = len(re.findall("[\u0621-\u064a\u0671]", t))
    return letters > 1 and len(re.findall("[\u064b-\u0652\u0656\u0657\u065e\u0670\u06e1\u08f0-\u08f2]", t)) >= 0.5 * letters


def _open(t):
    def name(m):
        w = re.sub("[^\u0621-\u064a]", "", m.group(0))
        if w == "\u0637\u0633\u0645":
            return "طَا سِيمْ مِيمْ"                          # its n is said as the m after it
        if w == "\u0637\u0647":
            return "طَاهَا"
        return " ".join(_NAMES[c] for c in w) if w in _OPENING else m.group(0)
    return re.sub("(?<![%s%s])[\u0621-\u064a\u0651\u0670]{1,8}(?![%s%s])" % (L, V, L, V), name, t)


# these are no words in any text, and طه is said by its letters as a man's name too
_NOT_WORDS = re.compile("(?<![%s%s\u0670])(?:كهيعص|عسق|طسم|المص|طه)(?![%s%s\u0670])" % (L, V, L, V))


def _start(t):
    """In the ordinary spelling (الم ذَلِكَ) the opening letters are known by their place: first, or after the basmalah."""
    m = re.match("(\\s*(?:[^\\s]+\\s+){3}[\u0627\u0671]\u0644\u0631[\u0651\u064e]*\u062d\u0650\u064a\u0645\u0650?)?((?:\\s*(?<![%s%s])[\u0627-\u064a]{1,5}(?![%s%s]))+)" % (L, V, L, V), t)
    return t[:m.start(2)] + _open(m.group(2)) + t[m.end(2):] if m else t


# a silent consonant and the consonant with a shadda it is said as
_TAN = {"\u064b": F, "\u064c": D, "\u064d": K}
_UNTAN = {F: "\u064b", D: "\u064c", K: "\u064d"}


def to_plain(text, waqf=True, assimilate=True):
    """The text in ordinary spelling. waqf: words before a pause sign take their pausal form, as at a sentence's end.
    assimilate: مِن رَّبِّهِمْ is spelled as said, مِرْ رَبِّهِمْ (else only its shadda goes: مِنْ رَبِّهِمْ)."""
    text = _NOT_WORDS.sub(lambda m: _open(m.group(0)), text)
    signs = SIGNS.search(text) is not None
    full = vowelled(text)
    if not signs and not full:
        return text
    # a tanween before hamzat al-wasl, in the mushafs of India and Pakistan: its vowel, and a small n (شَيْئَا ۨاتَّخَذَهَا)
    t = re.sub("([\u064e-\u0650])(\u0654?\u0627?\\s+\u0627?)\u0650?\u06e8", lambda m: _UNTAN[m.group(1)] + m.group(2), text)
    t = _compose(t)
    # the opening letters, known by their maddas (الٓمٓ): before any other rule can take them for a word
    t = re.sub("(?<=\u0644\u0653\u0645)[\u064e\u0651]+(?=\u0653)", "", t)
    t = re.sub("(?<![%s%s])[\u0627-\u064a\u0651\u0670]{1,5}\u0653[\u0627-\u064a\u0651\u0653\u0670]*(?![%s%s])" % (L, V, L, V),
               lambda m: _open(m.group(0).replace("\u0653", "")) if re.sub("[\u0651\u0653\u0670]", "", m.group(0)) in _OPENING else m.group(0), t)
    if "\u0671" not in t and _ASIAN.search(t):
        t = _asian(t)
    t = re.sub("([\u064b\u08f0\u0657])\\s+([\u0649\u0627])(?![%s%s])" % (L, V), "\\1\\2", t)     # هُدࣰ ى، أَحَدࣰ ا in some files
    t = re.sub("\u0648\u0653(?=\u0627)", "\u0648", t)                          # قَالُوٓا۟
    # --- letters written and not said: marked with a small circle (Tanzil), or an ordinary sukun (King Fahd Complex)
    t = re.sub("(\u064f\u0648|\u0648[\u0652\u06e1])\u0627[\u06df\u0652](?![%s])" % L, "\\1\u0627", t)     # قَالُوا: as usual
    t = re.sub("[%s]\u06df|\u0627\u0652|(?<=\u064f)\u0648\u0652(?=[%s])|(?<=\u0625\u0650)\u064a\u0652|(?<=\u064a[\u06e1\u0652])\u064a\u0652" % (L, L), "", t)
    t = t.replace("\u06df", "")
    # --- the special signs of single words
    t = re.sub("\u0635([%s]*)\u06dc(?=[%s]*[%s])" % (V + "\u06e1", V + "\u06e1", L), "\u0633\\1", t)       # وَيَبْصُۜطُ: s
    t = re.sub("\u06dc(?=\u0635)|(?<=\u0635)\u06dc|\u06e3", "", t)
    t = re.sub("[\u06ea\u065c][\u0649\u064a]\u0670?(?=\u0647)", "\u0650\u064a", t)      # مَجْر۪ىٰهَا: imala, nearest to a long i
    t = re.sub("[\u06ea-\u06ec\u065c]", "", t)
    t = _stops(t)
    stop = "(?=\\s*(?:[\u0002.]|[\u06dd-\u06de\u06e9\\d\\s]*$))"
    t = re.sub("\u0627\u06e0" + stop, "\u0627", t)                          # أَنَا۠: its alif is said only when stopping
    t = re.sub("[%s]\u06e0" % L, "", t)
    t = t.translate({0x06e1: SK, 0x08f0: "\u064b", 0x08f1: "\u064c", 0x08f2: "\u064d", 0x0657: "\u064b", 0x065e: "\u064c",
                     0x0656: "\u064d", 0x06d6: None, 0x06d9: None, 0x06db: None, 0x06dc: None, 0x06e4: None,
                     0x06dd: " ", 0x06de: " ", 0x06e9: " "})
    # --- madda: it only lengthens, except on an alif that has no vowel before it, where it is آ
    t = re.sub("(?<=\u064e)(?:\u0627\u0653|\u0622(?=\u0653))", "\u0627", t)
    t = re.sub("\u0627\u0653", "\u0622", t).replace("\u0653", "")
    # --- small letters
    t = re.sub("(?<=\u0652)(?:\u06e7\u0650|\u0650\u06e7)", "\u064a\u0650", t)        # يُحْـِۧىَ: yuḥyiya
    t = re.sub("(?<=\u0650)(?:\u06e7\u0651\u0650|\u0651\u0650\u06e7)", "\u064a\u0651\u0650", t)        # وَلِـِّۧىَ
    if waqf:
        t = re.sub("(\u0647[\u064f\u0650])[\u06e5-\u06e7]" + stop, "\\1", t)       # رَبَّهُۥ before a pause: rabbah
    t = t.replace("\u06e5", "\u0648").replace("\u06e8", "\u0646" + SK)
    t = re.sub("[\u06e6\u06e7]", "\u064a", t)
    # --- the dagger alif, and the ى or و it stands on
    t = re.sub("(\u0644[\u064e\u0650]?\u0644\u0651)\u064e?\u0670(?=\u0647)", "\\1\u064e", t)
    t = re.sub("\u064e?\u0670[\u064a\u0649](?![%s%s\u0670])" % (L, V), "\u064e\u0649", t)
    t = re.sub("\u064e?\u0670[\u064a\u0649](?=[%s])" % L, "\u064e\u0627", t)
    t = re.sub("\u0623\u064e\u0627(?=\u0630\u0652)", "\u0623\u064e", t)                  # لَأَا۟ذْبَحَنَّهُ
    if full and signs:
        t = re.sub("(?<=\u064e)\u064a(?![%s%s\u0670])" % (L, V), "\u0649", t)
    t = re.sub("(?<=\u064e)[\u0649\u064a]\u0670", "\u0649", t)
    t = re.sub("(?<=\u064e)\u0648\u0670\u0627?", "\u0627", t)
    t = re.sub("\u0627\u0670", "\u0622", t)
    t = re.sub("\u064e?\u0670", "\u064e\u0627", t)
    t = re.sub("(?<=\u064e)\u0649(?=[%s])" % L, "\u0627", t)               # هَدَىٰهُمْ
    t = re.sub("\u0621\u064e\u0627(?=[%s])" % L, "\u0622", t)               # ءَاذَان
    t = re.sub("(?<=\u0650)\u0649|\u0649(?=[\u064c-\u0652])", "\u064a", t)       # فِى، ٱلنَّبِىُّ، شَىْء: ي
    t = re.sub("\u0649(?=\u064b\u0627)", "\u064a", t)
    t = re.sub("(?<=\u064a\u0652)[\u0649\u064a](?=[%s])" % L, "", t)                 # بِأَيْيْدٍ
    t = re.sub("\u064a\u0652?(?=\u064a\u0651)", "", t)                                  # بِأَييِّكُمُ
    t = re.sub("(?<=[\u0633\u0644]\u064e\u0623\u064f)\u0648(?=\u0631\u0650\u064a|\u0635\u064e\u0644\u0651)", "", t)     # سَأُورِيكُمْ
    t = re.sub("\u0623\u064f\u0648\u0652?(?=\u0644(?:\u064e\u0627[\u0626\u0621\u062a]|\u064f\u0648|\u0650\u064a))", "\u0623\u064f", t)   # أُولَٰئِكَ، أُولِي
    t = re.sub("\u0622\u0627?\u0644\u0644\u0651\u064e(?=\u0647)", "\u0622\u0644\u0651\u064e\u0627", t)          # آللَّهُ، آلذَّكَرَيْنِ
    t = re.sub("\u0622\u0627?\u0644(?=[%s]\u0651)" % L, "\u0622", t)
    t = re.sub("(?<=\u0644\u064e)\u0644(?=[\u062a-\u0646]\u0651)(?!\u0644)", "", t)                 # وَلَلدَّارُ
    t = re.sub("(?<=[\u064c\u064d])\u0627(?![%s])|(?<=\u0624\u064f)\u0627(?![%s])" % (L, L), "", t)      # ٱمْرُؤٌا۟، شُرَكَٰٓؤُا۟
    t = re.sub("\u064a\u064e\u0633\u064f\u0626\u064f", "\u064a\u064e\u0633\u064f\u0648\u0621\u064f", t)           # لِيَسُـُٔوا۟
    if not full:
        return re.sub("[\u06d6-\u06ed]", "", t).replace(_PAUSE, "\u060c")
    t = _start(t)
    # --- iqlab, a small م over ن or beside a tanween: m before ب, and only the sign of an ordinary n elsewhere
    small = "[\u06e2\u06ed]"
    if assimilate:
        t = re.sub("([\u064b-\u0650])(?:%s[\u0627\u0649]?|[\u0627\u0649]%s)(?=\\s+\u0628)" % (small, small),
                   lambda m: _TAN.get(m.group(1), m.group(1)) + "\u0645\u0652", t)
    t = re.sub("([\u064e-\u0650])" + small + "(?=[\u0627\u0649]?(?:[\\s\u0002]|$))", lambda m: _UNTAN[m.group(1)], t)
    t = re.sub("\u0646\u0652?" + small + "(?=\\s*\u0628)", "\u0646" + small[1], t)
    if assimilate:
        t = re.sub("\u0646\u06e2", "\u0645\u0652", t)
    t = re.sub(small, lambda m: "", re.sub("\u0646\u06e2", "\u0646\u0652", t))
    # --- assimilation, marked by a shadda on the next word's first letter
    if assimilate:
        t = re.sub("([\u064b-\u064d])[\u0627\u0649]?(\\s+)([\u0644\u0631\u0645\u0646])\u0651",
                   lambda m: _TAN[m.group(1)] + m.group(3) + SK + m.group(2) + m.group(3), t)
        t = re.sub("(?<=[\u064e-\u0650])([\u0628-\u063a\u0641-\u0647])\u0652?(\\s+)([\u0628-\u0647])\u0651",
                   lambda m: m.group(3) + SK + m.group(2) + m.group(3), t)
        t = re.sub("(?<=[%s])[\u062a\u062f\u0630]\u0652?(?=\u062a\u0651)|(?<=[%s])\u0647\u0652?(?=\u0647\u0651)|(?<=[%s])\u0642\u0652?(?=\u0643\u0651)|(?<=[%s])\u0643\u0652?(?=\u0643\u0651)" % (V, V, V, V), "", t)     # عَاهَدتُّمْ
        t = re.sub("(\u0637\u0652?\u062a)\u0651", "\\1", t)                                    # بَسَطْتَّ
    t = re.sub("(?<![%s%s])([%s])\u0651" % (L, V, L), "\\1", t)
    # --- a consonant left without a mark has a sukun (أَنفُسَكُم): nothing is left for a diacritizer to guess
    t = re.sub("[\u06d6-\u06ed]", "", t)
    if signs:
        t = fill_sukun(t)
    else:
        # in ordinary spelling only the n and m that such texts leave bare: مِن كُلِّ، إِن كُنتُمْ، تَأْتِيَهُم بَغْتَةً
        t = re.sub("(?<=[\u064e-\u0650])\u0646(?=[\u062a-\u0643])", "\u0646" + SK, t)
        t = re.sub("(?<![%s%s])((?:[\u0648\u0641\u0623\u0644\u0628][\u064e\u0650])?(?:[\u0645\u0639\u0623\u0644]\u064e|[\u0645\u0625]\u0650|\u0644\u064e[\u0670\u0627]?\u0643\u0650)\u0646)(?=\\s+[\u0621-\u0626\u0628-\u064a])" % (L, V), "\\1" + SK, t)
        t = re.sub("((?:\u0647[\u064f\u0650]|\u0643\u064f|\u062a\u064f)\u0645)(?=\\s+[\u0621-\u0626\u0628-\u064a])", "\\1" + SK, t)
    # --- hamzat al-wasl after a tanween (عَدْنٍ ٱلَّتِي: ʿadnini-llatī), and after لَ (لَٱنفَضُّوا۟ in the ordinary spelling)
    t = re.sub("([\u064b-\u064d])[\u0627\u0649]?(?=\\s+(?:\u0671|\u0627(?![%s])))" % V, lambda m: _TAN[m.group(1)] + "\u0646\u0650", t)
    t = re.sub("(?<![%s%s])((?:[\u0648\u0641]\u064e)?\u0644\u064e)\u0627(?=[\u0621-\u0647]\u0652[%s]|\u062a\u0651)" % (L, V, L), "\\1\u0671", t)
    if waqf:
        if signs:
            t = re.sub("([\u0627\u0623]\u0621?)\u064b(?=\\s*(?:\u0002|$))", "\\1\u064e\u0627", t)      # وَنِدَاءً: nidāʾā
        t = re.sub("([%s][%s%s]*)(?=\u0002)" % (L, L, V), lambda m: ar_prep._waqf_word(m.group(1)), t)
    return re.sub("(?<=\\S)  +(?=\\S)", " ", t.replace(_PAUSE, "\u060c"))


def fill_sukun(t):
    def word(m):
        w = m.group(0)
        if not re.search("[%s]" % V, w):
            return w
        out = []
        n = len(w)
        for i, c in enumerate(w):
            out.append(c)
            if c in "\u0627\u0649\u0671\u0622" or re.match("[%s]" % V, c):
                continue
            nx = w[i + 1] if i + 1 < n else ""
            if nx and re.match("[%s]" % V, nx):
                continue
            pv = w[i - 1] if i else ""
            if (c == "\u0648" and pv in ("\u064f", "\u064b", "\u064c", "\u064d")) or (c == "\u064a" and pv == K) or (c == "\u0629"):
                continue
            if c == "\u0644" and nx and i + 2 < n and "\u0651" in w[i + 2:i + 4] and w[i + 2] in V_SET:
                continue                                        # the article before a sun letter
            if i == 0:
                continue
            out.append(SK)
        return "".join(out)
    return re.sub("[%s][%s%s]*" % (L, L, V), word, t)


_HARAKA = {F, D, K, "\u064b", "\u064c", "\u064d"}
V_SET = set("\u064b\u064c\u064d\u064e\u064f\u0650\u0651\u0652")


def complete(w, last=False):
    """Whether the writer vowelled every letter of this word that takes a mark: then it is read as written. last: the word
    comes before a pause, where its last letter can go without one."""
    w = re.sub("[^%s%s\u0670]" % (L, V), "", w)
    if not re.search("[%s]" % V, w):
        return False
    n = len(w)
    for i, c in enumerate(w):
        if c == "\u0651" and not (w[i + 1:i + 2] in _HARAKA or w[i - 1] in _HARAKA) and not (last and i == n - 1):
            return False                                        # ثُمّ: its vowel is still to come
        if c in V_SET or c in "\u0627\u0649\u0671\u0622\u0670":
            continue
        nx = w[i + 1] if i + 1 < n else ""
        if nx and (nx in V_SET or nx == "\u0670") or not nx and last:
            continue
        j = i - 1
        while j >= 0 and w[j] == "\u0651":
            j -= 1
        pv = w[j] if j >= 0 else ""
        if (c == "\u0648" and pv in ("\u064f", "\u064b", "\u064c", "\u064d")) or (c == "\u064a" and pv == K):
            continue
        if c == "\u0644" and i + 2 < n and "\u0651" in w[i + 2:i + 4] and w[i + 2] in V_SET:
            continue
        return False
    return True


_WORD = re.compile("[%s][%s%s\u0670]*" % (L, L, V))


def _written(text):
    """(the word, whether it is written in full), for every word"""
    text += "\n"
    vow = vowelled(text)
    return [(m, complete(m.group(0), vow and text[m.end()] in "\u060c\u061b\u061f,.:;!?\n")) for m in _WORD.finditer(text)]


def keep_written(before, after):
    """The diacritizer's text with every word its writer had vowelled in full put back as written: it is there to vowel
    what has no marks, and it changed some that had them (مُبِينٌ -> مُبِيَّنٌ, ٱلصُّورِ -> ٱلصُّوَرِ, إِنْ -> إِنَّ)."""
    bare = lambda w: re.sub("[%s\u0670]" % V, "", w).replace("\u0671", "\u0627")
    old, k = [(m.group(0), done) for m, done in _written(before)], 0
    out, pos = [], 0
    for m in _WORD.finditer(after):
        for j in range(k, min(k + 4, len(old))):
            if bare(old[j][0]) == bare(m.group(0)):
                if old[j][1]:
                    out += [after[pos:m.start()], old[j][0]]
                    pos = m.end()
                k = j + 1
                break
    return "".join(out) + after[pos:]
