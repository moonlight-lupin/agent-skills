import json, sys
d = json.load(open(sys.argv[1] if len(sys.argv) > 1 else "src/timeline.json", encoding="utf-8"))
for sc in d["scenes"]:
    print(sc["id"], "[%.2f - %.2f]" % (sc["start"], sc["start"] + sc["frames"] / d["fps"]))
    line = " ".join("%s@%.2f" % (w["text"], sc["start"] + w["t"]) for w in sc["words"])
    print("  " + line)
    print()
