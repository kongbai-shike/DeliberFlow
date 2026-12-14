
import json, statistics as st
from collections import defaultdict
from pathlib import Path

root = Path(r"C:/Users/pc/Desktop/随手文件/毕设/project/experiments")

def load(batches):
    rows = []
    for b in batches:
        for line in (root / b / "raw.jsonl").read_text(encoding="utf-8").splitlines():
            d = json.loads(line)
            if "error" in d: continue
            d["batch"] = b
            rows.append(d)
    return rows

for label, batches in [("v2+v3 (clean n=2)", ["main-v2","main-v3"])]:
    rows = load(batches)
    print("="*78)
    print(label, "rows", len(rows))
    g = defaultdict(list)
    for r in rows: g[(r["topic_id"], r["mode"])].append(r)
    print("%-15s%-11s%3s %-16s %-7s %-7s %-6s %-8s %s" % ("topic","mode","n","consensus","dist","judge","rounds","tokens","unres"))
    for k in sorted(g):
        v = g[k]; c = [x["final_consensus"] for x in v]
        sd = st.stdev(c) if len(c)>1 else 0.0
        print("%-15s%-11s%3d %.4f+-%.4f  %.4f  %.4f  %.1f  %7.0f  %.1f" % (
            k[0], k[1], len(v), st.mean(c), sd,
            st.mean([x["final_distribution_consensus"] for x in v]),
            st.mean([x["final_judge_consensus"] for x in v]),
            st.mean([x["rounds_held"] for x in v]),
            st.mean([x["total_tokens"] for x in v]),
            st.mean([x["unresolved_count"] for x in v])))
    print()
    m = defaultdict(list)
    for r in rows: m[r["mode"]].append(r)
    for k in ["delphi","free_chat","vote"]:
        v = m[k]; c = [x["final_consensus"] for x in v]
        print("%-10s n=%2d cons %.4f+-%.4f dist %.4f judge %.4f rounds %.2f tok %6.0f sec %5.1f unres %.2f conv %d/%d" % (
            k, len(v), st.mean(c), st.stdev(c),
            st.mean([x["final_distribution_consensus"] for x in v]),
            st.mean([x["final_judge_consensus"] for x in v]),
            st.mean([x["rounds_held"] for x in v]),
            st.mean([x["total_tokens"] for x in v]),
            st.mean([x["elapsed_sec"] for x in v]),
            st.mean([x["unresolved_count"] for x in v]),
            sum(1 for x in v if x["status"]=="converged"), len(v)))
    print()
    print("--- per-topic mode spread ---")
    for t in ["price_war","ai_budget","four_day_week"]:
        vals = {k[1]: st.mean([x["final_consensus"] for x in v]) for k,v in g.items() if k[0]==t}
        print(t, " ".join("%s=%.4f"%(a,b) for a,b in sorted(vals.items())), "spread %.4f"%(max(vals.values())-min(vals.values())))
    print()
    print("--- judge vs dist correlation (all rows) ---")
    d = [r["final_distribution_consensus"] for r in rows]
    j = [r["final_judge_consensus"] for r in rows]
    def pearson(a,b):
        ma,mb = st.mean(a), st.mean(b)
        num = sum((x-ma)*(y-mb) for x,y in zip(a,b))
        den = (sum((x-ma)**2 for x in a)*sum((y-mb)**2 for y in b))**0.5
        return num/den if den else 0.0
    print("pearson(dist, judge) = %.3f  n=%d" % (pearson(d,j), len(d)))
    print("dist range %.4f-%.4f  judge range %.2f-%.2f" % (min(d),max(d),min(j),max(j)))
    print()
    print("--- monotonic ---")
    for k in ["delphi","free_chat","vote"]:
        v = m[k]
        mono = sum(1 for x in v if all(x["trajectory"][i+1] >= x["trajectory"][i]-1e-9 for i in range(len(x["trajectory"])-1)))
        print(k, "monotone", mono, "/", len(v))
