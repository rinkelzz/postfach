"""Mail als schlichtes PDF: Kopf (Logo, Firma), Betreff, Von/An/Cc/Datum, Text, Liste der Anhänge.

Ohne Zusatzbibliotheken (siehe pdf.py) – HTML-Mails kommen als Text ins PDF, ohne Bilder und Layout.
"""
from datetime import datetime
from typing import List, Optional, Sequence

from .pdf import PDF, fit, text_width
from .timeutil import now_utc, parse_utc, to_local

MARGIN_X, TOP, BOTTOM = 50.0, 50.0, 60.0
BODY_SIZE, BODY_LEAD = 10.0, 13.6
GREY = (0.42, 0.42, 0.42)


def wrap(text: str, width: float, size: float, bold: bool = False) -> List[str]:
    """Zeilen umbrechen (an Leerzeichen, überlange Wörter hart). Leere Zeilen bleiben erhalten."""
    out: List[str] = []
    for para in (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        para = para.rstrip()
        if not para:
            out.append("")
            continue
        indent = len(para) - len(para.lstrip(" "))
        words = para.split(" ")
        line = " " * indent if indent else ""
        for w in words[indent:] if indent else words:
            cand = (line + " " + w) if line.strip() else (line + w)
            if text_width(cand, size, bold) <= width:
                line = cand
                continue
            if line.strip():
                out.append(line)
            line = w
            while text_width(line, size, bold) > width and len(line) > 1:  # Wort länger als die Zeile
                cut = len(line)
                while cut > 1 and text_width(line[:cut], size, bold) > width:
                    cut -= 1
                out.append(line[:cut])
                line = line[cut:]
        out.append(line)
    while out and out[-1] == "":
        out.pop()
    return out


def _dt(utc: Optional[str]):
    try:
        return parse_utc(utc.replace("Z", "+00:00")) if utc else None
    except ValueError:
        return None


def fmt_date(utc: Optional[str]) -> str:
    dt = _dt(utc)
    return to_local(dt).strftime("%d.%m.%Y %H:%M") if dt else ""


def fmt_size(n: int) -> str:
    if n < 1024:
        return f"{n} Bytes"
    if n < 1024 * 1024:
        return f"{n / 1024:.0f} KB"
    return f"{n / 1024 / 1024:.1f} MB".replace(".", ",")


class _Writer:
    def __init__(self, pdf: PDF):
        self.pdf = pdf
        self.y = TOP
        self.width = pdf.w - 2 * MARGIN_X

    def need(self, h: float) -> None:
        if self.y + h > self.pdf.h - BOTTOM:
            self.pdf.new_page()
            self.y = TOP

    def lines(self, lines: Sequence[str], size: float, lead: float, x: float = MARGIN_X, bold: bool = False,
              color=(0, 0, 0)) -> None:
        for ln in lines:
            self.need(lead)
            self.y += lead
            self.pdf.text(x, self.y - (lead - size) * 0.6, ln, size=size, bold=bold, color=color)


def build(message: dict, attachments: Sequence[dict], company: str = "", logo: Optional[dict] = None) -> bytes:
    """message: subject, from_name, from_addr, to_addrs, cc_addrs, date_utc, text, account_email.
    attachments: [{filename, size}]. logo: Bilddaten aus logo.pdf_image (oder None)."""
    subject = (message.get("subject") or "").strip() or "(ohne Betreff)"
    pdf = PDF(title=subject)
    w = _Writer(pdf)

    # Kopf: Logo links, Firmenname rechts
    head_h = 0.0
    if logo:
        from .logo import fit_box
        lw, lh = fit_box(logo["width"], logo["height"], 160, 40)
        pdf.image(MARGIN_X, TOP, lw, lh, logo)
        head_h = lh
    if company:
        pdf.text(pdf.w - MARGIN_X, TOP + 11, fit(company, w.width / 2, 10, True), size=10, bold=True, align="right", color=GREY)
        head_h = max(head_h, 14)
    if head_h:
        w.y = TOP + head_h + 18

    # Betreff
    w.lines(wrap(subject, w.width, 15, True), 15, 19, bold=True)
    w.y += 8

    # Von / An / Cc / Datum
    sender = message.get("from_name") or ""
    addr = message.get("from_addr") or ""
    frm = f"{sender} <{addr}>" if sender and addr and sender != addr else (addr or sender)
    rows = [("Von", frm), ("An", message.get("to_addrs") or ""), ("Cc", message.get("cc_addrs") or ""),
            ("Datum", fmt_date(message.get("date_utc")))]
    label_w = 52.0
    for label, value in rows:
        if not value:
            continue
        vlines = wrap(value, w.width - label_w, 9.5)
        w.need(13.5)
        top = w.y
        w.lines(vlines, 9.5, 13.5, x=MARGIN_X + label_w)
        pdf.text(MARGIN_X, top + 13.5 - 4 * 0.6, label + ":", size=9.5, bold=True, color=GREY)
    w.y += 10
    w.need(12)
    pdf.line(MARGIN_X, w.y, pdf.w - MARGIN_X, w.y, 0.6, (0.75, 0.75, 0.75))
    w.y += 8

    # Text
    body = message.get("text") or ""
    w.lines(wrap(body, w.width, BODY_SIZE) or ["(kein Text)"], BODY_SIZE, BODY_LEAD)

    # Anhänge
    if attachments:
        w.y += 14
        w.need(40)
        pdf.line(MARGIN_X, w.y, pdf.w - MARGIN_X, w.y, 0.6, (0.75, 0.75, 0.75))
        w.y += 4
        w.lines([f"Anhänge ({len(attachments)})"], 10, 16, bold=True)
        for a in attachments:
            w.lines(wrap(f"•  {a.get('filename') or 'Anhang'}  ({fmt_size(int(a.get('size') or 0))})",
                         w.width - 10, 9.5), 9.5, 13.5, x=MARGIN_X + 4)

    # Fußzeile auf jeder Seite
    total = len(pdf.pages)
    stamp = "Abgelegt am " + to_local(now_utc()).strftime("%d.%m.%Y %H:%M")
    if message.get("account_email"):
        stamp += " aus dem Postfach " + message["account_email"]
    for i, ops in enumerate(pdf.pages, 1):
        pdf.ops = ops
        y = pdf.h - 30
        pdf.line(MARGIN_X, y - 12, pdf.w - MARGIN_X, y - 12, 0.4, (0.85, 0.85, 0.85))
        pdf.text(MARGIN_X, y, fit(stamp, w.width - 90, 7.5), size=7.5, color=GREY)
        pdf.text(pdf.w - MARGIN_X, y, f"Seite {i} von {total}", size=7.5, align="right", color=GREY)
    return pdf.output()


def default_name(message: dict, ext: str = "pdf") -> str:
    """„2026-12-07 Max Muster – Rechnung 4711.pdf“ (wird danach noch durch shares.safe_name geprüft)."""
    dt = _dt(message.get("date_utc"))
    day = to_local(dt).strftime("%Y-%m-%d") if dt else datetime.now().strftime("%Y-%m-%d")
    sender = (message.get("from_name") or message.get("from_addr") or "").strip()
    subject = (message.get("subject") or "").strip() or "ohne Betreff"
    name = f"{day} {sender} – {subject}" if sender else f"{day} {subject}"
    if len(name) > 150:
        name = name[:150].rstrip() + "…"
    return f"{name}.{ext}"
