"""Export a clean source package from a Git commit. Nothing in the repository is changed.

    python build_package.py <output folder> [commit, default HEAD]
Run it from the top folder of the repository. The output folder must be new or empty."""
import io
import re
import subprocess
import sys
import tarfile
from pathlib import Path

KEEP_DIRS = ("src/", "tests/", "eval/", "alembic/", "frontend/")
KEEP_FILES = {".env.example", ".gitignore", ".gitattributes", "README.md", "alembic.ini",
              "pyproject.toml", "requirements.txt", "requirements-ocr.txt",
              "docs/api.md", "docs/openapi.json", "docs/architecture.md", "docs/database.md",
              "docs/planner.md", "docs/evaluation.md", "docs/ai-integration.md",
              "docs/frontend-design.md", "docs/use-cases.md", "docs/schema-changelog.md"}
KEEP_DOCS = ("docs/diagrams/", "docs/decisions/", "docs/demo/")
MOVES = {"docs/demo/": "demo/", "docs/v2/04 Algorithms/": "docs/algorithms/"}
# Paths written in comments and documents that must follow the moves above.
TEXT = {".py", ".md", ".html", ".js"}
DROP = {"docs/v2/04 Algorithms/_How to read these notes.md"}


def target(path):
    """Where a tracked file goes in the package, or None when it stays out."""
    if path in DROP:
        return None
    for old, new in MOVES.items():
        if path.startswith(old):
            return new + path[len(old):].replace(" ", "-")
    ok = path in KEEP_FILES or path.startswith(KEEP_DIRS + KEEP_DOCS)
    return path if ok else None

def rewrite(name, text):
    """Point references at the new folders; turn Obsidian links into plain text."""
    text = re.sub(r"docs/v2/04 Algorithms/(A\d\d [^`\n|,;]*?)\.md",
                  lambda m: "docs/algorithms/" + m[1].replace(" ", "-") + ".md", text)
    text = text.replace("docs/v2/04 Algorithms", "docs/algorithms")
    text = text.replace("docs/demo/", "demo/").replace("docs\\\\demo\\\\", "demo\\\\")
    if name.startswith("docs/algorithms/"):
        text = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", text)
    return text


def main():
    out, rev = Path(sys.argv[1]), (sys.argv[2:] or ["HEAD"])[0]
    if out.exists() and any(out.iterdir()):
        sys.exit(f"{out} is not empty")

    def git(*args):
        return subprocess.run(["git", *args], check=True, capture_output=True).stdout

    archive = tarfile.open(fileobj=io.BytesIO(git("archive", "--format=tar", rev)))
    left_out = []
    for member in filter(tarfile.TarInfo.isfile, archive):
        name = member.name
        to = target(name)
        if to is None:
            left_out.append(name)
            continue
        data = archive.extractfile(member).read()
        if Path(to).suffix in TEXT:
            data = rewrite(to, data.decode("utf-8")).encode("utf-8")
        dest = out / to
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
    kept = sum(1 for f in out.rglob("*") if f.is_file())
    print(f"kept {kept}, left out {len(left_out)}")
    for top in sorted({"/".join(n.split("/")[:2]) for n in left_out}):
        print("  -", top)


if __name__ == "__main__":
    main()
