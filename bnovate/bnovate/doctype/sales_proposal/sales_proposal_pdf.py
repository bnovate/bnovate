# (C) 2026, bNovate
#
# PDF of a Sales Proposal: a branded cover page, the cover letter and the variants (if they are described), then the appendices: a branded "Appendix" page,
# the linked quotations, and the PDFs attached to the proposal.
#
# - The cover and the appendix page are rendered from bn_sales_proposal_cover.html (next to this file) by wkhtmltopdf, full bleed (no margins,
#   no letterhead). The letter and the variants are the "Sales Proposal" print format (one document, so the page
#   numbers run through both), and each quotation is printed with the "Quotation" print format. The PDFs are merged, so "Page X of Y" of
#   each part only counts its own pages.
# - The big title of the cover is the title of the proposal, shrunk and wrapped to fit.
# - Fonts and images are embedded in the HTML as data URIs: Frappe's PDF generation does not allow local files.
#
# Called from sales_proposal.js through download_sales_proposal_pdf() (always makes a new PDF) and create_email_pdf() (reuses the PDF
# of the email if nothing changed since, see get_pdf_signature()).

import base64
import hashlib
import io
import json
import os
from functools import lru_cache

import frappe
import pdfkit
from frappe import _
from frappe.utils import formatdate, strip_html
from frappe.utils.pdf import get_file_data_from_writer
from frappe.www.printview import get_print_format_doc
from PIL import ImageFont
from PyPDF2 import PdfFileReader, PdfFileWriter

LETTER_PRINT_FORMAT = "Sales Proposal"
EMAIL_PDF_MAX_SIZE = 50 * 1024 * 1024  # bytes. Frappe refuses files of more than 10 MB, but the appendices can make the PDF larger.
QUOTATION_PRINT_FORMAT = "Quotation"

CONTACT = ["+41 21 552 14 21", "sales@bnovate.com", "www.bnovate.com"]
DATE_FORMAT = "dd-mm-yyyy"

FONTS = ["Barlow-Regular", "Barlow-Medium", "Barlow-SemiBold", "Barlow-Bold"]

# Box of the title on the cover, in pt, and the font sizes tried from large to small. Keep in sync with .title in the template.
TITLE_FONT = "Barlow-SemiBold"
TITLE_WIDTH = 480
TITLE_HEIGHT = 126
TITLE_SIZES = range(50, 19, -2)
TITLE_LINE_HEIGHT = 1.1


@lru_cache(maxsize=None)
def _embedded(*path):
    """ Base64 of a file of the app's public folder """
    with open(frappe.get_app_path("bnovate", "public", *path), "rb") as f:
        return base64.b64encode(f.read()).decode("ascii")


@lru_cache(maxsize=None)
def _title_font():
    return ImageFont.truetype(frappe.get_app_path("bnovate", "public", "fonts", TITLE_FONT + ".ttf"), 100)


def _wrap(text, size):
    """ Greedy word wrap of text for the title at this font size (pt). Return the lines and the width of the widest. """
    font, scale = _title_font(), size / 100.0
    lines, line = [], ""
    for word in text.split():
        candidate = (line + " " + word).strip()
        if not line or font.getlength(candidate) * scale <= TITLE_WIDTH:
            line = candidate
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines, max([font.getlength(l) * scale for l in lines] or [0])


def fit_title(title):
    """ Lines and font size (pt) to print the title in its box on the cover: the largest size at which it fits. """
    title = " ".join((title or "").split())
    for size in TITLE_SIZES:
        lines, width = _wrap(title, size)
        if width <= TITLE_WIDTH and len(lines) * size * TITLE_LINE_HEIGHT <= TITLE_HEIGHT:
            return lines, size

    # Does not fit even at the smallest size: cut it.
    size = TITLE_SIZES[-1]
    lines, _width = _wrap(title, size)
    max_lines = int(TITLE_HEIGHT // (size * TITLE_LINE_HEIGHT))
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] += "…"
    return lines, size


