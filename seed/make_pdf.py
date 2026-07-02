"""Regenerate the seed PDF (seed/pdf/inbox_scan.pdf) from the .txt blocks.

Run once to (re)create a real PDF the intake stage extracts with pypdf:

    python seed/make_pdf.py

Requires reportlab. The committed repo already ships the generated PDF, so this
is only needed if you change the seed content.
"""
from __future__ import annotations

import os

TXT = os.path.join(os.path.dirname(__file__), "pdf_source.txt")
PDF = os.path.join(os.path.dirname(__file__), "pdf", "inbox_scan.pdf")


def main() -> None:
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas

    with open(TXT, encoding="utf-8") as fh:
        lines = fh.read().splitlines()

    c = canvas.Canvas(PDF, pagesize=letter)
    y = 750
    started = False
    for line in lines:
        if not line.strip():
            # Blank line separates records -> start each record on its own page
            # so the separator survives PDF text extraction.
            if started:
                c.showPage()
                y = 750
                started = False
            continue
        c.drawString(72, y, line)
        started = True
        y -= 16
        if y < 72:
            c.showPage()
            y = 750
    c.save()
    print(f"wrote {PDF}")


if __name__ == "__main__":
    main()
