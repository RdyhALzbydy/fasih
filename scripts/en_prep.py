"""English text front end for Fasih's English voices (Bdl, Evan, Arthur, and the English of bilingual voices).

RHVoice's English reads plain words and numbers well; what it misses is what screen readers meet all day:
money, dates, decades, decimals and percentages (the British language drops the point and the percent sign),
abbreviations, keyboard keys, web and e-mail addresses, file names, units and Roman numerals. This module
rewrites those into the words a person would say, before the text reaches the engine. Pure regular
expressions: no measurable latency.
Author: Riad Assoum. License: GPL-3.0 like Fasih."""
import re

ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()
MONTHS = "January February March April May June July August September October November December".split()
ORD = {"one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth", "nine": "ninth", "twelve": "twelfth"}


def words(n):
    """0..999,999 in words, for the places the engine does not handle (years, dates, Roman numerals)."""
    n = int(n)
    if n < 20: return ONES[n]
    if n < 100: return TENS[n // 10] + ("-" + ONES[n % 10] if n % 10 else "")
    if n < 1000: return ONES[n // 100] + " hundred" + (" " + words(n % 100) if n % 100 else "")
    return words(n // 1000) + " thousand" + (" " + words(n % 1000) if n % 1000 else "")


def ordinal(n):
    w = words(n)
    head, _, last = w.rpartition("-") if "-" in w else w.rpartition(" ")
    sep = "-" if "-" in w else " "
    if last in ORD: last = ORD[last]
    elif last.endswith("y"): last = last[:-1] + "ieth"
    else: last += "th"
    return (head + sep if head else "") + last


def year(n):
    """1990 -> nineteen ninety, 2026 -> twenty twenty-six, 2005 -> two thousand five, 1900 -> nineteen hundred."""
    n = int(n)
    if 2000 <= n <= 2009 or n < 1000 or n >= 10000: return words(n)
    hi, lo = divmod(n, 100)
    if lo == 0: return words(hi) + " hundred"
    return words(hi) + " " + ("oh " + ONES[lo] if lo < 10 else words(lo))


def decade(n):
    """1990 -> nineteen nineties, 2000 -> two thousands, 80 -> eighties"""
    n = int(n)
    if n < 100: return TENS[n // 10][:-1] + "ies"
    if n % 100 == 0: return year(n) + "s"
    w = year(n)
    return w[:-1] + "ies"


ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}


def roman(s):
    total, prev = 0, 0
    for c in reversed(s):
        v = ROMAN[c]
        total = total - v if v < prev else total + v
        prev = max(prev, v)
    return total


LETTER_SYMBOLS = {".": "dot", "/": "slash", "\\": "backslash", "-": "dash", "_": "underscore", ":": "colon",
                  "?": "question mark", "=": "equals", "&": "and", "#": "hash", "~": "tilde", "%": "percent",
                  "+": "plus", "@": "at"}
EXT_SAY = {"zip", "exe", "jar", "rar", "pdf", "docx", "doc", "txt", "md", "html", "htm", "css", "js", "py", "json",
           "csv", "png", "jpg", "jpeg", "gif", "mp3", "mp4", "wav", "ogg", "xlsx", "pptx", "xml", "ini", "log", "srt",
           "epub", "apk", "iso", "dll", "bat", "sh", "nvda-addon"}
EXT_WORD = {"zip", "exe", "jar", "rar", "doc", "docx", "gif", "jpeg", "log", "ini", "iso", "bat"}   # said, not spelled


def _spell(s):
    return " ".join(s.upper())


def _url_part(p):
    """one piece between symbols: www and short consonant clusters are spelled, words left to the engine"""
    if p.lower() == "www": return "W W W"
    if len(p) <= 3 and p.isalpha() and not re.search("[aeiouy]", p.lower()): return _spell(p)
    return p


def say_address(s):
    out = []
    m = re.match(r"(https?|ftp)://", s, re.I)
    if m:
        out.append(_spell(m.group(1)) + " colon slash slash")
        s = s[m.end():]
    for piece in re.split(r"([./\\\-_:?=&#~%+@])", s):
        if not piece: continue
        out.append(LETTER_SYMBOLS[piece] if piece in LETTER_SYMBOLS else _url_part(piece))
    return " ".join(out)


def _ext(e):
    e = e.lower()
    if e in EXT_WORD:
        return e
    if "-" in e:
        # nvda-addon: each part on its own (N V D A addon), not one long spelling
        return " ".join(_ext(x) for x in e.split("-") if x)
    return _spell(e) if len(e) <= 4 else e      # pdf, docx: spelled; longer ones are words (addon, sqlite)


KEYS = {"ctrl": "Control", "control": "Control", "alt": "Alt", "shift": "Shift", "del": "Delete", "delete": "Delete",
        "esc": "Escape", "escape": "Escape", "ins": "Insert", "insert": "Insert", "pgup": "Page Up", "pgdn": "Page Down",
        "pageup": "Page Up", "pagedown": "Page Down", "win": "Windows", "windows": "Windows", "cmd": "Command",
        "tab": "Tab", "enter": "Enter", "space": "Space", "home": "Home", "end": "End", "backspace": "Backspace",
        "nvda": "N V D A", "capslock": "Caps Lock", "numpad": "Num Pad", "fn": "F N", "up": "Up", "down": "Down",
        "left": "Left", "right": "Right", "applications": "Applications", "apps": "Applications", "prtsc": "Print Screen"}
UNITS = {"km": "kilometres", "kg": "kilograms", "g": "grams", "mg": "milligrams", "cm": "centimetres", "mm": "millimetres",
         "km/h": "kilometres per hour", "mph": "miles per hour", "mi": "miles", "ft": "feet", "lb": "pounds", "lbs": "pounds",
         "oz": "ounces", "ml": "millilitres", "l": "litres", "kb": "kilobytes", "mb": "megabytes", "gb": "gigabytes",
         "tb": "terabytes", "kbps": "kilobits per second", "mbps": "megabits per second", "ghz": "gigahertz",
         "mhz": "megahertz", "khz": "kilohertz", "hz": "hertz", "ms": "milliseconds", "°c": "degrees Celsius",
         "°f": "degrees Fahrenheit", "mah": "milliamp hours", "w": "watts", "kw": "kilowatts", "v": "volts"}
UNITS_ONE = {"kilometres": "kilometre", "kilograms": "kilogram", "grams": "gram", "milligrams": "milligram",
             "centimetres": "centimetre", "millimetres": "millimetre", "miles": "mile", "feet": "foot", "pounds": "pound",
             "ounces": "ounce", "millilitres": "millilitre", "litres": "litre", "kilobytes": "kilobyte", "megabytes": "megabyte",
             "gigabytes": "gigabyte", "terabytes": "terabyte", "hertz": "hertz", "milliseconds": "millisecond",
             "degrees Celsius": "degree Celsius", "degrees Fahrenheit": "degree Fahrenheit", "watts": "watt",
             "kilowatts": "kilowatt", "volts": "volt"}
ABBR = [(r"\bDr\.(?=\s+[A-Z])", "Doctor"), (r"\bProf\.(?=\s+[A-Z])", "Professor"), (r"\bMrs\.", "Missus"),
        (r"\bMs\.(?=\s+[A-Z])", "Miz"), (r"\bJr\.", "Junior"), (r"\bSr\.", "Senior"), (r"\bvs\.?(?=\s)", "versus"),
        (r"\bapprox\.", "approximately"), (r"\b[Nn]o\.\s?(?=\d)", "number "), (r"\be\.g\.", "for example"),
        (r"\bi\.e\.", "that is"), (r"\bSt\.(?=\s+[A-Z])", "Saint"), (r"\bAve\.", "Avenue"), (r"\bDept\.", "Department"),
        (r"\bFig\.\s?(?=\d)", "figure "), (r"\bVol\.\s?(?=\d)", "volume "), (r"\bpp\.\s?(?=\d)", "pages "),
        (r"\bp\.\s?(?=\d)", "page "), (r"\bca\.\s?(?=\d)", "circa "), (r"\betc\.?", "et cetera")]
REGNAL = ("Henry|Louis|Elizabeth|George|Edward|Charles|James|William|Richard|John|Pope|King|Queen|Pius|Leo|Benedict|"
          "Gregory|Peter|Philip|Frederick|Napoleon|Mary|Anne|Victoria|Ramses|Mehmed|Suleiman|Selim|Murad|Alexander|Nicholas")
COUNTED = "War|Chapter|Part|Volume|Book|Act|Scene|Section|Phase|Episode|Season|Article|Appendix|Unit|Level|Grade"
CURR = {"$": ("dollar", "dollars", "cent", "cents"), "£": ("pound", "pounds", "penny", "pence"),
        "€": ("euro", "euros", "cent", "cents"), "¥": ("yen", "yen", "", "")}


def _money(sym, whole, frac):
    """2.2: an amount is never deleted or scaled: £0.00 is zero pounds, ¥0.50 is zero point five yen (the yen has no
    minor unit), and a comma before exactly two final digits (2,50 €) is a decimal comma, not thousands."""
    one, many, sub1, subn = CURR[sym]
    if frac is None and re.fullmatch(r"\d{1,3},\d{2}", whole):
        whole, frac = whole.split(",")
    whole = whole.replace(",", "")
    w = int(whole) if whole else 0
    f = int(frac.ljust(2, "0")[:2]) if frac else 0
    if not sub1:                          # no minor unit: the decimal is read as a decimal
        num = str(w) + ((" point " + " ".join(frac.rstrip("0"))) if frac and int(frac) else "")
        return f"{num} {one if (w == 1 and not f) else many}"
    out = []
    if w or not f: out.append(f"{w} {one if w == 1 else many}")
    if f:
        out.append(f"{f} {sub1 if f == 1 else subn}")
    return " and ".join(out)


def prepare(text, day_first=True, homographs=False):
    """day_first: 04/12/2026 is 4 December (Britain, the Arab world); False for the American month first.
    homographs: write the reading of words spelled alike (en_homographs.py), only for a language whose lexicon has the keys."""
    t = text
    # web and e-mail addresses, Windows paths, file names
    t = re.sub(r"(?:(?:https?|ftp)://|www\.)[^\s<>\"]+[^\s<>\".,;:!?)]", lambda m: say_address(m.group(0)), t, flags=re.I)
    t = re.sub(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b", lambda m: say_address(m.group(0)), t)
    t = re.sub(r"\b([A-Za-z]):\\((?:[^\\\s]+\\?)*)", lambda m: m.group(1).upper() + " colon backslash " +
               " backslash ".join(x for x in m.group(2).split("\\") if x), t)
    t = re.sub(r"\b([\w-]+)\.(" + "|".join(sorted(EXT_SAY, key=len, reverse=True)) + r")\b",
               lambda m: m.group(1) + " dot " + _ext(m.group(2)), t, flags=re.I)
    # keyboard shortcuts: Ctrl+Alt+Del, Alt+F4, NVDA+Shift+B
    def keys(m):
        parts = re.split(r"\s*\+\s*", m.group(0))
        return " ".join(KEYS.get(p.lower(), re.sub(r"^F(\d{1,2})$", lambda f: "F " + words(f.group(1)), p)) for p in parts)
    t = re.sub(r"\b(?:[A-Za-z]+\d*\s*\+\s*)+[A-Za-z0-9]+\b", lambda m: keys(m) if any(
        p.lower() in KEYS for p in re.split(r"\s*\+\s*", m.group(0))) else m.group(0), t)
    t = re.sub(r"\bCtrl\b", "Control", t)
    # abbreviations
    for pat, rep in ABBR:
        t = re.sub(pat, rep, t)
    # money: $12.50, £5, €1,000, 12.50 €
    t = re.sub(r"([$£€¥])\s?(\d[\d,]*)(?:\.(\d+))?\b", lambda m: _money(m.group(1), m.group(2), m.group(3)), t)
    t = re.sub(r"\b(\d[\d,]*)(?:\.(\d{1,2}))?\s?([€$£¥])", lambda m: _money(m.group(3), m.group(1), m.group(2)), t)
    # dates: 2026-12-04, 04/12/2026, 12/04/2026 (American)
    def date(d, mo, y):
        d, mo = int(d), int(mo)
        if not (1 <= mo <= 12 and 1 <= d <= 31): return None
        import calendar
        if d > calendar.monthrange(int(y), mo)[1]: return None      # 2.2: 31/02 and 29/02/2025 are not dates
        return f"{MONTHS[mo - 1]} {ordinal(d)}, {year(y)}" if not day_first else f"the {ordinal(d)} of {MONTHS[mo - 1]} {year(y)}"
    t = re.sub(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", lambda m: date(m.group(3), m.group(2), m.group(1)) or m.group(0), t)
    def slash(m):
        a, b, y = int(m.group(1)), int(m.group(2)), m.group(3)
        if len(y) == 2: y = "20" + y if int(y) < 50 else "19" + y
        if day_first and b > 12 >= a or (not day_first and a <= 12): d, mo = (b, a)
        else: d, mo = (a, b)
        return date(d, mo, y) or m.group(0)
    t = re.sub(r"\b(\d{1,2})[/.](\d{1,2})[/.](\d{4}|\d{2})\b", slash, t)
    # 2.22: ordinals (1st, 22nd, 103rd) when the ending fits the number; a bilingual voice said "one st"
    def ordnum(m):
        n, suf = int(m.group(1).replace(",", "")), m.group(2).lower()
        want = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
        return ordinal(n) if suf == want and n < 1000000 else m.group(0)
    t = re.sub(r"\b(\d{1,3}(?:,\d{3})|\d{1,6})(st|nd|rd|th|ST|ND|RD|TH)\b", ordnum, t)
    # 2.22: clock times (10:45, 3:05 pm, 9:00 a.m.); a bilingual voice read them in pieces
    def clock(m):
        h, mi, ap = int(m.group(1)), int(m.group(2)), m.group(3)
        if mi == 0:
            said = words(h) + (" o'clock" if not ap and h <= 12 else " hundred" if not ap else "")
        else:
            said = words(h) + " " + ("oh " + ONES[mi] if mi < 10 else words(mi))
        # 2.23: the dot of AM. / p.m. that ends the sentence stays a full stop, or the sentence ran into the next
        end = "." if ap and m.group(0).endswith(".") and re.match(r"\s*(?:$|[A-Z\"'(\u2018\u201c])", m.string[m.end():]) else ""
        return said + (" " + ap[0].upper() + " M" if ap else "") + end
    t = re.sub(r"(?<![\d:.])([01]?\d|2[0-3]):([0-5]\d)(?![\d:])(?:\s?([AaPp])\.?\s?[Mm]\.?(?![A-Za-z]))?", clock, t)
    # 2.22: short weekday and month names in dates (Mon, 5 Jan; Fri. Dec 18; Mon-Fri): the dictionary said "mohn" and "deck"
    dot = r"(?:\.(?=,|\s*\d|\s+[a-z]))?"     # an abbreviation's full stop, kept where it ends a sentence
    mon = r"(Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept?|Oct|Nov|Dec)"
    full = dict(zip("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), MONTHS)); full["Sept"] = "September"
    t = re.sub(r"\b" + mon + r"\.?(?=\s+\d)", lambda m: full[m.group(1)], t)
    t = re.sub(r"(?<=\d)(\s+)" + mon + r"\b" + dot, lambda m: m.group(1) + full[m.group(2)], t)
    days = {"Mon": "Monday", "Tue": "Tuesday", "Tues": "Tuesday", "Wed": "Wednesday", "Thu": "Thursday", "Thur": "Thursday",
            "Thurs": "Thursday", "Fri": "Friday", "Sat": "Saturday", "Sun": "Sunday"}
    day = r"(Mon|Tues?|Wed|Thu(?:rs?)?|Fri|Sat|Sun)"
    t = re.sub(r"\b" + day + r"\.?(?=,?\s*(?:\d|(?:" + "|".join(MONTHS) + r")\b))", lambda m: days[m.group(1)], t)
    t = re.sub(r"\b" + day + r"\.?(\s*(?:-|\u2013|to|through)\s*)" + day + r"\b" + dot,
               lambda m: days[m.group(1)] + (" to " if m.group(2).strip() in ("-", "\u2013") else m.group(2)) + days[m.group(3)], t)
    t = re.sub(r"\b(Tues?|Thu(?:rs?)?|Fri)\b" + dot, lambda m: days[m.group(1)], t)
    for _ in range(2):      # Mon, Wed and Sat in a list of days
        t = re.sub(r"(day(?:,| and| or|, and|, or)\s+)(Mon|Wed|Sat|Sun)\b" + dot, lambda m: m.group(1) + days[m.group(2)], t)
    # a year after a month (December 2026, December 16, 2026, 16 December 2026) is said as a year
    t = re.sub(r"\b(" + "|".join(MONTHS) + r")(\s+\d{1,2}(?:st|nd|rd|th)?,?|,)?\s+(1[1-9]\d\d|20\d\d)\b(?![\d:.,]\d)",
               lambda m: m.group(1) + (m.group(2) or "") + " " + year(m.group(3)), t)
    # decades and years
    t = re.sub(r"\b(1[1-9]\d0|20[0-9]0)s\b", lambda m: decade(m.group(1)), t)
    t = re.sub(r"(?:'|\b)([2-9]0)s\b", lambda m: decade(m.group(1)), t)
    t = re.sub(r"\b(in|since|by|until|till|from|to|of|year|before|after|around|circa|during|early|late|mid|summer|winter|spring|autumn|fall)\s+(1[1-9]\d\d|20[1-9]\d)\b(?!\s*(?:%|percent|[a-z]))",
               lambda m: m.group(1) + " " + year(m.group(2)), t, flags=re.I)
    t = re.sub(r"\b(1[1-9]\d\d|20\d\d)\s*(BC|BCE|AD|CE)\b", lambda m: year(m.group(1)) + " " + _spell(m.group(2)), t)
    # Roman numerals: World War II, Chapter IV, Henry VIII, Louis XIV
    t = re.sub(r"\b(" + COUNTED + r")\s+([IVXLC]{1,6})\b", lambda m: m.group(1) + " " + words(roman(m.group(2))), t)
    t = re.sub(r"\b(" + REGNAL + r")\s+([IVXLC]{1,6})\b", lambda m: m.group(1) + " the " + ordinal(roman(m.group(2))), t)
    # numbers: percentages, decimals, IP-style dotted numbers
    t = re.sub(r"(\d)\s?%", r"\1 percent", t)
    # 2.2: also right after a letter (v1.12.20 is a version, not 1.12 point 2 0)
    t = re.sub(r"(?<![\d.])(\d+)\.(\d+)\.(\d+)(?:\.(\d+))?\b", lambda m: " dot ".join(g for g in m.groups() if g), t)
    t = re.sub(r"\b(\d+)\.(\d+)\b", lambda m: m.group(1) + " point " + " ".join(m.group(2)), t)
    # units after a number
    def unit(m):
        n, u = m.group(1), UNITS[m.group(2).lower()]
        if n.replace(",", "") == "1": u = UNITS_ONE.get(u, u)
        return n + " " + u
    t = re.sub(r"\b(\d[\d,]*)\s?(km/h|°[CF]|" + "|".join(sorted((k for k in UNITS if not k.startswith(("°", "km/"))), key=len, reverse=True)) + r")(?![\w/])",
               unit, t, flags=re.I)
    # symbols between words
    t = re.sub(r"(?<=\w)\s*&\s*(?=\w)", " and ", t)
    t = re.sub(r"(?<![\w.])@(?=\w)", "at ", t)
    t = re.sub(r"(?<![\w&])#(?=[A-Za-z])", "hashtag ", t)
    if homographs:
        try:
            from . import en_homographs
        except ImportError:
            import en_homographs
        t = en_homographs.disambiguate(t)
    # identifiers: snake_case and camelCase are read as separate words
    t = re.sub(r"(?<=[A-Za-z])_(?=[A-Za-z])", " ", t)
    t = re.sub(r"\b([a-z]+)((?:[A-Z][a-z]+){1,})\b", lambda m: m.group(1) + re.sub(r"([A-Z])", r" \1", m.group(2)) if len(m.group(1)) > 2 else m.group(0), t)
    return t


if __name__ == "__main__":
    import sys
    for line in sys.stdin:
        print(prepare(line.rstrip("\n")))
