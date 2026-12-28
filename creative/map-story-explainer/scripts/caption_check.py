import json, re

d = json.load(open("src/timeline.json", encoding="utf-8"))
norm = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())
MAX = 34


def tokens(sc):
    src = sc["text"].split()
    cores = [norm(t) for t in src]
    out, j = [], 0
    for w in sc["words"]:
        core = norm(w["text"])
        k = j
        while k < len(src) and cores[k] != core:
            k += 1
        if k < len(src):
            out.append((src[k], sc["start"] + w["t"], sc["start"] + w["t"] + max(w["d"], 0.12)))
            j = k + 1
        else:
            out.append((w["text"], sc["start"] + w["t"], sc["start"] + w["t"] + max(w["d"], 0.12)))
    return out, len(src), len(sc["words"])


for sc in d["scenes"]:
    toks, ns, nw = tokens(sc)
    lines, cur, ln = [], [], 0
    for t in toks:
        add = (1 if cur else 0) + len(t[0])
        if cur and ln + add > MAX:
            lines.append(cur)
            cur, ln = [], 0
        cur.append(t)
        ln += (1 if len(cur) > 1 else 0) + len(t[0])
    if cur:
        lines.append(cur)
    print(sc["id"], "src", ns, "words", nw, "match", ns == nw)
    for i in range(0, len(lines), 2):
        page = lines[i : i + 2]
        txt = " / ".join(" ".join(w[0] for w in line) for line in page)
        width = max(len(" ".join(w[0] for w in line)) for line in page)
        print("   [%6.2f-%6.2f] (%2d) %s" % (page[0][0][1] - 0.12, (page[1][-1][2] if len(page) > 1 else page[0][-1][2]) + 0.55, width, txt))
