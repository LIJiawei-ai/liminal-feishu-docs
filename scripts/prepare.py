#!/usr/bin/env python3
"""List local sources or prepare one offline rich-text preview. No Feishu writes."""
import argparse
import base64
import datetime
import hashlib
import html
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from urllib.parse import unquote, urlsplit

ROOT = Path(os.getenv("LIMINAL_FEISHU_DOCS_ROOT") or "docs")
RULES = {
    "weekly": (r"docs_(\d{8})", r"(?:研究|工作|组会)?周报", "周报"),
    "plan": (r"docs-expri(\d{4})", r"(?:后续)?实验(?:路线|计划|方案)", "实验计划"),
}
SKIP = re.compile(r"提示词|草稿|备份|模板|副本|(?:^|[-_. ])(?:draft|bak|backup|copy)(?:[-_. ]|$)", re.I)


def valid_date(d):
    try:
        datetime.datetime.strptime(d if len(d) == 8 else '2000'+d, "%Y%m%d")
        return True
    except ValueError:
        return False


def scan(root, kind):
    found = []
    for folder in sorted(root.iterdir()):
        if folder.is_symlink() or not folder.is_dir():
            continue
        for key, (pattern, name, label) in RULES.items():
            hit = re.fullmatch(pattern, folder.name)
            if not hit or kind not in ("all", key) or not valid_date(hit[1]):
                continue
            for p in sorted(folder.iterdir()):
                if p.is_symlink() or not p.is_file() or p.suffix.lower() != ".md":
                    continue
                if not re.fullmatch(name + r"(?:[ _（(.-].*)?", p.stem) or SKIP.search(p.stem):
                    continue
                raw = p.read_text(encoding="utf-8-sig")
                title = next((s[2:].strip() for s in raw.splitlines() if s.startswith("# ")), p.stem)
                date = hit[1]
                dates = re.findall(r"(?<!\d)(20\d\d)[-_]?(\d\d)[-_]?(\d\d)(?!\d)", p.stem)
                full = ["".join(d) for d in dates]
                warning = ""
                if key == "plan" and full:
                    if len(full) == 1 and valid_date(full[0]) and full[0].endswith(date):
                        date = full[0]
                    else:
                        warning = "目录与文件日期需核对"
                found.append(dict(kind=key, category=label, date=date, file=str(p.relative_to(root)),
                                  title=title, warning=warning))
    return sorted(found, key=lambda i: (i["category"], -int(i["date"]), i["file"]))


def convert(text):
    pandoc = shutil.which("pandoc") or "/opt/anaconda3/bin/pandoc"
    if not Path(pandoc).is_file():
        raise ValueError("未找到 Pandoc。可直接按 Markdown 原文和本地插图逐块搬运。")
    proc = subprocess.run([pandoc, "--sandbox", "-f", "gfm+tex_math_dollars",
                           "-t", "html5", "--wrap=none", "--syntax-highlighting=none"],
                          input=text, encoding="utf-8", capture_output=True)
    if proc.returncode:
        raise ValueError(proc.stderr)
    if proc.stderr.strip():
        print(proc.stderr, file=sys.stderr)
    return proc.stdout


