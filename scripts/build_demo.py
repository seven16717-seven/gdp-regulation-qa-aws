"""把 chunks.json 放進展示頁範本，輸出 docs/demo/index.html。

python scripts/build_demo.py           產生展示頁
python scripts/build_demo.py --check   只檢查展示頁是否為最新（CI 使用）
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "demo" / "index.html"


def build():
    chunks = json.loads((ROOT / "chunks.json").read_text(encoding="utf-8"))
    data = json.dumps([{k: c[k] for k in ("file", "heading", "text")} for c in chunks],
                      ensure_ascii=False).replace("</", "<\\/")
    template = (ROOT / "scripts" / "demo_template.html").read_text(encoding="utf-8")
    return template.replace("/*DATA*/", f"const CHUNKS={data};", 1)


if __name__ == "__main__":
    page = build()
    if "--check" in sys.argv:
        if not OUT.exists() or OUT.read_text(encoding="utf-8") != page:
            sys.exit("展示頁不是最新，請執行 python scripts/build_demo.py")
        print("展示頁是最新的")
    else:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(page, encoding="utf-8")
        print(f"已輸出 {OUT.relative_to(ROOT)}")
