from fastapi import FastAPI, UploadFile, File
from fastapi.responses import FileResponse, JSONResponse
import os, tempfile, traceback
from PyPDF2 import PdfReader
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image
)
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.units import mm

app = FastAPI(title="Disposal → IREX Converter (Form PDF → Filled Advice)")

PAGE_W, PAGE_H = A4
styles = getSampleStyleSheet()
styles.add(ParagraphStyle(name="TableHeader", fontName="Helvetica-Bold", fontSize=9))
styles.add(ParagraphStyle(name="NormalSmall", fontSize=7))
styles.add(ParagraphStyle(name="CenterBold", fontName="Helvetica-Bold", fontSize=12, alignment=1))
styles.add(ParagraphStyle(name="Cell", fontSize=8, leading=10, wordWrap="CJK"))

# ---------- Helpers ----------
def save_upload_to_temp(upload: UploadFile) -> str:
    suffix = os.path.splitext(upload.filename or "file")[1]
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
    tmp.write(upload.file.read())
    tmp.flush()
    tmp.close()
    return tmp.name

def extract_form_fields(path: str) -> dict:
    """Extract AcroForm fields from filled PDF using PyPDF2"""
    reader = PdfReader(path)
    fields = {}
    try:
        if reader.get_fields():
            for k, v in reader.get_fields().items():
                fields[k] = v.get("/V", "")
    except Exception:
        pass
    return fields

# ---------- PDF ----------
def draw_watermark(canvas: Canvas, doc):
    wm = "static/2.png"
    if os.path.exists(wm):
        try:
            canvas.saveState()
            try:
                canvas.setFillAlpha(0.08)
            except:
                pass
            canvas.drawImage(wm, PAGE_W/2-120, PAGE_H/2-120, width=240, height=240, mask='auto')
            canvas.restoreState()
        except:
            pass

def make_table(title, rows, col_widths=None):
    usable_width = PAGE_W - 60
    table_data = [[Paragraph(str(cell or "-"), styles["Cell"]) for cell in row] for row in rows]
    if not col_widths:
        col_widths = [usable_width / len(rows[0])] * len(rows[0])
    table = Table(table_data, colWidths=col_widths, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("GRID", (0,0), (-1,-1), 0.4, colors.black),
        ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#e6e6e6")),
        ("VALIGN", (0,0), (-1,-1), "TOP"),
    ]))
    return [Paragraph(title, styles["TableHeader"]), table, Spacer(1, 6)]

def build_irex_pdf(fields: dict, out_path: str):
    doc = SimpleDocTemplate(out_path, pagesize=A4,
                            leftMargin=25, rightMargin=25,
                            topMargin=25, bottomMargin=25)
    elems = []

    # Logo
    logo = "static/1.png"
    if os.path.exists(logo):
        img = Image(logo)
        img.drawHeight = 15*mm
        img.drawWidth = 40*mm
        img.hAlign = "RIGHT"
        elems.append(img)

    elems.append(Paragraph("ADVICE OF FOREIGN INWARD REMITTANCE", styles["CenterBold"]))
    elems.append(Spacer(1, 6))

    # Sections (map form fields)
    elems += make_table("HEADER DETAILS",
        [["Field","Value"],
         ["Date", fields.get("Date")],
         ["Bill ID", fields.get("BillID")],
         ["Value Date", fields.get("ValueDate")],
         ["Beneficiary", fields.get("Beneficiary")]])

    elems += make_table("REMITTANCE DETAILS",
        [["Field","Value"],
         ["Amount Received", fields.get("AmountReceived")],
         ["Remitting Bank Ref No", fields.get("RemittingRef")],
         ["Remitter Bank", fields.get("RemitterBank")],
         ["Remitter Name", fields.get("RemitterName")],
         ["Purpose", fields.get("Purpose")]])

    elems += make_table("CURRENCY CONVERSION DETAILS ARE AS BELOW",
        [["From","From Amount","Rate","To","INR Amount"],
         [fields.get("FromCurrency"), fields.get("FromAmount"),
          fields.get("Rate"), fields.get("ToCurrency"), fields.get("INRAmount")]])

    elems += make_table("TRANSACTION DETAILS ARE AS BELOW",
        [["Charge","Amount","GST"],
         [fields.get("Charge"), fields.get("ChargeAmount"), fields.get("GST")]])

    elems += make_table("REPAYMENT DETAILS",
        [["Loan Ref","Account No","Repaid Amount"],
         [fields.get("LoanRef"), fields.get("RepayAccount"), fields.get("RepayAmount")]])

    elems += make_table("DEBIT AND CREDIT ACCOUNT DETAILS",
        [["Account No","Dr/Cr","Amount","Amount in Words"],
         [fields.get("DebitAccount"), "Dr", fields.get("DebitAmount"), fields.get("AmountWords")]])

    elems += make_table("OFFSET ACCOUNT DETAILS",
        [["% Allocation","Account No"],
         [fields.get("OffsetPercent"), fields.get("OffsetAccount")]])

    elems += make_table("GST INFORMATION",
        [["Field","Value"],
         ["Bank GSTN", fields.get("BankGSTN")],
         ["Customer GSTN", fields.get("CustomerGSTN")]])

    elems.append(Spacer(1, 8))
    elems.append(Paragraph("***THIS IS A COMPUTER GENERATED ADVICE AND DOES NOT REQUIRE ANY SIGNATURE***", styles["NormalSmall"]))
    elems.append(Paragraph("***THIS IS A TRANSACTION ADVICE AND SHOULD NOT BE TREATED AS A GST INVOICE***", styles["NormalSmall"]))

    doc.build(elems, onFirstPage=draw_watermark, onLaterPages=draw_watermark)

# ---------- API ----------
@app.post("/convert-disposal-to-irex")
async def convert_disposal_to_irex(disposal_pdf: UploadFile = File(...)):
    try:
        path = save_upload_to_temp(disposal_pdf)
        fields = extract_form_fields(path)
        out_tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".pdf")
        out_tmp.close()
        build_irex_pdf(fields, out_tmp.name)
        return FileResponse(out_tmp.name, filename="IREX-Advice.pdf", media_type="application/pdf")
    except Exception as e:
        return JSONResponse(content={"error": str(e), "trace": traceback.format_exc()}, status_code=500)
