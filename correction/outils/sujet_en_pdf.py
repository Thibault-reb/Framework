"""(Enseignant) Produit sujet/TP_SUJET.pdf à partir de sujet/TP_SUJET.md.

  pip install markdown==3.7
  python correction/outils/sujet_en_pdf.py [chemin/vers/chrome-ou-edge]

Convertit le Markdown en HTML, puis l'imprime en PDF avec un navigateur Chromium en mode headless
(Chrome, Chromium ou Edge).
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import markdown

RACINE = Path(__file__).resolve().parents[2]
SOURCE, CIBLE = RACINE / "sujet" / "TP_SUJET.md", RACINE / "sujet" / "TP_SUJET.pdf"
CANDIDATS = ["chromium", "chromium-browser", "google-chrome", "msedge",
             r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
             r"C:\Program Files\Google\Chrome\Application\chrome.exe"]
CSS = """
body { font: 10.5pt/1.45 'Segoe UI', system-ui, sans-serif; color: #222; max-width: 100%; }
h1 { color: #c0392b; font-size: 20pt; border-bottom: 2px solid #c0392b; padding-bottom: 4px; page-break-before: always; }
h1:first-of-type { page-break-before: avoid; }
h2 { color: #c0392b; font-size: 15pt; margin-top: 22px; } h3 { font-size: 12pt; margin-top: 16px; }
table { border-collapse: collapse; margin: 8px 0; font-size: 9.5pt; } td, th { border: 1px solid #ccc; padding: 4px 6px; vertical-align: top; }
th { background: #f3f3f3; } code { background: #f4f4f4; padding: 0 3px; border-radius: 3px; font-size: 9pt; }
pre { background: #f6f6f6; border: 1px solid #ddd; padding: 8px; font-size: 8.5pt; white-space: pre-wrap; page-break-inside: avoid; }
pre code { background: none; padding: 0; } blockquote { border-left: 4px solid #e0a0a0; margin-left: 0; padding-left: 12px; color: #444; }
@page { size: A4; margin: 16mm 14mm; }
"""


def main():
    navigateur = sys.argv[1] if len(sys.argv) > 1 else next(
        (c for c in CANDIDATS if shutil.which(c) or Path(c).exists()), None)
    if not navigateur:
        sys.exit("Aucun navigateur Chromium trouvé : passez son chemin en argument.")
    corps = markdown.markdown(SOURCE.read_text(encoding="utf-8"),
                              extensions=["tables", "fenced_code", "sane_lists"])
    html = f"<!DOCTYPE html><html lang='fr'><head><meta charset='utf-8'><style>{CSS}</style></head><body>{corps}</body></html>"
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / "sujet.html"
        page.write_text(html, encoding="utf-8")
        subprocess.run([navigateur, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                        f"--print-to-pdf={CIBLE}", page.as_uri()], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"{CIBLE.relative_to(RACINE)} : {CIBLE.stat().st_size / 1e3:.0f} Ko")


if __name__ == "__main__":
    main()
