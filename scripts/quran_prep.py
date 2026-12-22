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
    t = re.sub("([\u06e2\u06ed])([\u0652\u06e1])", "\\2\\1", t).replace("\u0653\u0670", "\u0670\u0653")
    t = re.sub("ئ\u0652(?=[اى\u064b-\u0650])", "يْئ", t)
    t = re.sub("\u064a\u0652\u0654(?=[\u0627\u064b-\u0650])", "\u064a\u0652\u0626", t)              # شَئْاً, in Warsh texts
    t = re.sub("(?<=\u0650)\u064a((?:[\u064e-\u0650]?\u0653|\u0653[\u064e-\u0650]?))\u0654", lambda x: "\u064aئ" + x.group(1).replace("\u0653", ""), t)     # خَطِيَٓٔتِے
    m = "([\u064b-\u0653\u0656\u0657\u065e\u0670\u06df\u06e1\u06e2\u06ea\u06ec\u06ed\u08f0-\u08f2]*)"
    t = re.sub("\u0640(?:\u064e\u0654|\u0654\u064e)\u0627", "\u0622", t)                       # ٱلْـَٔاخِرَة
    t = re.sub("\u0640" + m + "[\u0654\u0655]", "\u0626\\1", t)             # on the line, inside a word: سُـِٔلَ
    t = re.sub("\u0627" + m + "\u0655", "\u0625\\1", t)
    seat = {"\u0627": "\u0623", "\u0648": "\u0624", "\u064a": "\u0626", "\u0649": "\u0626"}
    t = re.sub("([\u0627\u0648\u064a\u0649])" + m + "[\u0654\u0655]", lambda x: seat[x.group(1)] + x.group(2), t)
    t = re.sub("(?<=\u0631)\u064e\u0652?\u0670\u0654[\u0652\u06e1]?(?=\u062a\u064f)", "\u064e\u0623\u0652", t)        # فَٱدَّٰرَٰٔتُمْ
    t = re.sub("\u064e\u0670\u0654", "\u0622", t)                            # ٱلَٰٔنَ
    t = re.sub("([%s])" % V + "[\u0654\u0655]", "\u0621\\1", t)
    t = t.replace("\u0654", "\u0621").replace("\u0655", "").replace("\u0640", "")
    t = re.sub("\u0626\u064e?\u0670", "\u0622", t)                            # ٱلْـَٔاخِرَة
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
    t = re.sub("\u0627(?=[\u064d\u0650])", "\u0625", t)
    return re.sub("(?<![%s%s])(\u0644\u064e)\u0627?\u0625\u0650?\u0627(?=\u0644\u064e)" % (L, V), "\\1\u0625\u0650", t)       # لَاۡاِلَي


# --- the mushafs of the reading of Warsh (Morocco, Algeria, West Africa)
# What only they write: a dot on hamzat al-wasl showing how speech starts on it (اِ۬للَّهِ), a final ے, a dot under an a said
# towards i (مُوس۪يٰ), and an alif after the article's lam whose hamza is dropped (الَارْضِ)
_ART = "\u064e(?!ل(?:\u0652|[%s]))" % L                                    # اَ, but not the article vowelled in ordinary text (اَلْكِتَابُ)
_WARSH = re.compile("ا[\u064e-\u0650]?[\u06ea\u06ec]|[اأ][\u064e-\u0650]\u06df|(?<![%s%s])ا\u06df(?=[%s])|ا\u064e\u06e2|"
                    "[ب-ي]\u0651?\u06ea(?!\u0649)|[ب-ن]\u0651?[\u064e-\u0650]\u0651?\u0653" % (L, V, L))
# with another sign of a mushaf in the text: a bare alif with a haraka, first or after a vowel, for a dropped hamza
_WARSH_ALIF = re.compile("^[^%s]*ا(?:[\u064f\u0650]|%s)|[\u064b-\u0650\u08f0-\u08f2][اى]?\u0652?\u06d6?\\s+ا(?:[\u064f\u0650\u0670]|%s)|[\u064e-\u0650]ا\u064e|"
                         "لذ[\u064e\u0650]|الي\u0652|ل\u0651?\u0650\u0651?لهِ|(?<![%s%s])(?:[وفأ]\u064e)?(?:[وفبك][\u064e\u0650])?ال[\u064e\u064f]ا[%s]"
                         % (L, _ART, _ART, L, V, L))
