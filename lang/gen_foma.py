"""Generate the foma sources for the Arabic RHVoice language.

Input to the engine is FULLY DIACRITIZED Arabic (Rawi runs upstream).
One extra convention from our preprocessing: a word-initial hamzat al-wasl that
is preceded by another word in the same phrase is written as U+0671 (alef wasla)
so it is dropped (connected speech); a plain bare alif at phrase start is read
with a glottal stop.

Phone set (ASCII, no trailing digits): see phonemes.xml.
Author: Riad Assoum. License: LGPL-2.1+ like RHVoice.
"""
import os, sys, re

OUT = sys.argv[1] if len(sys.argv) > 1 else "src"
os.makedirs(OUT, exist_ok=True)

def q(ch):  # foma-quote a single symbol
    return '"' + ch + '"'

# --- letters ---------------------------------------------------------------
HAMZA, ALEF_MADDA, ALEF_HAMZA, WAW_HAMZA, ALEF_HAMZA_BELOW, YEH_HAMZA = "ءآأؤإئ"
ALEF, TEH_MARBUTA, ALEF_MAQSURA, WASLA, TATWEEL = "ا", "ة", "ى", "ٱ", "ـ"
WAW, YEH, LAM, HEH = "و", "ي", "ل", "ه"
FATHATAN, DAMMATAN, KASRATAN, FATHA, DAMMA, KASRA, SHADDA, SUKUN = (chr(c) for c in range(0x064B, 0x0653))
DAGGER = "ٰ"

CONS = {  # consonant letter -> phone
    "ب": "b", "ت": "t", "ث": "th", "ج": "j", "ح": "H", "خ": "x",
    "د": "d", "ذ": "dh", "ر": "r", "ز": "z", "س": "s", "ش": "sh",
    "ص": "S", "ض": "D", "ط": "T", "ظ": "Z", "ع": "E", "غ": "g",
    "ف": "f", "ق": "q", "ك": "k", LAM: "l", "م": "m", "ن": "n",
    HEH: "h", WAW: "w", YEH: "y",
    HAMZA: "Q", ALEF_HAMZA: "Q", WAW_HAMZA: "Q", ALEF_HAMZA_BELOW: "Q", YEH_HAMZA: "Q",
    "ڤ": "v", "پ": "p", "گ": "G", "چ": "ch",  # loan letters
}
SUN = ["ت", "ث", "د", "ذ", "ر", "ز", "س", "ش",
       "ص", "ض", "ط", "ظ", LAM, "ن"]
PREFIX = ["و", "ف", "ب", "ك"]  # wa- fa- bi- ka- before al-
SHORT = [FATHA, DAMMA, KASRA]
MARKS = [FATHATAN, DAMMATAN, KASRATAN, FATHA, DAMMA, KASRA, SHADDA, SUKUN, DAGGER]
ALL_LETTERS = list(CONS) + [ALEF, ALEF_MADDA, TEH_MARBUTA, ALEF_MAQSURA, WASLA]

def alt(xs):
    return "[" + " | ".join(q(x) for x in xs) + "]"

def w(name, text):
    text = re.sub(r"((?:define \w+)|regex)\n", r"\1 ", text)
    with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
        f.write(text)

# --- alphabet.foma (shared) -------------------------------------------------
w("alphabet.foma", f"""# Arabic alphabet definitions
define Mark {alt(MARKS)} ;
define ShortV {alt(SHORT)} ;
define Cons {alt(list(CONS))} ;
define SunCons {alt(SUN)} ;
define PrefixC {alt(PREFIX)} ;
define Letter {alt(ALL_LETTERS)} ;
define Grapheme Letter | Mark | {q(TATWEEL)} ;
""")

