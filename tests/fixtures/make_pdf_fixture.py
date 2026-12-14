"""Generates tests/fixtures/factsheet.pdf (synthetic). Needs reportlab; run once."""
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

LINES_PAGE1 = [
    "Test ELSS Tax Saver",
    "(An open ended equity linked savings scheme with a statutory lock in of 3 years and tax benefit)",
    "Category of Scheme ELSS",
    "Fund Manager Alpha Manager (since January 13, 2022)",
    "Inception Date March 31, 1996",
    "Benchmark NIFTY 500 Index (Total Returns Index)",
    "Minimum Application Amount Rs. 500 and in multiples of Rs. 500 thereafter",
    "Exit Load Nil",
]
LINES_PAGE2 = [
    "Performance - Regular Plan - Growth Option",
    "Last 1 Year 9.10 6.56 9.94",
    "Scheme returns of 23.66% over 5 years",
    "Value of investment of Rs 10,000 now worth 28,000",
    "Riskometer The risk of the scheme is Very High",
]


def main() -> None:
    out = Path(__file__).with_name("factsheet.pdf")
    c = canvas.Canvas(str(out), pagesize=A4)
    for lines in (LINES_PAGE1, LINES_PAGE2):
        y = 800
        for line in lines:
            c.drawString(40, y, line)
            y -= 22
        c.showPage()
    c.save()
    print("wrote", out)


if __name__ == "__main__":
    main()