def get_branded_page_pdf(kicker, title, rows=(), minimal=False):
    """ Return a full page with the bNovate branding as PDF bytes: the cover, or the page that introduces the appendices.

    kicker: small text above the title. title: big title. rows: (label, value) pairs under the title.
    minimal: no logo and contact details, just a gradient at the bottom.
    """
    title_lines, title_size = fit_title(title)
    html = frappe.render_template("bnovate/doctype/sales_proposal/bn_sales_proposal_cover.html", {
        "kicker": kicker,
        "title_lines": title_lines,
        "title_size": title_size,
        "title_line_height": round(title_size * TITLE_LINE_HEIGHT, 2),
        "rows": rows,
        "minimal": minimal,
        "contact": CONTACT,
        "fonts": {name: _embedded("fonts", name + ".ttf") for name in FONTS},
        "images": {name: _embedded("img", "cover", name + ".png") for name in ("cover_bg", "logo_white")},
    })

    return pdfkit.from_string(html, False, options={
        "page-size": "A4",
        "margin-top": "0", "margin-bottom": "0", "margin-left": "0", "margin-right": "0",
        "disable-smart-shrinking": "",
        "print-media-type": "",
        "background": "",
        "images": "",
        "quiet": "",
        "encoding": "UTF-8",
        "disable-javascript": "",
        "disable-local-file-access": "",
    })


def get_cover_pdf(title, date, contact=None):
    """ Return the cover page as PDF bytes.

    title: big title. date: date of the proposal. contact: name of the sales contact of the customer.
    """
    rows = [(_("Date"), formatdate(date, DATE_FORMAT) if date else "")]
    if contact:
        rows.append((_("Your contact"), contact))
    return get_branded_page_pdf(_("Sales Proposal"), title, rows)


def get_appendix_pdf():
    """ Return the page that separates the cover letter from the appendices (quotations and attached PDFs), as PDF bytes. """
    return get_branded_page_pdf(_("Sales Proposal"), _("Appendix"), minimal=True)


def get_appendices(doc):
    """ The PDFs of the Appendices table of a Sales Proposal, in the order of the table, as a list of PdfFileReader. """
    readers = []
    for row in doc.appendices:
        try:
            file = frappe.get_all("File", filters={"file_url": row.file}, limit_page_length=1)[0]
            reader = PdfFileReader(io.BytesIO(frappe.get_doc("File", file.name).get_content()), strict=False)
            if reader.isEncrypted:
                reader.decrypt("")
            reader.getNumPages()
        except Exception:
            frappe.throw(_("The appendix {0} could not be read as a PDF.").format(row.title or row.file))
        readers.append(reader)
    return readers


def get_print_pdf(doctype, name, print_format, lang=None):
    """ PDF of a document with a print format, rendered like the print preview does: in the default language of the
    print format, else the given language, else the language of the document, else the user's.
    """
    doc = frappe.get_doc(doctype, name)
    doc.check_permission("read")

    print_format_doc = get_print_format_doc(print_format, meta=frappe.get_meta(doctype))
    lang = (print_format_doc and print_format_doc.default_print_language) or lang or doc.get("language") or frappe.local.lang

    previous_lang = frappe.local.lang
    try:
        frappe.local.lang = lang
        return frappe.get_print(doctype, name, print_format=print_format, as_pdf=True)
    finally:
        frappe.local.lang = previous_lang


def _in_language(lang, function, *args):
    """ Call function with the language of the proposal. """
    previous_lang = frappe.local.lang
    try:
        frappe.local.lang = lang or previous_lang
        return function(*args)
    finally:
        frappe.local.lang = previous_lang


def get_sales_proposal_pdf(name):
    """ PDF of a Sales Proposal: cover, cover letter (if there is one) and the variants (if they are described), then the appendices
    (if there are any): the page that introduces them, the linked quotations in the order of the table, and the PDFs of the
    Appendices table.
    """
    doc = frappe.get_doc("Sales Proposal", name)
    doc.check_permission("read")

    appendices = get_appendices(doc)

    # What to print, in order. Each job makes the PDF of one part.
    jobs = [lambda: _in_language(doc.language, get_cover_pdf, doc.title or doc.customer_name, doc.transaction_date, doc.sales_contact_name)]
    if strip_html(doc.cover_letter or "").strip() or any(row.variant_title for row in doc.quotations):
        jobs.append(lambda: get_print_pdf("Sales Proposal", name, LETTER_PRINT_FORMAT, doc.language))
    if appendices or doc.quotations:
        jobs.append(lambda: _in_language(doc.language, get_appendix_pdf))
    for row in doc.quotations:
        jobs.append(lambda quotation=row.quotation: get_print_pdf("Quotation", quotation, QUOTATION_PRINT_FORMAT, doc.language))

    readers = [PdfFileReader(io.BytesIO(job())) for job in jobs]
    readers.extend(appendices)

    writer = PdfFileWriter()
    for reader in readers:
        writer.appendPagesFromReader(reader)
    return get_file_data_from_writer(writer)


