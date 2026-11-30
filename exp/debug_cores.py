import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))
sys.path.insert(0, os.path.join(ROOT, "exp"))
import store  # noqa: E402
from pipeline import stratify  # noqa: E402
from core_candidates import strip  # noqa: E402

rows = [r for r in store.knowledge_all() if r["level"] != "noise"]
cores = []
for r in rows:
    c, p = strip(r["statement"] or "")
    cores.append((c, p, r["statement"]))

for c, p, s in cores[:12]:
    print("core=[", c[:30], "] params=", p, " <=", s[:34])

print("--- top pairs")
pairs = []
for i in range(len(cores)):
    for j in range(i + 1, len(cores)):
        sim = stratify.similarity(cores[i][0], cores[j][0])
        if sim > 0:
            pairs.append((sim, cores[i][2][:24], cores[j][2][:24]))
pairs.sort(reverse=True)
for s, a, b in pairs[:20]:
    print(round(s, 2), a, "||", b)