_MUSHAF = re.compile("[\u06d6\u06e5\u06e6\u08f0-\u08f2]|\u064e\u064a\u0670|[\u0648\u064a\u0649\u0670]\u0653|\u064eا\u0653(?:[ءئؤأإ\\s])")
# spellings where آ after a fatha is a long a (مَآ), and never a hamza with one (written ءَا there)
_MUSHAF_SPELLING = re.compile("\u0671.*[\u0653\u0670\u06d6-\u06dc\u06e2\u06ed]|[\u0653\u0670\u06d6-\u06dc\u06e2\u06ed].*\u0671|[\u06d2\u06d3\u06df\u06e1\u06e4-\u06e6\u06ea-\u06ec\u08f0-\u08f2]", re.S)
_NOT_WARSH = re.compile("[\u0610-\u0617\u0656-\u0658\u0671\u06d7-\u06da\u06e1\u08d3-\u08e2]")
# after the article, آ and not أ: الآخرة، الآيات، الآن (the spelling is the same: اَ۬لَاخِرَةُ، اَ۬لَاحَادِيثُ)
_LONG = "(?=خِر|خَر|زِف|ي\u0670|ي\u064e|مِن|فِل|ثِم|مِر|كِل|صَال|صَا|فَاق|ذَان|ن\u064e|\u0670|ل\u0670)"
_START = {"\u06ec": "أَ", "\u06ea": "إِ", "\u06df": "أُ"}
_WPAUSE = "\u06da"


