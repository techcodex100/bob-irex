from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
import tempfile, traceback, os
from typing import List
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
)
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.pdfgen.canvas import Canvas

app = FastAPI(title="IREX Advice Copy Generator")

PAGE_W, PAGE_H = A4
styles = getSampleStyleSheet()
styles.add(ParagraphStyle(name="NormalSmall", fontSize=9))
styles.add(ParagraphStyle(name="RightSmall", fontSize=9, alignment=2))
styles.add(ParagraphStyle(name="CenterBold", fontName="Helvetica-Bold", fontSize=12, alignment=1))
styles.add(ParagraphStyle(name="Cell", fontSize=9, leading=11, wordWrap="CJK"))

# ---------- JSON Schema ----------
class RepaymentRow(BaseModel):
    loan_ref: str
    account_no: str
    repaid_amt: str

class IrexRequest(BaseModel):
    date: str
    beneficiary_address: str
    bill_id: str
    remitting_ref: str
    remitter_bank: str
    value_date: str
    amount_received: str
    remitter_name: str
    purpose: str
    from_currency: str
    from_amount: str
    rate: str
    to_currency: str
    inr_amount: str
    charge_amount: str
    gst_amount: str
    debit_account: str
    debit_amount: str
    amount_in_words: str
    credit_account: str
    credit_amount: str
    credit_words: str
    bank_gstn: str
    customer_gstn: str
    repayment_details: List[RepaymentRow] = []

# ---------- Helpers ----------
def draw_header(canvas: Canvas, doc):
    # Logo top-right
    logo = "static/1.png"
    if os.path.exists(logo):
        canvas.drawImage(logo, PAGE_W-110, PAGE_H-70, width=80, height=30, mask='auto')

    # Watermark center
    wm = "static/2.png"
    if os.path.exists(wm):
        try:
            canvas.saveState()
            try:
                canvas.setFillAlpha(0.05)
            except:
                pass
            canvas.drawImage(wm, PAGE_W/2-150, PAGE_H/2-150, width=300, height=300, mask='auto')
            canvas.restoreState()
        except:
            pass

def make_table(rows, col_widths=None):
    usable_width = PAGE_W - 80
    table_data = [[Paragraph(str(cell or "-"), styles["Cell"]) for cell in row] for row in rows]
    if not col_widths:
        col_widths = [usable_width / len(rows[0])] * len(rows[0])
    table = Table(table_data, colWidths=col_widths, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("GRID", (0,0), (-1,-1), 0.4, colors.black),
        ("VALIGN", (0,0), (-1,-1), "TOP"),
        ("FONTNAME", (0,0), (-1,0), "Helvetica-Bold"),
        ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#e6e6e6")),
    ]))
    return table

