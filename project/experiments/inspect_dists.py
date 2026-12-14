
import json, glob, math
from pathlib import Path

root = Path(r"C:/Users/pc/Desktop/随手文件/毕设/project/demo/runs")
for d in sorted(root.iterdir()):
    m = json.loads((d/"metrics.json").read_text(encoding="utf-8"))
    print("="*70)
    print(d.name, "rounds", len(m), "mode", m[0].get("mode"))
    for r in m:
        print(" round", r["round"], "dist_c", round(r["distribution_consensus"],4), "judge", round(r["judge_consensus"],4), "comb", round(r["consensus"],4))
        for a, dist in r["distributions"].items():
            top = sorted(dist.items(), key=lambda x:-x[1])[:2]
            print("   ", a, " ".join("%s=%.2f"%(k[:8],v) for k,v in top))
