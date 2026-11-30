#!/usr/bin/env python3
"""Fill putnam_workbook.tex with problem statements from Kedlaya's Putnam Archive.

Usage:  python3 fill_statements.py [putnam_workbook.tex]
Output: putnam_workbook_filled.tex (next to the input file)

Downloads https://kskedlaya.org/putnam-archive/YEAR.tex for each year the
workbook uses (cached in ./putnam_src/), pulls out each requested problem,
and pastes it into the matching `statement` block. Standard library only.
"""
import re, shutil, subprocess, sys, urllib.request
from pathlib import Path

BASE = "https://kskedlaya.org/putnam-archive/{}.tex"
PLACEHOLDER = re.compile(r"^% paste the statement of (\d{4}) ([AB][1-6]) here\s*$", re.M)
# Problem labels look like \item[A1] (recent years) or \item[A--1] (older years).
LABEL = re.compile(r"\\item\s*\[\s*([AB])\s*[-\u2013]{0,3}\s*([1-6])\s*\]")
MACRO = re.compile(r"^\s*\\(newcommand|renewcommand|providecommand|def|DeclareMathOperator)\b.*$", re.M)


HEADERS = {
    "User-Agent": "Mozilla/5.0 (putnam-workbook study script)",
    "Accept": "text/plain, application/x-tex, */*",
    "Accept-Language": "en-US,en;q=0.9",
}


def download(url):
    """Try urllib first, then the system curl; raise if both fail."""
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.read()
    except Exception as first:
        curl = shutil.which("curl")
        if not curl:
            raise first
        res = subprocess.run([curl, "-fsSL", "--max-time", "30", url], capture_output=True)
        if res.returncode != 0 or not res.stdout:
            raise first
        return res.stdout


def fetch(year, cache):
    # A file already saved in putnam_src/ is used as-is, so manual downloads work too.
    path = cache / f"{year}.tex"
    if not path.exists():
        path.write_bytes(download(BASE.format(year)))
    return path.read_bytes().decode("utf-8", errors="replace")


def parse(src):
    """Return ({'A1': statement, ...}, [macro definition lines])."""
    pre, _, body = src.partition("\\begin{document}")
    if not body:
        pre, body = "", src
    body = body.split("\\end{document}")[0]
    marks = list(LABEL.finditer(body))
    probs = {}
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(body)
        text = body[m.end():end]
        if i + 1 == len(marks):  # last problem: drop the closing of the outer list
            text = re.sub(r"\\end\{(itemize|enumerate|description)\}\s*$", "", text.rstrip())
        probs[m.group(1) + m.group(2)] = text.strip()
    macros = [m.group(0).strip() for m in MACRO.finditer(pre)]
    return probs, macros


def soften(line):
    """Make a macro definition safe to repeat across years."""
    if line.startswith("\\newcommand") or line.startswith("\\renewcommand"):
        return re.sub(r"^\\(re)?newcommand", r"\\providecommand", line)
    return line


def main():
    book = Path(sys.argv[1] if len(sys.argv) > 1 else "putnam_workbook.tex")
    tex = book.read_text(encoding="utf-8")
    cache = book.parent / "putnam_src"
    cache.mkdir(exist_ok=True)

    wanted = PLACEHOLDER.findall(tex)
    parsed, macros, missing = {}, [], []
    for year in sorted({y for y, _ in wanted}):
        try:
            parsed[year], m = parse(fetch(year, cache))
            macros += [x for x in map(soften, m) if x not in macros]
        except Exception as e:  # network error, 404, ...
            print(f"  could not get {year}.tex: {e}")
            parsed[year] = {}

    def repl(m):
        year, pid = m.group(1), m.group(2)
        text = parsed.get(year, {}).get(pid)
        if not text:
            missing.append(f"{year} {pid}")
            return m.group(0)
        return text

    out = PLACEHOLDER.sub(repl, tex)
    if macros:
        block = "% Macros copied from the archive sources\n" + "\n".join(macros) + "\n\n"
        out = out.replace("\\title{", block + "\\title{", 1)

    dest = book.with_name(book.stem + "_filled.tex")
    dest.write_text(out, encoding="utf-8")
    print(f"Filled {len(wanted) - len(missing)} of {len(wanted)} statements -> {dest}")
    if missing:
        print("Not found:", ", ".join(missing))
        print(f"If downloads failed, save each year's 'problems TeX' file from "
              f"https://kskedlaya.org/putnam-archive/ into {cache}/ as YEAR.tex and rerun.")


if __name__ == "__main__":
    main()
