
import json, statistics as st
from collections import defaultdict
from pathlib import Path

root = Path(r"C:/Users/pc/Desktop/随手文件/毕设/project/experiments")
rows = []
for b in ["main-v1", "main-v2", "main-v3"]:
    for line in (root / b / "raw.jsonl").read_text(encoding="utf-8").splitlines():
        d = json.loads(line)
        d["batch"] = b
        rows.append(d)
print("total rows", len(rows))
g = defaultdict(list)
for r in rows:
    g[(r["topic_id"], r["mode"])].append(r)
print("cells", len(g), "sizes", sorted({len(v) for v in g.values()}))
print()
hdr = "%-16s%-11s%3s  %-17s %-8s %-8s %-7s %-8s %-7s %s" % ("topic","mode","n","consensus","dist","judge","rounds","tokens","secs","conv")
print(hdr)
for k in sorted(g):
    v = g[k]
    c = [x["final_consensus"] for x in v]
    print("%-16s%-11s%3d  %.4f+-%.4f  %.4f  %.4f  %.1f  %7.0f  %6.1f  %d/%d" % (
        k[0], k[1], len(v), st.mean(c), st.stdev(c),
        st.mean([x["final_distribution_consensus"] for x in v]),
        st.mean([x["final_judge_consensus"] for x in v]),
        st.mean([x["rounds_held"] for x in v]),
        st.mean([x["total_tokens"] for x in v]),
        st.mean([x["elapsed_sec"] for x in v]),
        sum(1 for x in v if x["status"] == "converged"), len(v)))
print()
print("--- by mode ---")
m = defaultdict(list)
for r in rows:
    m[r["mode"]].append(r)
for k in ["delphi", "free_chat", "vote"]:
    v = m[k]
    c = [x["final_consensus"] for x in v]
    print("%-10s n=%2d  consensus %.4f+-%.4f  dist %.4f  judge %.4f  rounds %.2f  tokens %.0f  secs %.1f  cost/cons %.0f  conv %d/%d" % (
        k, len(v), st.mean(c), st.stdev(c),
        st.mean([x["final_distribution_consensus"] for x in v]),
        st.mean([x["final_judge_consensus"] for x in v]),
        st.mean([x["rounds_held"] for x in v]),
        st.mean([x["total_tokens"] for x in v]),
        st.mean([x["elapsed_sec"] for x in v]),
        st.mean([x["cost_per_consensus"] for x in v]),
        sum(1 for x in v if x["status"] == "converged"), len(v)))
print()
print("--- trajectory monotonicity (per row) ---")
for r in rows:
    t = r["trajectory"]
    mono = all(t[i+1] >= t[i] - 1e-9 for i in range(len(t)-1))
    r["mono"] = mono
for k in ["delphi", "free_chat", "vote"]:
    v = m[k]
    print(k, "monotone", sum(1 for x in v if x["mono"]), "/", len(v))
print()
print("--- per-topic spread across modes ---")
for topic in ["price_war", "ai_budget", "four_day_week"]:
    vals = [(k[1], st.mean([x["final_consensus"] for x in v])) for k, v in g.items() if k[0] == topic]
    print(topic, " ".join("%s=%.4f" % (a, b) for a, b in sorted(vals)), "spread=%.4f" % (max(b for a,b in vals) - min(b for a,b in vals)))
