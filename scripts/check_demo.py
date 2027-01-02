"""確認展示頁的 JavaScript 檢索與 retrieve.py 對全部測試題的結果相同（需要 Node.js）。"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from retrieve import BM25Retriever  # noqa: E402

page = (ROOT / "docs" / "demo" / "index.html").read_text(encoding="utf-8")
data = next(line for line in page.splitlines() if line.startswith("const CHUNKS="))
search = page.split("/*SEARCH-BEGIN", 1)[1].split("*/", 1)[1].split("/*SEARCH-END*/", 1)[0]

questions = [q["question"] for p in sorted((ROOT / "evals").glob("gdp_*.json"))
             for q in json.loads(p.read_text(encoding="utf-8"))]
js = (data + search + "const Q=JSON.parse(require('fs').readFileSync(0,'utf8'));"
      "console.log(JSON.stringify(Q.map(q=>rank(q).slice(0,3).map(x=>[x.c.heading,+x.s.toFixed(6)]))))")
out = json.loads(subprocess.run(["node", "-e", js], input=json.dumps(questions), capture_output=True,
                                text=True, encoding="utf-8", check=True).stdout)

bm25 = BM25Retriever(json.loads((ROOT / "chunks.json").read_text(encoding="utf-8")))
bad = []
for q, got in zip(questions, out):
    want = [(c["heading"], s) for s, c in bm25.search(q, k=3)]
    if any(g[0] != w[0] or abs(g[1] - w[1]) > 1e-5 for g, w in zip(got, want)) or len(got) != len(want):
        bad.append(q)
if bad:
    sys.exit("結果不同：\n" + "\n".join(bad))
print(f"{len(questions)} 題的前三名與分數都相同")