class Preview(HTMLParser):
    allowed = set("h1 h2 h3 h4 h5 h6 p b strong i em del s u blockquote ol ul li br hr "
                  "a pre code sub sup span div table thead tbody tfoot th tr td caption "
                  "figure figcaption dl dt dd mark kbd small".split())

    def __init__(self, root, source):
        super().__init__()
        self.root, self.source = root, source
        self.parts, self.images, self.tables, self.errors = [], [], [], []
        self.hidden = None
        self.code = False

    def image(self, src, alt):
        url = urlsplit(src)
        if not src or url.scheme not in ("", "file") or url.netloc or not url.path:
            self.errors.append("需单独核对的图片地址 " + src[:160])
            return
        path = (self.source.parent / unquote(url.path)).resolve()
        if self.root not in path.parents or not path.is_file():
            self.errors.append("图片缺失或超出文档库 " + str(path))
            return
        types = {".jpg": "jpeg", ".jpeg": "jpeg", ".png": "png", ".webp": "webp", ".gif": "gif"}
        mime = types.get(path.suffix.lower())
        data = path.read_bytes() if mime else b""
        if not (mime == "png" and data.startswith(b"\x89PNG\r\n\x1a\n") or
                mime == "jpeg" and data.startswith(b"\xff\xd8\xff") or
                mime == "gif" and data[:6] in (b"GIF87a", b"GIF89a") or
                mime == "webp" and data[:4] == b"RIFF" and data[8:12] == b"WEBP"):
            self.errors.append("图片格式需检查或另行转换 " + str(path))
            return
        self.images.append(dict(path=str(path), alt=alt))
        encoded = base64.b64encode(data).decode("ascii")
        self.parts.append(f'<img width="738" style="max-width:100%;height:auto" '
                          f'alt="{html.escape(alt)}" src="data:image/{mime};base64,{encoded}">')

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if self.hidden:
            return
        if tag in ("style", "script", "iframe", "object"):
            self.hidden = tag
            return
        if tag == "code":
            self.code = True
        if tag == "img":
            self.image(a.get("src") or "", a.get("alt") or "")
            return
        if tag == "input" and a.get("type") == "checkbox":
            self.parts.append("☑ " if "checked" in a else "☐ ")
            return
        if tag not in self.allowed:
            return
        extra = ""
        if tag == "table":
            self.tables.append(0)
            extra = ' style="border-collapse:collapse;width:100%;font-size:10pt"'
        elif tag == "tr" and self.tables:
            self.tables[-1] += 1
        elif tag in ("th", "td"):
            style = "border:1px solid #c5cfe0;padding:7px;font-size:10pt;"
            if tag == "th":
                style += "background-color:#dbeafe;font-weight:bold;text-align:left"
            extra = f' style="{style}"'
            for key in ("colspan", "rowspan"):
                if (a.get(key) or "").isdigit():
                    extra += f' {key}="{a[key]}"'
        elif tag == "a":
            ref = a.get("href") or ""
            if re.match(r"^(https?://|mailto:|#)", ref, re.I):
                extra = f' href="{html.escape(ref)}"'
        elif tag == "ol" and (a.get("start") or "").isdigit():
            extra = f' start="{a["start"]}"'
        self.parts.append(f"<{tag}{extra}>")

    def handle_endtag(self, tag):
        if self.hidden:
            if self.hidden == tag:
                self.hidden = None
        elif tag in self.allowed and tag not in ("br", "hr"):
            if tag == "code":
                self.code = False
            self.parts.append(f"</{tag}>")

    def handle_data(self, data):
        if not self.hidden:
            if not self.code and re.search(r"!\[(?:\[|[^\]]*\]\s*[\[(])", data):
                self.errors.append("图片语法未解析，请核实空格、引用或路径 " + data[:160])
            self.parts.append(html.escape(data, quote=False))


def prepare(root, source, output):
    source = (root / source).resolve(strict=True)
    if root not in source.parents or not source.is_file() or source.suffix.lower() != ".md":
        raise ValueError("需选择文档库内的 Markdown 文件")
    raw = source.read_bytes()
    preview = Preview(root, source)
    preview.feed(convert(raw.decode("utf-8-sig")))
    preview.close()
    if preview.errors:
        raise ValueError("\n".join(preview.errors))
    body = "".join(preview.parts)
    body = re.sub(r'<p>\s*(<img [^>]+>)\s*</p>', r'<p style="text-align:center">\1</p>', body)
    body = re.sub(r'<p>(?=(?:<em>|<strong>)?图\s*\d)',
                  '<p style="text-align:center;color:#646a73;font-size:10pt">', body)
    out = output.resolve()
    if out == root or root in out.parents:
        raise ValueError("预览请放在工作区，保留原文档库")
    out.mkdir(parents=True, exist_ok=True)
    doc = ('<!doctype html><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" '
           'content="default-src \'none\'; img-src data:; style-src \'unsafe-inline\'">'
           '<title>'+html.escape(source.stem)+'</title>'
           '<body style="max-width:820px;margin:30px auto;font:16px/1.65 sans-serif">'+body+'</body>')
    target = out / (source.stem + "-" + hashlib.sha256(doc.encode()).hexdigest()[:12] + ".html")
    if not target.exists():
        with target.open("x", encoding="utf-8") as f:
            f.write(doc)
    elif target.is_symlink() or target.read_text(encoding="utf-8") != doc:
        raise ValueError("已存在同名的其他文件，请另选预览目录")
    return dict(source=str(source), preview=target.as_uri(), image_count=len(preview.images),
                images=preview.images, table_count=len(preview.tables), table_rows=preview.tables)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=ROOT,
                     help="Markdown 库目录，默认取 LIMINAL_FEISHU_DOCS_ROOT 或 ./docs")
    sub = cli.add_subparsers(dest="command", required=True)
    listing = sub.add_parser("scan")
    listing.add_argument("--kind", choices=["weekly", "plan", "all"], default="all")
    build = sub.add_parser("prepare")
    build.add_argument("file")
    build.add_argument("--out", type=Path, default=Path("work/feishu"))
    opts = cli.parse_args()
    root = opts.root.expanduser().resolve(strict=True)
    if not root.is_dir():
        raise ValueError("请用 --root 指定文档库目录")
    if opts.command == "scan":
        result = scan(root, opts.kind)
    else:
        result = prepare(root, opts.file, opts.out)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError) as err:
        sys.exit(f"本地准备失败，未写入飞书。{err}")
