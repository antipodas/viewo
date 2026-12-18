"""Synthetic PDFs for Viewo Telecom (fictional): customer bills and the Smart Hub 6 support manual.

They are rendered like real documents (header, tables, multi-page) so that ai_parse_document / ai_extract
have to do real document understanding — no hidden structured layer is used downstream.
"""
from __future__ import annotations

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

BRAND = colors.HexColor("#5B2EFF")    # Viewo violet
ACCENT = colors.HexColor("#00C2A8")   # Viewo teal
INK = colors.HexColor("#14142B")
MUTED = colors.HexColor("#6E7191")
W, H = A4


def eur(x: float) -> str:
    return f"-€{-x:,.2f}" if x < 0 else f"€{x:,.2f}"


def _logo(c: canvas.Canvas, x: float, y: float, size: float = 9 * mm):
    c.setFillColor(BRAND)
    c.roundRect(x, y, size, size, 2 * mm, stroke=0, fill=1)
    c.setFillColor(ACCENT)
    c.circle(x + size * 0.68, y + size * 0.68, size * 0.16, stroke=0, fill=1)
    c.setFillColor(INK)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(x + size + 3 * mm, y + 2.2 * mm, "Viewo")
    c.setFont("Helvetica", 16)
    c.drawString(x + size + 20.5 * mm, y + 2.2 * mm, "Telecom")


def _footer(c: canvas.Canvas, page: int, pages: int):
    c.setFont("Helvetica", 7)
    c.setFillColor(MUTED)
    c.drawString(18 * mm, 10 * mm, "Viewo Telecom Ltd (fictional company for demonstration purposes) · Registered office: 1 Example Quay, Dublin · VAT IE0000000X")
    c.drawRightString(W - 18 * mm, 10 * mm, f"Page {page} of {pages}")


