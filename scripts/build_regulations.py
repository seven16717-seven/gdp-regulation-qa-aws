"""把官方 PDF《西藥優良運銷準則》轉成逐條的 Markdown，並核對沒有漏字。

用法：pdftotext -raw 西藥優良運銷準則條文.pdf raw.txt && python scripts/build_regulations.py raw.txt
只重新分段與加上標題，不改動條文文字。
"""
import re
import sys
from pathlib import Path

OUT = Path("regulations")
squash = lambda s: re.sub(r"\s+", "", s)

raw = Path(sys.argv[1]).read_text(encoding="utf-8").replace("\f", "")
# 官方 PDF 的換行只是排版，先還原成連續文字，再依條號切開
lines = [l.strip() for l in raw.splitlines() if l.strip()]
START = re.compile(r"^(附表[一二三四五六七八九十]+ |第[一二三四五六七八九十]+條 |\d\.\d+(\.\d+)? |\(\d+\) |\d+\.(?=[^\d]))")
units = []
for line in lines[1:]:
    if START.match(line):
        units.append(line)
    elif units:
        units[-1] += line

files, current, section, last = {"條文": []}, "條文", "", None
for u in units:
    if m := re.match(r"(附表\S+) (.+)", u):
        current = f"{m[1]}-{m[2]}"
        files[current] = []
    elif m := re.match(r"(第\S+條) (.+)", u):
        last = [m[1], [m[2]]]
        files[current].append(last)
    elif m := re.match(r"(\d\.\d+\.\d+) (.+)", u):
        last = [f"{m[1]} {section}", [m[2]]]
        files[current].append(last)
    elif m := re.match(r"(\d\.\d+) ([^：]+)：(.*)", u):
        section = m[2].strip()
        last = [f"{m[1]} {section}", [m[3].strip()] if m[3].strip() else []]
        files[current].append(last)
    elif m := re.match(r"(\(\d+\)) (.+)", u):
        last[1].append(u)
    elif m := re.match(r"(\d+)\.([^：]+)：(.+)", u):
        last = [f"定義{m[1]} {m[2].strip()}", [f"{m[2].strip()}：{m[3].strip()}"]]
        files[current].append(last)
    else:
        raise SystemExit(f"無法辨識：{u[:40]}")

OUT.mkdir(exist_ok=True)
rebuilt, total = squash(lines[0]), 0
for i, (name, clauses) in enumerate(files.items()):
    parts = [f"# 西藥優良運銷準則 {name.replace('-', ' ')}\n"]
    if name != "條文":
        rebuilt += squash(name.replace("-", ""))
    for heading, body in clauses:
        no, title = (heading.split(" ", 1) + [""])[:2]
        text = "\n".join(body)
        if re.fullmatch(r"\d\.\d+", no):
            rebuilt += squash(f"{no}{title}：{text}")
        elif no.startswith("定義"):
            rebuilt += squash(f"{no[2:]}.{text}")
        else:
            rebuilt += squash(no + text)
        if text:  # 只有小節標題、沒有內文的不另外成段
            parts.append(f"## {heading}\n{text}\n")
            total += 1
    (OUT / f"{i:02d}-{name}.md").write_text("\n".join(parts), encoding="utf-8")

original = squash(raw)
assert rebuilt == original, next((original[max(0, k-20):k+20], rebuilt[max(0, k-20):k+20])
                                 for k in range(len(original)) if original[k:k+1] != rebuilt[k:k+1])
print(f"{len(files)} 個檔案、{total} 段；與官方文字逐字相符（{len(original)} 字）")
