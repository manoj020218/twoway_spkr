"""Print a short DRC summary: one line per violation (type, the two items), unconnected items only counted."""
import re
import sys
from collections import Counter

t = open(sys.argv[1], encoding="utf-8", errors="replace").read()
skip = set(sys.argv[2:]) or {"unconnected_items", "lib_footprint_mismatch", "lib_footprint_issues"}
count = Counter()
seen = set()
for m in re.finditer(r"^\[(\w+)\]: ([^\n]*)\n(?:[^\n]*\n)??((?:\s+@[^\n]*\n)+)", t, re.M):
    kind, what, where = m.groups()
    count[kind] += 1
    if kind in skip:
        continue
    items = [re.sub(r"\s+", " ", re.sub(r"@\([^)]*\): ", "", w.strip())) for w in where.strip().splitlines()]
    line = f"{kind}: " + " | ".join(i[:70] for i in sorted(items))
    if line not in seen:
        seen.add(line)
        print(line)
print(dict(count))