# --- g2p.foma ----------------------------------------------------------------
pairs_sh = " | ".join(f'[{q(c)} {q(SHADDA)}]:["{p}" "{p}"]' for c, p in CONS.items())
single = " | ".join(f'{q(c)}:"{p}"' for c, p in CONS.items())
F, D, K, SH, S0 = q(FATHA), q(DAMMA), q(KASRA), q(SHADDA), q(SUKUN)
g2p = f"""# Arabic grapheme-to-phoneme rules for fully diacritized text.
source alphabet.foma

# 0. tidy: drop tatweel, put shadda before its vowel mark
define Tidy [{q(TATWEEL)} -> 0] .o.
  [[{alt([FATHA, DAMMA, KASRA, FATHATAN, DAMMATAN, KASRATAN, DAGGER])} {SH}] @-> {SH} ... || _ ] ;
# the second rule above inserts a shadda before the vowel; remove the original trailing one
define DedupShadda [{SH} -> 0 || {SH} Mark _ ] ;

# 0b. hidden long vowels written without dagger alif (lexical), silent waw
# 2.23 (B6): the lām of لِ is a prefix too. The lexical dagger-alif words (هَذَا، ذَلِكَ، لَكِنَّ) lost their
# long ā after it (لِذَلِكَ read lidhalika, لِهَذَا read lihadhaa) because only و ف ب ك were listed.
define P [(PrefixC | {q(LAM)}) ShortV] ;
define Lex
  [ [..] -> {K} || {q(ALEF_HAMZA_BELOW)} _ [\\Mark | .#.] ] .o.
  [ [..] -> {F} || {q(ALEF_HAMZA)} _ [\\Mark | .#.] ] .o.
  [ [..] -> {q(DAGGER)} || .#. (P) {q(HEH)} {F} _ ["\u0630" \\{SH} | "\u0624"] ] .o.
  [ [..] -> {q(DAGGER)} || .#. (P) {q(HEH)} {F} _ "\u0643" {F} "\u0630" ] .o.
  [ [..] -> {q(DAGGER)} || .#. (P) "\u0630" {F} _ {q(LAM)} {K} "\u0643" ] .o.
  [ [..] -> {q(DAGGER)} || .#. (P) "\u0643" {F} "\u0630" {F} _ {q(LAM)} {K} "\u0643" ] .o.
  [ [..] -> {q(DAGGER)} || .#. (P) {q(LAM)} {F} _ "\u0643" {K} "\u0646" ] .o.
  [ [..] -> {q(DAGGER)} || "\u0631" {SH} {F} "\u062D" {S0} "\u0645" {F} _ "\u0646" ] .o.
  [ [..] -> {q(DAGGER)} || .#. (P) {q(ALEF_HAMZA_BELOW)} ({K}) {q(LAM)} {F} _ {q(HEH)} ] .o.
  # 2.23 (B8): the same word under the article (الْإِلَه, read QalQilaah without it) - the rule above is
  # anchored at .#. and a prefix, so the article blocked it
  [ [..] -> {q(DAGGER)} || .#. (P) ({q(ALEF)}) {q(LAM)} [{S0} | {K}] {q(ALEF_HAMZA_BELOW)} ({K}) {q(LAM)} {F} _ {q(HEH)} ] .o.
  [ [..] -> {q(DAGGER)} || "\u0633" ({SH}) {F} "\u0645" {F} _ {q(WAW)} {F} {q(ALEF)} "\u062A" ] .o.
  [ [..] -> {q(DAGGER)} || .#. (P) {q(ALEF_HAMZA)} {D} {q(WAW)} {q(LAM)} {F} _ {q(YEH_HAMZA)} ] .o.
  [ [..] -> {q(WAW)} || "\u062F" {F} {q(ALEF)} {q(WAW)} {D} _ "\u062F" .#. ] .o.
  [ {q(WAW)} -> 0 || .#. (P) {q(ALEF_HAMZA)} {D} _ {q(LAM)} ShortV ({q(DAGGER)}) [{q(WAW)} | {q(YEH)} | {q(YEH_HAMZA)}] ] .o.
  # 2.23: the oath's ta before the name of God (تَاللَّه): its alif and the article's lam are silent, as after wa-, fa-, bi- and ka-; only
  # here, since ta- is no prefix before any other word with the article (تَالْكِتَاب would have lost its alif too)
  [ [{q(ALEF)} {q(LAM)}] -> 0 || .#. "\u062A" {F} _ {q(LAM)} {SH} ({F}) ({q(DAGGER)}) ({q(ALEF)}) {q(HEH)} ] .o.
  # 2.23: the final fatha of اللهم is part of the word, not a case ending, and the pause removes it, so it is
  # optional here and the pausal form keeps its long a
  [ {F} -> "aa" || {q(LAM)} {SH} _ {q(HEH)} {D} "\u0645" {SH} ({F}) .#. ] ;

# 1. hamzat al-wasl / definite article
# 2.2: the article's alif after a prefix is silent only before the article's lam (with a sukun, or before the letter it
# joins, its shadda, or the kasra it takes before another wasla: وَالْكِتَاب، بِالشَّمْس، بِالَّتِي، بِالِاجْتِمَاع); وَالِد and
# بَالِغ keep their long a (they were read walid and balig)
define ArtLam [{q(LAM)} [{S0} | {SH} | Cons | {K} [{q(ALEF)} | {q(WASLA)} | {q(ALEF_HAMZA_BELOW)}]]] ;
define Wasl
  [[{q(ALEF)} ShortV] -> 0 || .#. PrefixC ShortV _ ArtLam ] .o.
  [{q(WASLA)} -> 0 || .#. _ ] .o.
  [{q(WASLA)} -> 0 || .#. PrefixC ShortV _ ] .o.
  [{q(ALEF)} -> 0 || .#. PrefixC ShortV _ ArtLam ] .o.
  [{q(ALEF)} -> 0 || .#. PrefixC ShortV PrefixC ShortV _ ArtLam ] .o.
  # 2.2: a wasla after two prefixes (وَبِٱلْكِتَاب، فَبِٱللَّه، وَكَٱلْبَيْت) or after a prefix left without its vowel
  # (ووَٱللَّه) is silent too, and with it the article's lam before the letter it joins; it was left in the
  # pronunciation, the engine could not say the word, and the word, or with a comma after it the whole sentence, was lost
  [[{q(WASLA)} {q(LAM)}] -> 0 || _ Cons {SH} ] .o.
  [{q(WASLA)} -> 0 ] .o.
  [{q(ALEF)} -> "Q" || .#. _ Mark ] .o.
  [{q(ALEF)} -> ["Q" "a"] || .#. _ {q(LAM)} ] .o.
  [{q(ALEF)} -> ["Q" "i"] || .#. _ ] .o.
  # 2.23 (B2): a stem's hamzat al-wasl, after a prefix or after the article's lam. The rules above delete
  # only the article's own wasl alif; a stem's (بِاسْمٍ، وَابْنٌ) or one after the article lam
  # (الِاسْتِخْدَام، بِالِاجْتِمَاع) fell through to alef -> "aa" and was read as a long vowel. They run
  # last so the article rules still see the alef they key on.
  # This rule covers the article's lam and the لِ prefix, which take kasra only before a wasl alif, so
  # ل ِ ا is wasl wherever it stands: 135 of the 143 words the audit adjudicated, and no counterexample in
  # either corpus. A wasl alif that starts a stem after و/ف/ب/ك (بِاسْمٍ، وَابْنٌ، فَاعْمَلْ) needs a second
  # rule keyed on the cluster that follows the alef; it is measured and reported separately because it
  # cannot be told from a loanword's long ā (بَانْك، كَانْغَارُو) by any rule, only by a lexicon.
  [{q(ALEF)} -> 0 || {q(LAM)} {K} _ ] ;

# 2. sun letters: unmarked lam of the article before a doubled consonant is silent
# 2.23 (B5): two more left contexts for the article's lam before a sun letter: after a geminate lām
# (لِّلنَّاسِ) and after the لِ prefix with a prefix in front of it (وَلِلرَّسُولِ). Both left the lam
# unassimilated (l l i l n n aa s i, w a l i l r r ...).
# 3.0: and after يَا written joined to the article (يَاللَّه): its lam was read too, three lams (y aa l l l aa h).
define SunLam
  [{q(LAM)} -> 0 || [.#. "Q" "a" | .#. "Q" ShortV | .#. | .#. PrefixC ShortV | .#. PrefixC ShortV PrefixC ShortV | .#. {q(LAM)} {K} | .#. {q(LAM)} {SH} {K} | .#. PrefixC ShortV {q(LAM)} {K} | .#. "ي" {F} "ا"] _ Cons {SH} ] ;

# 3. the name of God: (al)lah / lillah -> l l aa h
# 3.1: only after its two written lams (اللَّه، لِلَّه), before the article's lam is taken out: any word ending in ـلَّهُ had the
# long vowel of the Name (كُلَّهُ, لَعَلَّهُ were read kullaahu, laʿallaahu)
define Allah [{F} -> "aa" || {q(LAM)} ({K}|{S0}|{F}) {q(LAM)} {SH} _ {q(HEH)} Mark* .#. ] ;

# 4. long vowels and silent letters
define LongV
  # 2.23 (B3): a dagger alif that sits on a letter already pronounced long, or on a silent waw. In the
  # Uthmani spelling مُوسَىٰ، أَدْرَىٰكَ write the long ā with a maqsura plus a dagger, and الصَّلَوٰة،
  # الزَّكَوٰة write it with a silent waw plus a dagger. The maqsura rule below turned fatha+maqsura into one
  # "aa" and left the dagger standing, which the dagger rule then read as a second "aa" (muusaaaa); the waw
  # was read as a consonant and the dagger added a long vowel after it (aS Sala w aa t u).
  [{q(ALEF_MAQSURA)} -> 0 || _ {q(DAGGER)} ] .o.
  [{q(WAW)} -> 0 || {F} _ {q(DAGGER)} ] .o.
  # the Uthmani spelling الرِّبَوٰا writes the long ā twice, as وٰ plus an alef; the dagger rule has already
  # made the "aa", so a bare alef directly after a dagger is silent
  [{q(ALEF)} -> 0 || {q(DAGGER)} _ ] .o.
  # 2.23 (B4): in the Uthmani script final yāʾ is written with a maqsura (هِىَ، فِى، ٱلَّذِى، ٱلنَّبِىِّ،
  # يُحْىِ). A maqsura that carries a vowel mark, or that follows kasra, is that yāʾ and not a long ā; it is
  # written back as a yeh so the consonant rules below handle its shadda and its vowel. Outside the Uthmani
  # script ى never carries a vowel and never follows kasra, so modern text is untouched.
  [{q(ALEF_MAQSURA)} -> {q(YEH)} || _ Mark ] .o.
  [{q(ALEF_MAQSURA)} -> {q(YEH)} || {K} _ ] .o.
  [{q(ALEF)} -> 0 || {q(FATHATAN)} _ ] .o.
  [{q(ALEF)} -> 0 || {q(FATHATAN)} {q(ALEF_MAQSURA)} _ ] .o.
  [{q(ALEF_MAQSURA)} -> 0 || {q(FATHATAN)} _ ] .o.
  [{q(ALEF)} -> 0 || [{D} {q(WAW)} | {q(WAW)} {S0}] _ .#. ] .o.
  # 2.23: the glide rules run BEFORE the fatha+alef merge. Their test is "this waw/yeh carries no mark of
  # its own", and after the merge the mark is gone, so a vocalic glide (سِيَاسَة، يُوَافِق، مُوَاصَلَة، سُورِيَا)
  # was read as a long vowel and the glide was lost: siiaasah, yuuaafiq, muuaaSalah, suuriiaa.
  # The dagger-alif rule stays AHEAD of them: it also removes a mark the guard reads, and moving it after them
  # changes how a glide followed by a dagger alif behaves. Keeping it first confines the reorder to the
  # fatha+alef/maqsura class exactly (proved by an exhaustive differential over 576,288 inputs).
  [[({F}) {q(DAGGER)}] @-> "aa" ] .o.
  # 2.23 (B7): a sukun written on a madd letter (يَقُوْلُ، فِيْهِ) is a spelling convention, not a consonant:
  # the letter is still the long vowel. The guard now accepts an optional sukun before the non-mark.
  [[{D} {q(WAW)}] -> "uu" || _ [{S0} [\\[Mark] | .#.] | \\[Mark] | .#.] ] .o.
  # 3.1: a yeh whose own damma has just become a long u with the waw after it (بِيُوت، لِيُوسُف، سِينَارِيُو) is a consonant
  [[{K} {q(YEH)}] -> "ii" || _ [{S0} [\\[Mark] | .#.] | \\[Mark | "uu"] | .#.] ] .o.
  [[{F} {q(ALEF)}] -> "aa" ] .o.
  [[{F} {q(ALEF_MAQSURA)}] -> "aa" ] .o.
  [{q(ALEF_MADDA)} -> ["Q" "aa"] ] .o.
  [{q(ALEF)} -> "aa" ] .o.
  [{q(ALEF_MAQSURA)} -> "aa" ] ;

# 5. teh marbuta: t before a vowel, h at a pause
define TaaMarbuta [{q(TEH_MARBUTA)} -> "t" || _ Mark ] .o. [{q(TEH_MARBUTA)} -> "h"] ;

# 6. consonants (shadda doubles), then vowel marks
define Consonants [ {pairs_sh} ] @-> || _ ;
define Singles [ {single} ] @-> || _ ;
define Vowels
  [{F} -> "a"] .o. [{D} -> "u"] .o. [{K} -> "i"] .o.
  [{q(FATHATAN)} -> ["a" "n"]] .o. [{q(DAMMATAN)} -> ["u" "n"]] .o. [{q(KASRATAN)} -> ["i" "n"]] .o.
  [[{S0} | {SH}] -> 0] ;

define G2P Tidy .o. DedupShadda .o. Lex .o. Allah .o. Wasl .o. SunLam .o. LongV .o. TaaMarbuta
  .o. Consonants .o. Singles .o. Vowels ;
regex G2P ;
"""
w("g2p.foma", g2p)

exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'gen_rest.py'),encoding='utf-8').read())
print("written to", OUT)