def invoice_pdf(path: Path, inv: dict, lines: list[dict], cust: dict, plan_name: str):
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setTitle(f"Viewo Telecom bill {inv['invoice_id']}")
    # ---------------- page 1: summary
    _logo(c, 18 * mm, H - 28 * mm)
    c.setFillColor(INK)
    c.setFont("Helvetica-Bold", 20)
    c.drawRightString(W - 18 * mm, H - 24 * mm, "Your bill")
    c.setFont("Helvetica", 9)
    c.setFillColor(MUTED)
    meta = [("Bill number", inv["invoice_id"]), ("Issue date", inv["issue_date"]), ("Billing period", f"{inv['period_start']} to {inv['period_end']}"),
            ("Account number", cust["customer_id"]), ("Payment due", inv["due_date"])]
    y = H - 40 * mm
    for k, v in meta:
        c.setFillColor(MUTED); c.drawRightString(W - 60 * mm, y, k)
        c.setFillColor(INK); c.drawString(W - 57 * mm, y, str(v))
        y -= 5 * mm
    c.setFillColor(INK)
    c.setFont("Helvetica-Bold", 10)
    c.drawString(18 * mm, H - 42 * mm, cust["holder_name"])
    c.setFont("Helvetica", 9)
    c.drawString(18 * mm, H - 47 * mm, f"{cust['city']}, {cust['eircode']}")
    c.drawString(18 * mm, H - 52 * mm, "Ireland")
    c.setFont("Helvetica", 9)
    c.drawString(18 * mm, H - 66 * mm, f"Account holder: {cust['holder_name']}")
    c.drawString(18 * mm, H - 71 * mm, f"Plan: {plan_name}")

    # total box
    c.setFillColor(BRAND)
    c.roundRect(18 * mm, H - 102 * mm, W - 36 * mm, 22 * mm, 3 * mm, stroke=0, fill=1)
    c.setFillColor(colors.white)
    c.setFont("Helvetica", 11)
    c.drawString(24 * mm, H - 89 * mm, "Total to pay (VAT included)")
    c.setFont("Helvetica-Bold", 22)
    c.drawRightString(W - 24 * mm, H - 93 * mm, eur(inv["total_eur"]))
    c.setFont("Helvetica", 8)
    c.drawString(24 * mm, H - 97 * mm, f"Direct debit from {cust['bank_name']} account ending {str(cust['iban'])[-4:]} on {inv['due_date']}")

    # summary by section
    c.setFillColor(INK)
    c.setFont("Helvetica-Bold", 12)
    c.drawString(18 * mm, H - 116 * mm, "Summary of charges (VAT included)")
    rows = [("Connectivity (Fibre)", inv["connectivity_eur"]), ("Viewo TV", inv["tv_eur"]), ("Mobile lines", inv["mobile_eur"]),
            ("Usage outside your bundle", inv["usage_eur"]), ("Other fees", inv["other_fees_eur"]), ("Promotions and discounts", inv["promotions_eur"])]
    y = H - 125 * mm
    c.setFont("Helvetica", 10)
    for k, v in rows:
        c.setStrokeColor(colors.HexColor("#E4E4F0"))
        c.line(18 * mm, y - 2 * mm, W - 18 * mm, y - 2 * mm)
        c.setFillColor(INK); c.drawString(20 * mm, y, k)
        c.drawRightString(W - 20 * mm, y, eur(v))
        y -= 8 * mm
    c.setFont("Helvetica-Bold", 10)
    c.drawString(20 * mm, y, "Total")
    c.drawRightString(W - 20 * mm, y, eur(inv["total_eur"]))
    c.setFont("Helvetica", 8)
    c.setFillColor(MUTED)
    c.drawString(20 * mm, y - 6 * mm, f"Includes VAT at 23%: {eur(inv['vat_eur'])}")
    c.setFillColor(INK)
    c.setFont("Helvetica", 8.5)
    c.drawString(18 * mm, 40 * mm, "Price changes: your monthly fees may change in line with the annual CPI adjustment described in clause 8.2 of your contract.")
    c.drawString(18 * mm, 35 * mm, "Questions about your bill? Call 1800 000 000 or use the Viewo app. Disputes can be raised within 60 days of the issue date.")
    _footer(c, 1, 2)
    c.showPage()

    # ---------------- page 2: detail
    _logo(c, 18 * mm, H - 28 * mm, 7 * mm)
    c.setFillColor(INK)
    c.setFont("Helvetica-Bold", 14)
    c.drawString(18 * mm, H - 42 * mm, "Detailed charges (excluding VAT)")
    c.setFont("Helvetica-Bold", 9)
    y = H - 52 * mm
    for x, t in [(20, "Section"), (62, "Description"), (138, "Line"), (190, "Amount ex VAT")]:
        (c.drawRightString if t.startswith("Amount") else c.drawString)(x * mm, y, t)
    c.setFont("Helvetica", 9)
    y -= 7 * mm
    for ln in lines:
        c.drawString(20 * mm, y, ln["section"])
        c.drawString(62 * mm, y, ln["concept"])
        c.drawString(138 * mm, y, ln["phone_line"] if isinstance(ln.get("phone_line"), str) else "")
        c.drawRightString(190 * mm, y, eur(ln["amount_ex_vat_eur"]))
        y -= 6.5 * mm
    if inv["usage_eur"]:
        y -= 6 * mm
        c.setFont("Helvetica-Bold", 10)
        c.drawString(18 * mm, y, "Calls outside your bundle")
        c.setFont("Helvetica", 9)
        y -= 7 * mm
        for x, t in [(20, "Date"), (48, "Time"), (70, "From line"), (104, "Number called"), (140, "Duration"), (190, "Amount ex VAT")]:
            (c.drawRightString if t.startswith("Amount") else c.drawString)(x * mm, y, t)
        y -= 6 * mm
        for call in cust.get("calls", [])[:18]:
            for x, k in [(20, "date"), (48, "time"), (70, "line"), (104, "number"), (140, "duration")]:
                c.drawString(x * mm, y, str(call[k]))
            c.drawRightString(190 * mm, y, eur(call["amount"]))
            y -= 6 * mm
    _footer(c, 2, 2)
    c.showPage()
    c.save()


