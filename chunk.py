import json
from pathlib import Path

SOURCE_DIR = Path("regulations")


def chunk_file(path):
    chunks = []
    heading = None
    lines = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            text = "\n".join(lines).strip()
            if heading and text:
                chunks.append({"id": f"{path.stem}#{len(chunks) + 1}",
                               "file": path.name, "heading": heading, "text": text})
            heading = line[3:].strip()
            lines = []
        elif not line.startswith("# "):
            lines.append(line)
    text = "\n".join(lines).strip()
    if heading and text:
        chunks.append({"id": f"{path.stem}#{len(chunks) + 1}",
                       "file": path.name, "heading": heading, "text": text})
    return chunks


def main():
    all_chunks = []
    for path in sorted(SOURCE_DIR.glob("*.md")):
        all_chunks.extend(chunk_file(path))
    Path("chunks.json").write_text(
        json.dumps(all_chunks, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"共切出 {len(all_chunks)} 段")
    for c in all_chunks:
        print(c["id"], "|", c["heading"], "|", len(c["text"]), "字")


if __name__ == "__main__":
    main()