def _warsh(t, assimilate):
    """The text of a Warsh mushaf with its words spelled as they are said, in the Uthmani spelling the rest reads. A
    dropped hamza whose vowel the letter before it takes (قَدَ اَفْلَحَ: qadaflaḥa) joins the two words; for a voice that wants
    ordinary spelling (assimilate off) the hamza is put back instead."""
    t = t.replace("\u200f", "").replace("\u06de", "")
    t = t.replace("\u06d6", _WPAUSE)                                       # its one pause sign is a real stop
    t = re.sub("ءِيْ(?![%s])" % L, "ءِ", t)
    t = re.sub("(?<=\u0621\u064e)ا\u0670\u06ec", "ا", t)                          # ءَاٰ۬مَنتُمْ
    t = re.sub("س\u06ec(ي|(?=ئ))", "سِي", t)                                       # س۬ےٓءَ
    # the opening letters
    def opening(m):
        w = re.sub("[^\u0621-\u064a]", "", m.group(0)).replace("أ", "ا")
        return _open(w) if w in _OPENING and ("\u0653" in m.group(0) or w == "طه") else m.group(0)
    t = re.sub("(?<!\\S)[^\\s%s]{2,16}" % _WPAUSE, opening, t)
    # an a said towards i is an a
    t = re.sub("(ال|لِل|[وفبك][\u064e\u0650]ال)\u06ecل\u06eaيْ", "\\1", t)
    t = re.sub("ا([\u064e-\u0650]?)(\u06ec?)ل\u06eaيْ|(?<=ا)ل\u06eaيْ", lambda m: ("ا" + m.group(1) + m.group(2) if m.group(1) is not None else "") + "ل\u0651\u064eايْ", t)     # اُ۬ل۪ےْ: اللائي
    t = re.sub("(?<=\u0670)\u06ea", "", t)
    t = re.sub("(?<=[%s\u0651])(?<!ا)\u06ea" % L, "\u064e", t)
    t = re.sub("ا\u064e(?=[\u06e2%s]|\\s|$)" % _WPAUSE, "َا", t)                   # نُشُراَۢ
    # tanween and the letter it stands on
    t = re.sub("([اي])([\u064b\u08f0])(?![%s])" % L, lambda m: m.group(2) + ("ا" if m.group(1) == "ا" else "ى"), t)
    # the lam of the article with no mark: a doubled lam (اَ۬لذِينَ، اَ۬ليْلِ، لِلهِ)
    t = re.sub("(ا[\u064e-\u0650]?[\u06ec\u0671]?ل|(?<![%s])(?:[وف]\u064e)?ل\u0651?[\u064e\u0650]ل)(?=(?:ذ[\u064e\u0650]|تِ|هِ|يْ)|\u0670)" % L, "\\1\u0651\u064e", t)
    t = re.sub("(?<=\u06ecل)ش(?=\u064e)", "ش\u0651", t)                       # اَ۬لشَفَٰعَةَ, a shadda missing from the text
    t = re.sub("(?<![%s%s])((?:أ\u064e)?[وفبك][\u064e\u0650](?:ب\u0650)?)ال(?=\u0651?[\u064e-\u0650]ا(?!لَ?ه))" % (L, V), "\\1\u0671ل", t)
    t = re.sub("(?<![%s%s])([وفبك][\u064e\u0650])ا[\u064e-\u0650]?\u06ec(?=ل)" % (L, V), "\\1\u0671", t)              # وَاَ۬للَّهُ
    # the hamza dropped after the article: الَارْضُ is alarḍu, الِانسَٰنُ alinsān
    t = re.sub("((?:(?<![ء-ي\u064e-\u0650])ا|ٱ|ا(?=[\u064e-\u0650]?\u06ec))[\u064e-\u0650]?\u06ec?ل|(?<![%s])(?:[وف]\u064e)?لِل|(?<![%s])وَلَل)(\u0651?[\u064f\u0650])ا" % (L, L), "\\1\\2", t)
    t = re.sub("((?:(?<![ء-ي\u064e-\u0650])ا|ٱ|ا(?=[\u064e-\u0650]?\u06ec))[\u064e-\u0650]?\u06ec?ل\u064e|(?<![%s])(?:[وف]\u064e)?[لِ]*لِل\u064e|(?<![%s])وَلَل\u064e)ا(?!\u0653?(?:\\s|$|[\u06da]))(?!%s)" % (L, L, _LONG[3:-1]), "\\1", t)
    # two hamzas of which the second is softened: said as a hamza with its own vowel
    t = re.sub("ا\u064e\u06df(?=نزِلَ|لْقِيَ|شْهِدُوا)", "أَأُ", t)
    t = re.sub("اوْ\u06dfن|اَوْ\u06dfن", "اَؤُن", t)
    t = re.sub("([أا]\u064e)\u06df(?=ذَ|ن\u0651|ل\u064e\u0670ه)", "\\1ئِ", t)
    t = re.sub("(?<!\\S)اوْ(?=لَٰ)", "أُو", t)                            # أَوْلِيَآءُۖ اوْلَٰٓئِكَ
    t = t.replace("أ\u064e\u06df", "أَؤُ")
    t = re.sub("(?<!\\S)ا[\u064e-\u0650]?\u06ea(?=ل\u064e(?:ي|ا)|ل\u0651|ن\u0651|ذَا|[نذ][\u064e\u0650\u0652]?(?:\\s|$)|خْوَ|بْرَ\u0670)", "إِ", t)
    t = re.sub("(?<!\\S)ا[\u064e-\u0650]?\u06ec(?=ل\u064e(?:آ|ا)(?![%s])|نْ\\s|[%s](?<!ل))" % (L, L), "أَ", t)
    t = re.sub("(?<!\\S)ا[\u064e\u064f]?[\u06df\u06ec]?لَ(?=\\s+(?:لُوط|فِرْعَوْن))", "آلَ", t)                 # جَآءَ ا۟لَ لُوطٍ
    out, prev = [], ""
    for w in re.split("(\\s+)", t):
        if not w or w.isspace():
            out.append(w)
            continue
        m = re.match("ا([\u064e-\u0650]?)([\u06ea\u06ec\u06df]?)(\u0670?)(.*)", w, re.S)
        start = not prev or "\n" in out[-1] or prev[-1] in _WPAUSE + "\u060c.؛؟:"
        if m:
            har, dot, dag, rest = m.groups()
            rest = re.sub("^([وفب][\u064e\u0650])ا(?=لل)", "\\1\u0671", rest)             # قُلَ اَبِاللَّهِ
            if dag:
                rest = re.sub("^\u0653?لل\u0651\u064e(?=ه)", "لل\u0651\u064eا", rest)            # قُلَ آٰللَّهُ
            wasl = dot and (har or dot != "\u06df")
            tan = re.search("([\u064b-\u064d\u08f0-\u08f2])[اى]?$", prev)
            if dot == "\u06df" and not har:
                har = D
            if not har and not dot and not dag and re.match("ل\u0651|ن[\u064e\u0650\u0652]?(?:\\W|$)", rest) and re.search("ء[\u064e-\u0650]$", prev):
                har = K                                                       # اَ۬لنِّسَآءِ الَّا، لِلنَّبِےٓءِ انَ
            if wasl and re.match("مَّ(?:\\W|$)|م\u0651\u064eة", rest) and dot == "\u06df":
                w = "أُ" + rest                                            # جَآءَ اُ۟مَّةࣰ
            elif start and (wasl or har or dag):
                w = ("\u0671" if wasl and rest.startswith("ل") else _START[dot] if wasl else "آ" if dag else {F: "أَ", D: "أُ", K: "إِ"}[har]) + rest
            elif wasl:
                if tan and har:
                    t0 = {"\u064b": F, "\u08f0": F, "\u064c": D, "\u08f1": D, "\u064d": K, "\u08f2": K}[tan.group(1)]
                    if rest.startswith("ل\u0651\u064f"):                       # عَاداࣰ اَ۬لُّاول۪يٰ: ʿādal-lūlā
                        out[-2] = prev[:tan.start()] + t0 + "لْ"
                        w = "لُ" + rest[3:]
                    else:
                        out[-2] = prev[:tan.start()] + t0 + "ن" + har
                        w = "\u0671" + rest
                else:
                    w = "\u0671" + rest
            elif har or dag:
                bare = re.search("([%s])\u0651?([\u064e-\u0650\u0652])ا?$" % L, prev)
                if tan and assimilate:
                    t0 = {"\u064b": F, "\u08f0": F, "\u064c": D, "\u08f1": D, "\u064d": K, "\u08f2": K}[tan.group(1)]
                    out[-2:] = [prev[:tan.start()] + t0 + "ن" + (har or F) + ("ا" if dag else "") + rest]
                    prev = out[-1]
                    continue
                if bare and bare.group(1) != "ء" and assimilate:
                    # خَلَوِاْ اِلَيٰ: the waw takes the vowel, its alif is silent
                    out[-2:] = [re.sub("ا$", "", prev) + ("ا" + re.sub("^\u0653?ل(?=[%s]\u0651)" % L, "", rest) if dag else rest)]      # قُلَ آٰلذَّكَرَيْنِ
                    prev = out[-1]
                    continue
                w = ("آ" if dag else {F: "أَ", D: "أُ", K: "إِ"}[har]) + rest
                if bare and not tan and bare.group(1) != "ء":
                    out[-2] = re.sub("[\u064e-\u0650](?=ا?$)", SK, prev)              # مَنَ اٰمَنَ: مَنْ آمَنَ
            elif re.search("ء[\u064e-\u0650]$", prev) and re.match("[%s][%s]" % (L, V), rest) and not rest.startswith("ل"):
                w = "أَ" + rest                                             # جَآءَ امْرُنَا
        out.append(w)
        prev = w
    t = "".join(out).replace("\u06ec", "").replace("\u06ea", "")
    return re.sub("(?<=[\u064e-\u0650])ا(?=[\u064e\u064f])", "أ", t)               # أَوَاَمِنَ، لِاَهَبَ