# ---------- PDF Builder ----------
def build_irex_pdf(data: dict, out_path: str):
    doc = SimpleDocTemplate(out_path, pagesize=A4,
                            leftMargin=40, rightMargin=40,
                            topMargin=80, bottomMargin=50)

    elems = []

    # Heading
    elems.append(Paragraph("ADVICE OF FOREIGN INWARD REMITTANCE", styles["CenterBold"]))
    elems.append(Spacer(1, 15))

    # Date right aligned
    elems.append(Paragraph("DATE: " + data.get("date",""), styles["RightSmall"]))
    elems.append(Spacer(1, 6))

    # Beneficiary
    elems.append(Paragraph("TO:", styles["NormalSmall"]))
    addr = data.get("beneficiary_address","")
    for line in addr.split("\n"):
        elems.append(Paragraph(line.strip(), styles["NormalSmall"]))
    elems.append(Spacer(1, 12))

    # Main details table
    elems.append(Paragraph("REMITTANCE DETAILS:", styles["NormalSmall"]))
    rows = [
        ["Bill ID No", data.get("bill_id","")],
        ["Remitting Bank Ref No", data.get("remitting_ref","")],
        ["Remitter Bank", data.get("remitter_bank","")],
        ["Value Date", data.get("value_date","")],
        ["Amount Received", data.get("amount_received","")],
        ["Remitter Name", data.get("remitter_name","")],
        ["Purpose of Remittance", data.get("purpose","")]
    ]
    elems.append(make_table(rows, col_widths=[PAGE_W*0.3, PAGE_W*0.6]))
    elems.append(Spacer(1, 18))


    # Currency Conversion
    elems.append(Paragraph("CURRENCY CONVERSION DETAILS:", styles["NormalSmall"]))
    elems.append(make_table([
        ["From Currency","Amount","Rate","To Currency","INR Amount"],
        [data.get("from_currency",""), data.get("from_amount",""), 
         data.get("rate",""), data.get("to_currency",""), data.get("inr_amount","")]
    ]))
    elems.append(Spacer(1, 18))

    # Transaction (2 fixed rows)
    elems.append(Paragraph("TRANSACTION DETAILS:", styles["NormalSmall"]))
    rows = [["Charge Details","Currency","Charge Amount","GST Amount"]]
    rows.append(["COMMON FGN TT", "INR", data.get("charge_amount",""), "-"])
    rows.append(["GST on Forex Conversion", "INR", "-", data.get("gst_amount","")])
    elems.append(make_table(rows))
    elems.append(Spacer(1, 18))

    # Repayment Details
    elems.append(Paragraph("REPAYMENT DETAILS:", styles["NormalSmall"]))
    rows = [["Loan Reference Number", "Account Number", "Repaid Amount"]]
    for r in data.get("repayment_details", []):
        rows.append([r.get("loan_ref",""), r.get("account_no",""), r.get("repaid_amt","")])
    elems.append(make_table(rows))
    elems.append(Spacer(1, 18))

    # Debit / Credit
    elems.append(Paragraph("DEBIT AND CREDIT ACCOUNT DETAILS:", styles["NormalSmall"]))
    elems.append(make_table([
        ["Account Number","Dr/Cr","Amount","Amount in Words"],
        [data.get("debit_account",""), "Dr", data.get("debit_amount",""), data.get("amount_in_words","")],
        [data.get("credit_account",""), "Cr", data.get("credit_amount",""), data.get("credit_words","")]
    ]))
    elems.append(Spacer(1, 20))

    # Footer Content
    elems.append(make_table([
        ["Bank GSTN", "Customer GSTN"],
        [data.get("bank_gstn",""), data.get("customer_gstn","")]
    ]))
    elems.append(Spacer(1, 10))

    elems.append(Paragraph("***THIS IS A COMPUTER GENERATED ADVICE AND DOES NOT REQUIRE ANY SIGNATURE***", styles["NormalSmall"]))
    elems.append(Paragraph("***THIS IS A TRANSACTION ADVICE AND SHOULD NOT BE TREATED AS A GST INVOICE***", styles["NormalSmall"]))
    elems.append(Paragraph("BANK OF BARODA INDUSTIAL ESTATE BRANCH, INDORE 61/1 SNEHLATAGANJ, VIPROAD", styles["NormalSmall"]))
    elems.append(Paragraph("PHONE NUMBER: , FAX NUMBER: 2430253, EMAIL: INDIND@BANKOFBARODA.CO.IN | SWIFT: BARB IN BB IN", styles["NormalSmall"]))

    doc.build(elems, onFirstPage=draw_header, onLaterPages=draw_header)

# ---------- API ----------
@app.post("/json-to-irex")
async def json_to_irex(data: IrexRequest):
    try:
        out_tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".pdf")
        out_tmp.close()
        build_irex_pdf(data.dict(), out_tmp.name)
        return FileResponse(out_tmp.name, filename="IREX-Advice.pdf", media_type="application/pdf")
    except Exception as e:
        return JSONResponse(content={"error": str(e), "trace": traceback.format_exc()}, status_code=500)