@frappe.whitelist()
def download_sales_proposal_pdf(name):
    """ Download a Sales Proposal as PDF. """
    frappe.local.response.filename = "{0}.pdf".format(name)
    frappe.local.response.filecontent = get_sales_proposal_pdf(name)
    frappe.local.response.type = "pdf"


@lru_cache(maxsize=None)
def _code_version():
    """ Hash of the code and template that make the PDF: a change invalidates the PDFs made before. """
    h = hashlib.sha1()
    for path in (os.path.splitext(__file__)[0] + ".py", frappe.get_app_path("bnovate", "bnovate", "doctype", "sales_proposal", "bn_sales_proposal_cover.html")):
        with open(path, "rb") as f:
            h.update(f.read())
    return h.hexdigest()


def get_pdf_signature(doc):
    """ Fingerprint of everything the PDF of a Sales Proposal is made from: the proposal (which includes its cover letter, variants and the tables of
    quotations and appendices), the quotations, the appendix files, the two print formats and the code. When it is the same, the PDF would be the same.

    Cheaper and more reliable than comparing PDFs: the bytes of two PDFs of the same content are never equal (they embed dates).
    Not covered: changes to Items (image, descriptions) and to the letterhead, which do not change the quotations. Download makes a fresh PDF
    for those cases.
    """
    quotations = [row.quotation for row in doc.quotations if row.quotation]
    urls = [row.file for row in doc.appendices if row.file]
    inputs = [
        doc.name, doc.modified, doc.language or frappe.local.lang, _code_version(),
        frappe.get_all("Quotation", filters={"name": ["in", quotations]}, fields=["name", "modified"], order_by="name", as_list=True) if quotations else [],
        frappe.get_all("File", filters={"file_url": ["in", urls]}, fields=["file_url", "content_hash", "modified"], order_by="file_url", as_list=True) if urls else [],
        frappe.get_all("Print Format", filters={"name": ["in", [LETTER_PRINT_FORMAT, QUOTATION_PRINT_FORMAT]]}, fields=["name", "modified"], order_by="name", as_list=True),
    ]
    return hashlib.sha1(json.dumps(inputs, default=str).encode("utf-8")).hexdigest()


@frappe.whitelist()
def create_email_pdf(name):
    """ PDF of a Sales Proposal for the email dialog, attached to the proposal.

    If nothing changed since the last one (see get_pdf_signature()), that one is returned: no new PDF, no new attachment. Otherwise a new one is
    made and replaces it, so the proposal has at most one such PDF. The one that was sent stays with the email (Frappe attaches a copy to the
    Communication, and only removes a file from the disk when no other record uses it).

    Return the file as the email dialog expects it (name, file_name, file_url, file_size, is_private), plus the signature and `replaced`, the name of
    the file that was removed, for the form.
    """
    doc = frappe.get_doc("Sales Proposal", name)
    doc.check_permission("read")

    signature = get_pdf_signature(doc)

    previous = frappe.get_doc("File", doc.pdf_file) if doc.pdf_file and frappe.db.exists("File", doc.pdf_file) else None
    if previous and doc.pdf_signature == signature and previous.exists_on_disk():
        return {"name": previous.name, "file_name": previous.file_name, "file_url": previous.file_url, "file_size": previous.file_size,
                "is_private": 1, "signature": signature}

    pdf = get_sales_proposal_pdf(name)

    replaced = None
    if previous:
        replaced = previous.name
        frappe.delete_doc("File", previous.name, ignore_permissions=True)

    file = frappe.get_doc({
        "doctype": "File",
        "file_name": "{0} {1}.pdf".format(name, frappe.utils.now_datetime().strftime("%Y-%m-%d %H%M")),
        "content": pdf,
        "is_private": 1,
        "attached_to_doctype": "Sales Proposal",
        "attached_to_name": name,
    })
    previous_limit = frappe.conf.get("max_file_size")
    frappe.conf.max_file_size = EMAIL_PDF_MAX_SIZE  # for this request only
    try:
        file.insert(ignore_permissions=True)
    finally:
        frappe.conf.max_file_size = previous_limit

    # update_modified=False: the signature includes the date of the proposal
    frappe.db.set_value("Sales Proposal", name, {"pdf_file": file.name, "pdf_signature": signature}, update_modified=False)
    return {"name": file.name, "file_name": file.file_name, "file_url": file.file_url, "file_size": len(pdf),
            "is_private": 1, "signature": signature, "replaced": replaced}