_PAUSE = "\u0002"      # a pause made from a sign, until the end: the writer's own commas are left as they are


def _stops(t):
    """Pause signs: a pause at م قلى ج and at a saktah; none at صلى لا ∴, where the reading goes on."""
    t = re.sub("(?<=[\u064b\u064c\u064d\u08f0-\u08f2\u064e\u0627\u0646\u0644\u0652\u06e1\u0647])\u06dc(?=[\\s\u06d6-\u06da]|$)", _PAUSE, t)
    t = re.sub("\\s*[\u06d7\u06d8\u06da]", _PAUSE, t)
    return re.sub("(?:\\s*" + _PAUSE + ")+", _PAUSE, t)


# A mushaf's own signs. The dagger alif alone is not one: هٰذَا، ذٰلِكَ، علىٰ are ordinary modern spelling
_QURANIC = re.compile("[\u0610-\u0617\u0656-\u0658\u065c\u065e\u06d6-\u06ed\u08d3-\u08e2\u08f0-\u08f2]|\u0671.*\u0670|\u0670.*\u0671", re.S)
_GAP = "[ \u00a0]{1,2}"              # between two words said together; a line's end or a wide gap is a pause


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


# these are no words in any text (المص and طسم can be), and طه is said by its letters as a man's name too
_NOT_WORDS = re.compile("(?<![%s%s\u0670])(?:كهيعص|عسق|طه)(?![%s%s\u0670])" % (L, V, L, V))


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
    if text.strip(" \t\r\n.:،") in ("المص", "طسم"):              # alone, a sura's first verse; in a sentence, words
        text = _open(text)
    signs = SIGNS.search(text) is not None
    full = vowelled(text)
    if not signs and not full:
        return text
    # the Name written without its shadda (اللهِ، لِلهِ), before anything takes its bare lam for one with a sukun
    text = re.sub("((?:[\u0627\u0671]\u064e?|(?<![%s%s])(?:[\u0648\u0641]\u064e)?\u0644\u0650)[\u06ec\u06ea]?\u0644)\u0644(?=\u0647[%s]*(?:[^%s%s]|$|\u0645))" % (L, V, V, L, V),
                  "\\1\u0644\u0651\u064e", text)
    text = re.sub("(?<![%s%s])((?:[\u0648\u0641]\u064e)?\u0644\u0650\u0644)(?=\u0647\u0650(?:[^%s%s]|$))" % (L, V, L, V), "\\1\u0651\u064e", text)
    # letters and signs joined in one character (what NVDA's Unicode normalization gives) are taken apart
    mushaf = _MUSHAF_SPELLING.search(text) is not None
    quranic = _QURANIC.search(text) is not None
    kfc = re.search("[\u0671\u06e1\u08f0-\u08f2]", text) is not None
    text = text.replace("\u0622", "\u0627\u0653").replace("\u06d3", "\u06d2\u0654")
    # a tanween before hamzat al-wasl, in the mushafs of India and Pakistan: its vowel, and a small n (شَيْئَا ۨاتَّخَذَهَا)
    t = re.sub("([\u064e-\u0650])(\u0654?\u0627?\\s+\u0627?)\u0650?\u06e8", lambda m: _UNTAN[m.group(1)] + m.group(2), text)
    yeh = "\u06d2" in t
    t = re.sub("\u06d6([\u06e5\u06e6])", "\\1\u06d6", t)
    t = _compose(t.replace("\u06d2", "\u064a") if yeh and _NOT_WARSH.search(t) is None else t)
    warsh = _NOT_WARSH.search(t) is None and (yeh or _WARSH.search(t) is not None
                                                  or "بِا\u064e" not in t and _WARSH_ALIF.search(t) is not None and _MUSHAF.search(t) is not None)
    if warsh:
        t = _warsh(t, assimilate)
    # the opening letters, known by their maddas (الٓمٓ): before any other rule can take them for a word
    t = re.sub("(?<=\u0644\u0653\u0645)[\u064e\u0651]+(?=\u0653)", "", t)
    t = re.sub("(?<![%s%s])[\u0627-\u064a\u0651\u0670]{1,5}\u0653[\u0627-\u064a\u0651\u0653\u0670]*(?![%s%s])" % (L, V, L, V),
               lambda m: _open(m.group(0).replace("\u0653", "")) if re.sub("[\u0651\u0653\u0670]", "", m.group(0)) in _OPENING else m.group(0), t)
    t = re.sub("(?<![%s%s])\u0627\u0650(?=\u0644\u064e?\u0670\u0647)" % (L, V), "\u0625\u0650", t)              # اِلٰهِ
    asian = not warsh and "\u0671" not in t and _ASIAN.search(t) is not None
    if asian:
        t = _asian(t)
    t = re.sub("([\u064b\u08f0\u0657])\\s+([\u0649\u0627])(?![%s%s])" % (L, V), "\\1\\2", t)     # هُدࣰ ى، أَحَدࣰ ا in some files
    t = re.sub("\u064e?\u0627([\u064b\u08f0])(?![%s])" % L, "\\1\u0627", t)                    # كِتَاباً: كِتَابًا
    t = re.sub("(?<=[%s])\u064a([\u064b\u08f0])(?![%s])" % (L, L), "\\1\u0649", t)                  # هُديً
    t = re.sub("\u0648\u0653(?=\u0627)", "\u0648", t)                          # قَالُوٓا۟
    # --- letters written and not said: marked with a small circle (Tanzil), or an ordinary sukun (King Fahd Complex)
    t = re.sub("(\u064f\u0648|\u0648[\u0652\u06e1])\u0627[\u06df\u0652](?![%s])" % L, "\\1\u0627", t)     # قَالُوا: as usual
    t = re.sub("[%s]\u06df|\u0627\u0652" % L, "", t)
    if kfc:                                                         # elsewhere يُوْسُفُ and إِيْمَان are a long vowel spelled with its sukun
        t = re.sub("(?<=\u064f)\u0648\u0652(?=[%s])|(?<=\u0625\u0650)\u064a\u0652|(?<=\u064a[\u06e1\u0652])\u064a\u0652" % L, "", t)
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
    t = re.sub("(?<=\u064e)(?:\u0627\u0653|\u0622(?=\u0653))" + ("" if mushaf or warsh or asian else "(?<!بُرَا\u0653)(?<!وَنَا\u0653)(?=[ءئؤ%s]|[%s]\u0651|(?<!و\u0651\u064eا\u0653)(?<!ر\u064eا\u0653)%s(?:[^%s%s]|$))" % (_PAUSE, L, "" if signs else "(?:(?<=[منهذي]\u064eا\u0653)|(?<=\u0651\u064eا\u0653)|(?<=ل\u064eا\u0653)(?<!مَلَا\u0653))", L, V)), "\u0627", t)
    t = re.sub("\u0627\u0653", "\u0622", t).replace("\u0653", "")
    # --- small letters
    t = re.sub("(?<=\u0652)(?:\u06e7\u0650|\u0650\u06e7)", "\u064a\u0650", t)        # يُحْـِۧىَ: yuḥyiya
    t = re.sub("(?<=\u0650)(?:\u06e7\u0651\u0650|\u0651\u0650\u06e7)", "\u064a\u0651\u0650", t)        # وَلِـِّۧىَ
    if waqf:
        t = re.sub("(\u0647[\u064f\u0650])[\u06e5-\u06e7]" + stop, "\\1", t)       # رَبَّهُۥ before a pause: rabbah
        if warsh:
            t = re.sub("(?<=[ب-ن]\u0650)\u06e6" + stop, "", t)            # اِتَّبَعَنِۦ: its long i is said only when going on
    t = t.replace("\u06e5", "\u0648").replace("\u06e8", "\u0646" + SK)
    t = re.sub("[\u06e6\u06e7]", "\u064a", t)
    # --- the dagger alif, and the ى or و it stands on
    t = re.sub("(\u0644[\u064e\u0650]?\u0644\u0651)\u064e?\u0670(?=\u0647)", "\\1\u064e", t)
    t = re.sub("(?<!\u064e)\u0649\u0670(?![%s%s])" % (L, V), "\u0649", t)            # علىٰ، موسىٰ, with no other mark
    t = re.sub("(?<!\u064e)(?:\u0649\u0670(?=[%s])|\u0648\u0670(?=\u0629))" % L, "\u064e\u0627", t)
    t = re.sub("\u064e?\u0670[\u064a\u0649](?![%s%s\u0670])" % (L, V), "\u064e\u0649", t)
    t = re.sub("\u064e?\u0670[\u064a\u0649](?=[%s])" % L, "\u064e\u0627", t)
    t = re.sub("\u0623\u064e\u0627(?=\u0630\u0652)", "\u0623\u064e", t)                  # لَأَا۟ذْبَحَنَّهُ
    if full and quranic:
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
        t = re.sub("([\u064b-\u064d])[\u0627\u0649]?(%s)([\u0644\u0631\u0645\u0646])\u0651" % _GAP,
                   lambda m: _TAN[m.group(1)] + m.group(3) + SK + m.group(2) + m.group(3), t)
        t = re.sub("(?<=[\u064e-\u0650])([\u0628-\u063a\u0641-\u0647])\u0652?(%s)([\u0628-\u0647])\u0651" % _GAP,
                   lambda m: m.group(3) + SK + m.group(2) + m.group(3), t)
        t = re.sub("(?<=[%s])[\u062a\u062f\u0630]\u0652?(?=\u062a\u0651)|(?<=[%s])\u0647\u0652?(?=\u0647\u0651)|(?<=[%s])\u0642\u0652?(?=\u0643\u0651)|(?<=[%s])\u0643\u0652?(?=\u0643\u0651)" % (V, V, V, V), "", t)     # عَاهَدتُّمْ
        t = re.sub("(\u0637\u0652?\u062a)\u0651", "\\1", t)                                    # بَسَطْتَّ
    t = re.sub("(?<![%s%s])([%s])\u0651" % (L, V, L), "\\1", t)
    # --- a consonant left without a mark has a sukun (أَنفُسَكُم): nothing is left for a diacritizer to guess
    t = re.sub("[\u06d6-\u06ed]", "", t)
    if quranic:
        t = fill_sukun(t)
    else:
        # in ordinary spelling only the n and m that such texts leave bare: مِن كُلِّ، إِن كُنتُمْ، تَأْتِيَهُم بَغْتَةً
        def bare_n(m):
            w = re.sub("(?<=[\u064e-\u0650])\u0646(?=[\u062a-\u0643])", "\u0646" + SK, m.group(0))
            return w if complete(w) else m.group(0)                  # not لِنفسِهِ, where more is missing than the sukun
        t = _WORD.sub(bare_n, t)
        t = re.sub("(?<![%s%s])((?:[\u0648\u0641\u0623\u0644\u0628][\u064e\u0650])?(?:[\u0645\u0639\u0623\u0644]\u064e|[\u0645\u0625]\u0650|\u0644\u064e[\u0670\u0627]?\u0643\u0650)\u0646)(?=\\s+[\u0621-\u0626\u0628-\u064a])" % (L, V), "\\1" + SK, t)
        # وَأَذِّن، أَمَّن: a last n without its sukun, in a text whose every other letter is marked
        filled = re.sub("(?<=[\u064e-\u0650])\u0646(?=\\s+[\u0621-\u0626\u0628-\u064a])", "\u0646" + SK, t)
        if filled != t and filled.count(" ") >= 3 and all(done for _, done in _written(filled)):
            t = filled
        t = re.sub("((?:\u0647[\u064f\u0650]|\u0643\u064f|\u062a\u064f)\u0645)(?=\\s+[\u0621-\u0626\u0628-\u064a])", "\\1" + SK, t)
    # --- hamzat al-wasl after a tanween (عَدْنٍ ٱلَّتِي: ʿadnini-llatī), and after لَ (لَٱنفَضُّوا۟ in the ordinary spelling)
    if assimilate:
        t = re.sub("([\u064b-\u064d])[\u0627\u0649]?(?=%s(?:\u0671|\u0627(?![%s])))" % (_GAP, V), lambda m: _TAN[m.group(1)] + "\u0646\u0650", t)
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
            if i == n - 1 and t[m.end():m.end() + 1] == "\u060c":
                continue                                        # already in its pausal form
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
    if not last and re.fullmatch("(?:[\u0648\u0641]\u064e?)?(?:\u0647[\u064f\u0650]|(?:\u0644\u064e\u0642|\u0628\u064e\u0642|\u0631\u064e\u0636|\u0646\u064e\u0633|\u062e\u064e\u0641|\u062e\u064e\u0634|\u062d\u064e\u0638|\u0641\u064e\u0646)\u0650)[\u0648\u064a]", w):
        return False                                                # هُو، لَقِي: the fatha of هُوَ، لَقِيَ is missing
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


# common words that some writers vowel without their shadda (ثُمَ، مُحَمَدٌ): the diacritizer gives it back
_SHADDA = set("ثم حتى كل محمد إلا الذي التي الذين والذي والتي والذين وكل وحتى مدرس المدرس".split())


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
                if old[j][1] and not (bare(old[j][0]) in _SHADDA and "\u0651" not in old[j][0]):
                    out += [after[pos:m.start()], old[j][0]]
                    pos = m.end()
                k = j + 1
                break
    return "".join(out) + after[pos:]