MANUAL = [
    ("1. About your Viewo Smart Hub 6", [
        "The Viewo Smart Hub 6 is the fibre router supplied with Viewo fibre plans. It provides WiFi 6 on 2.4 GHz and 5 GHz, four gigabit Ethernet ports and a phone port.",
        "Keep the hub in an open, central place, away from microwaves and metal surfaces. Do not cover the hub: it needs ventilation.",
    ]),
    ("2. Reading the lights", [
        "Power: green when the hub is on. Off means no power: check the plug and the power supply.",
        "Fibre: green when the fibre line is working. Red or flashing red means there is no signal on the fibre line; check for incidents in your area before rebooting.",
        "WiFi: green when WiFi is broadcasting. Off means the wireless network is not available even if the internet connection is working.",
        "Internet: green when the hub has internet access. Orange means the hub is connected to the fibre network but has no internet service.",
    ]),
    ("3. WiFi is not working", [
        "If the WiFi light is off but the Fibre and Internet lights are green, the problem is limited to the wireless network. Devices connected with a cable will still work.",
        "First, check that WiFi has not been turned off with the WiFi button on the side of the hub. Press it once and wait 30 seconds.",
        "If the WiFi light stays off, restart the hub: unplug it for 30 seconds, plug it back in and wait 2 to 3 minutes until the lights are stable.",
        "Viewo support can also restart your hub remotely. A remote restart takes about 3 minutes and does not change your settings.",
    ]),
    ("4. Automatic firmware updates", [
        "Your hub installs firmware updates automatically, normally at night, to improve security and performance. During an update the lights may flash for up to 10 minutes.",
        "Do not unplug the hub while the lights are flashing during an update. If a problem appears after an update, a restart usually solves it.",
    ]),
    ("5. Restarting and resetting", [
        "A restart keeps all your settings. A factory reset (holding the reset button for 10 seconds) deletes your custom WiFi name and password and should only be used as a last resort.",
        "After a factory reset, the WiFi name and password printed on the label under the hub are restored.",
    ]),
    ("6. Slow or unstable connection", [
        "Run a speed test with a cable connected device. WiFi speed depends on distance, walls and interference from neighbouring networks.",
        "Use the 5 GHz network for fast devices close to the hub and the 2.4 GHz network for devices further away.",
    ]),
    ("7. Contact support", [
        "Use the Viewo app, chat on viewo.example or call 1800 000 000. Have your account number ready. For security, we will ask you to verify your identity with your security PIN.",
    ]),
]


def manual_pdf(path: Path):
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setTitle("Viewo Smart Hub 6 — user and support manual")
    _logo(c, 18 * mm, H - 28 * mm)
    c.setFont("Helvetica-Bold", 24)
    c.setFillColor(INK)
    c.drawString(18 * mm, H - 70 * mm, "Viewo Smart Hub 6")
    c.setFont("Helvetica", 14)
    c.drawString(18 * mm, H - 80 * mm, "User and support manual")
    c.setFont("Helvetica", 9)
    c.setFillColor(MUTED)
    c.drawString(18 * mm, H - 90 * mm, "Fictional document created for a demonstration. Version 2026.2")
    page = 1
    _footer(c, page, 4)
    c.showPage()
    y = H - 30 * mm
    page += 1
    for title, paras in MANUAL:
        if y < 70 * mm:
            _footer(c, page, 4)
            c.showPage()
            page += 1
            y = H - 30 * mm
        c.setFont("Helvetica-Bold", 15)
        c.setFillColor(BRAND)
        c.drawString(18 * mm, y, title)
        y -= 9 * mm
        c.setFont("Helvetica", 10)
        c.setFillColor(INK)
        for p in paras:
            words, line = p.split(), ""
            for w in words:
                if c.stringWidth(line + " " + w, "Helvetica", 10) > W - 40 * mm:
                    c.drawString(18 * mm, y, line.strip()); y -= 5 * mm; line = ""
                line += " " + w
            c.drawString(18 * mm, y, line.strip())
            y -= 8 * mm
        y -= 4 * mm
    _footer(c, page, 4)
    c.showPage()
    c.save()
