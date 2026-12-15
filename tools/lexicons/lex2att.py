"""word<TAB>phones lexicon -> AT&T transducer (a letter trie, the phones on an epsilon path after the last letter),
for RHVoice's att2bin. usage: lex2att.py lexicon.tsv out.att
2.22: the transducer comes out minimal (equal endings shared), so foma's minimize step is no longer needed; a phone
with a stress the voices do not know (anything but 0 or 1 on a vowel) is refused, since such a word is said wrongly."""
import re, sys
lex = {}
bad = []
for line in open(sys.argv[1], encoding="utf-8"):
    w, p = line.rstrip("\n").split("\t")
    ph = p.split()
    if any(re.fullmatch(r"[a-z]+[2-9]", x) for x in ph):
        bad.append(line.strip())
    lex.setdefault(w, ph)
if bad:
    sys.exit("stress other than 0 or 1 (RHVoice's English knows two levels):\n" + "\n".join(bad[:20]))

# a trie over (input, output) pairs: node = [final, {label: node}]
root = [False, {}]
for word, ph in lex.items():
    node = root
    for lab in [(ch, "@0@") for ch in word] + [("@0@", p) for p in ph]:
        node = node[1].setdefault(lab, [False, {}])
    node[0] = True

# bottom-up: each node gets the id of the first equal node seen (same finality, same arcs to the same ids)
ids, arcs, finals, register = {}, [], [], {}
stack = [(root, False)]
while stack:
    node, done = stack.pop()
    if id(node) in ids:
        continue
    if not done:
        stack.append((node, True))
        stack.extend((c, False) for c in node[1].values() if id(c) not in ids)
        continue
    sig = (node[0], tuple(sorted((lab, ids[id(c)]) for lab, c in node[1].items())))
    if sig not in register:
        register[sig] = len(register)
    ids[id(node)] = register[sig]
# number the states from the root, which att2bin takes as state 0
order = {ids[id(root)]: 0}
for sig, s in sorted(register.items(), key=lambda kv: kv[1]):
    order.setdefault(s, len(order))
with open(sys.argv[2], "w", encoding="utf-8") as f:
    for (final, out), s in sorted(register.items(), key=lambda kv: order[kv[1]]):
        for (i, o), d in out:
            f.write("%d\t%d\t%s\t%s\n" % (order[s], order[d], i, o))
    for (final, out), s in register.items():
        if final:
            f.write("%d\n" % order[s])
print(len(lex), "words", len(register), "states", file=sys.stderr)
