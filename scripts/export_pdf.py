"""Converte um arquivo Markdown em PDF usando Edge/Chrome headless.

Uso:
    python scripts/export_pdf.py docs/relatorio_tecnico.md
    python scripts/export_pdf.py docs/relatorio_tecnico.md --output relatorio.pdf

Pipeline:
    .md  --[markdown lib]-->  HTML estilizado  --[Edge --print-to-pdf]-->  .pdf

Sem dependencia de pandoc, wkhtmltopdf, LaTeX ou GTK.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import markdown

_EDGE_PATHS = [
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
]
_CHROME_PATHS = [
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
]

# CSS impresso na thumb-rule de relatorio academico: serif para corpo,
# monospace para codigo, header/footer simples, paginacao automatica.
_CSS = """
@page {
  size: A4;
  margin: 18mm 16mm 20mm 18mm;
}
* { box-sizing: border-box; }
html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body {
  font-family: "Segoe UI", "Helvetica Neue", Arial, sans-serif;
  font-size: 10.5pt;
  line-height: 1.45;
  color: #1a1a1a;
  margin: 0;
}
h1, h2, h3, h4 { color: #4a154b; line-height: 1.2; page-break-after: avoid; }
h1 { font-size: 22pt; border-bottom: 2px solid #4a154b; padding-bottom: 4px; margin-top: 0; }
h2 { font-size: 16pt; margin-top: 18pt; border-bottom: 1px solid #ddd; padding-bottom: 2px; }
h3 { font-size: 13pt; margin-top: 14pt; }
h4 { font-size: 11.5pt; margin-top: 12pt; color: #6a1b6c; }
p { margin: 6pt 0; text-align: justify; }
blockquote {
  border-left: 4px solid #c39ec5;
  background: #f8f0f9;
  padding: 6pt 10pt;
  margin: 8pt 0;
  color: #3a0a3c;
  page-break-inside: avoid;
}
code {
  font-family: "Consolas", "Cascadia Mono", "Courier New", monospace;
  background: #f3f3f5;
  padding: 1px 4px;
  border-radius: 3px;
  font-size: 9.5pt;
}
pre {
  background: #1e1e2e;
  color: #f5f5f5;
  padding: 10pt;
  border-radius: 6px;
  overflow-x: auto;
  font-size: 9pt;
  line-height: 1.35;
  page-break-inside: avoid;
}
pre code { background: transparent; color: inherit; padding: 0; }
table {
  border-collapse: collapse;
  width: 100%;
  margin: 8pt 0;
  font-size: 9.5pt;
  page-break-inside: avoid;
}
th, td {
  border: 1px solid #cccccc;
  padding: 4pt 6pt;
  text-align: left;
  vertical-align: top;
}
th { background: #4a154b; color: white; font-weight: 600; }
tr:nth-child(even) td { background: #f7f4f8; }
ul, ol { padding-left: 22pt; }
li { margin: 2pt 0; }
hr { border: none; border-top: 1px solid #cccccc; margin: 14pt 0; }
img { max-width: 100%; }
.cover {
  text-align: center;
  margin-top: 60pt;
  page-break-after: always;
}
.cover h1 { border: none; font-size: 30pt; margin-bottom: 4pt; }
.cover .desc {
  color: #555; font-size: 12pt;
  margin: 0 auto 40pt auto; max-width: 520pt; font-style: italic;
}
.cover .project {
  margin-top: 60pt; font-size: 11pt; color: #4a154b; font-weight: 600;
}
.cover .author-block {
  margin-top: 90pt; font-size: 12pt; color: #222; line-height: 1.6;
}
.cover .author { font-size: 14pt; font-weight: 600; color: #1a1a1a; }
.cover .date {
  margin-top: 24pt; font-size: 10.5pt; color: #555;
}

.toc-page {
  page-break-after: always;
}
.toc-page h2 {
  border-bottom: 2px solid #4a154b;
  color: #4a154b;
  font-size: 18pt;
  margin-top: 0;
}
.toc-page ul {
  list-style: none;
  padding-left: 0;
}
.toc-page ul ul {
  padding-left: 18pt;
  list-style: none;
}
.toc-page li {
  margin: 4pt 0;
  font-size: 10.5pt;
}
.toc-page li > a {
  text-decoration: none;
  color: #1a1a1a;
}
.toc-page > .toc > ul > li {
  font-weight: 600;
  margin-top: 8pt;
}
.toc-page > .toc > ul > li > ul > li {
  font-weight: 400;
}
"""


def _find_browser() -> Path:
    for p in _EDGE_PATHS + _CHROME_PATHS:
        if p.exists():
            return p
    raise SystemExit(
        "Nem Edge nem Chrome encontrados. Instale um dos dois (Edge ja vem com Windows)."
    )


_PT_MONTHS = [
    "janeiro", "fevereiro", "marco", "abril", "maio", "junho",
    "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
]


def _format_date_pt(d) -> str:
    return f"{d.day} de {_PT_MONTHS[d.month - 1]} de {d.year}"


def _make_cover(
    title: str,
    *,
    description: str,
    author: str,
    rm: str,
    project: str = "Projeto EVA &mdash; Apoio em IA &agrave; Sa&uacute;de da Mulher",
) -> str:
    from datetime import date

    today = date.today()
    return f"""
    <div class="cover">
      <h1>{title}</h1>
      <div class="desc">{description}</div>
      <div class="project">{project}</div>
      <div class="author-block">
        <div class="author">{author}</div>
        <div>RM {rm}</div>
      </div>
      <div class="date">{_format_date_pt(today)}</div>
    </div>
    """


def _make_toc(toc_html: str) -> str:
    if not toc_html or "<ul>" not in toc_html:
        return ""
    return f"""
    <div class="toc-page">
      <h2>Sumario</h2>
      {toc_html}
    </div>
    """


def md_to_html(
    md_text: str,
    *,
    title: str,
    description: str,
    author: str,
    rm: str,
    cover: bool = True,
    toc: bool = True,
) -> str:
    md = markdown.Markdown(
        extensions=[
            "extra",          # tables, fenced_code, footnotes, attr_list
            "sane_lists",
            "toc",
            "codehilite",
        ],
        extension_configs={
            "codehilite": {"guess_lang": False, "noclasses": True},
            "toc": {"toc_depth": "2-3", "anchorlink": False},
        },
        output_format="html5",
    )
    body_html = md.convert(md_text)
    cover_html = (
        _make_cover(title, description=description, author=author, rm=rm)
        if cover
        else ""
    )
    toc_html = _make_toc(md.toc) if toc else ""
    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8"/>
<title>{title}</title>
<style>{_CSS}</style>
</head>
<body>
{cover_html}
{toc_html}
{body_html}
</body>
</html>"""


def html_to_pdf(html_path: Path, pdf_path: Path, *, browser: Path) -> None:
    pdf_path = pdf_path.resolve()
    html_path = html_path.resolve()
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    # Edge headless precisa de caminho absoluto sem aspas; passa via lista
    # (subprocess cuida do escape no Windows).
    cmd = [
        str(browser),
        "--headless=new",
        "--disable-gpu",
        "--no-pdf-header-footer",
        f"--print-to-pdf={pdf_path}",
        html_path.as_uri(),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if not pdf_path.exists():
        print("STDOUT:", result.stdout, file=sys.stderr)
        print("STDERR:", result.stderr, file=sys.stderr)
        raise SystemExit(f"Falha na conversao para PDF (rc={result.returncode}).")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path, help="Arquivo .md de entrada")
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Arquivo .pdf de saida (default: mesmo nome do .md)",
    )
    parser.add_argument("--title", type=str, default=None, help="Titulo da capa")
    parser.add_argument(
        "--description",
        type=str,
        default=(
            "Pipeline multimodal de IA para apoio a triagem em saude da mulher, "
            "com analise de video e texto, anonimizacao e alertas em tempo real."
        ),
        help="Mini descricao do sistema (1 linha) na capa",
    )
    parser.add_argument("--author", type=str, default="Larissa Boscatti")
    parser.add_argument("--rm", type=str, default="368258")
    parser.add_argument("--no-cover", action="store_true", help="Nao gerar capa")
    parser.add_argument("--no-toc", action="store_true", help="Nao gerar sumario")
    parser.add_argument(
        "--keep-html",
        action="store_true",
        help="Manter o HTML intermediario ao lado do PDF",
    )
    args = parser.parse_args()

    if not args.input.exists():
        raise SystemExit(f"Arquivo nao encontrado: {args.input}")
    output = args.output or args.input.with_suffix(".pdf")
    title = args.title or args.input.stem.replace("_", " ").title()

    md_text = args.input.read_text(encoding="utf-8")
    html = md_to_html(
        md_text,
        title=title,
        description=args.description,
        author=args.author,
        rm=args.rm,
        cover=not args.no_cover,
        toc=not args.no_toc,
    )

    if args.keep_html:
        html_path = output.with_suffix(".html")
        html_path.write_text(html, encoding="utf-8")
        print(f"HTML salvo em: {html_path}")
        tmp_html = html_path
        cleanup = False
    else:
        tmp = tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", suffix=".html", delete=False
        )
        tmp.write(html)
        tmp.close()
        tmp_html = Path(tmp.name)
        cleanup = True

    try:
        browser = _find_browser()
        print(f"Usando navegador: {browser.name}")
        html_to_pdf(tmp_html, output, browser=browser)
        print(f"PDF gerado: {output} ({output.stat().st_size // 1024} KB)")
    finally:
        if cleanup:
            try:
                tmp_html.unlink()
            except OSError:
                pass


if __name__ == "__main__":
    main()
