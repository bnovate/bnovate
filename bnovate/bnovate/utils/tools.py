# -*- coding: utf-8 -*-
# (C) 2026, bNovate
"""Tools for agents

Each function here is a tool: whitelisted (so it is also an HTTP endpoint, `/api/method/bnovate.bnovate.utils.tools.<function>`), with a docstring that
says what it does and what its arguments mean, because that is what the agent reads. They are filtered by the permissions of the user.

list_templates: the document templates (a Quotation or a Sales Order that people duplicate to start a new one). A template is marked with a tag:
"Template", or "Service Model" for the service quotations. A Quotation template has a purpose (field "Template Purpose": when to choose it), listed here,
and instructions (field "Template Instructions": how to adapt it when it is used). The full template, with its instructions, is the standard
`GET /api/resource/Quotation/<name>`.

    GET /api/method/bnovate.bnovate.utils.tools.list_templates?doctype=Quotation&tag=Template&query=repair

get_product_knowledge: the text that tells what the products are, what goes with what, and when to recommend them (bNovate Settings, "Product Knowledge").
The cover letter and the proposals of a Sales Dossier are written with the same text.

    GET /api/method/bnovate.bnovate.utils.tools.get_product_knowledge
"""

import frappe
from frappe import _

from bnovate.bnovate.utils import ai

# The doctypes that have templates, with the field that holds the purpose of the template (if any).
TEMPLATE_DOCTYPES = {
    "Quotation": "template_purpose",
    "Sales Order": None,
}


@frappe.whitelist()
def list_templates(doctype="Quotation", tag="Template", query=None, start=0, limit=100):
    """ The templates of a doctype, by title, with their purpose (when to choose it) if the doctype has one.

    The instructions to adapt a template (field "template_instructions" of a Quotation) are in the full document, not in this list.

    Args:
        doctype: "Quotation" (default) or "Sales Order".
        tag: only the templates that have this tag. "Template" (default), or "Service Model" for the service quotations.
        query: only the templates that have this text in their name, title or purpose.
        start, limit: paging. 100 templates by default.
    """
    if doctype not in TEMPLATE_DOCTYPES:
        frappe.throw(_("There are no templates for {0}. Templates are available for: {1}").format(doctype, ", ".join(TEMPLATE_DOCTYPES)))
    purpose_field = TEMPLATE_DOCTYPES[doctype]

    fields = ["name", "title", "language", "currency", "modified", "_user_tags as tags"]
    search_fields = ["name", "title"]
    if purpose_field:
        fields.append(purpose_field + " as purpose")
        search_fields.append(purpose_field)

    query = (query or "").strip()
    templates = frappe.get_list(
        doctype, fields=fields, order_by="title asc, name asc", limit_start=int(start), limit_page_length=int(limit),
        filters=[[doctype, "_user_tags", "like", "%{0}%".format(tag)]],
        or_filters=[[doctype, field, "like", "%{0}%".format(query)] for field in search_fields] if query else None,
    )
    for template in templates:
        template.tags = [tag for tag in (template.tags or "").split(",") if tag]
    return templates


@frappe.whitelist()
def get_product_knowledge():
    """ What bNovate sells: for each product what it is, what it includes and works with (cartridges, add-ons, services), who it is for, and the rules about what
    can be sold together (for example which cartridges fit which instrument, and what an instrument is always sold with).

    Read it before choosing products for a customer or checking a quotation. The rules are firm. The positioning is guidance: put it in your own words.
    Item codes (in brackets) are the codes of the ERP: prices are not in this text, they come from the quotation or the item.

    Returns the text, in plain text with headings.
    """
    return ai.get_product_knowledge()
