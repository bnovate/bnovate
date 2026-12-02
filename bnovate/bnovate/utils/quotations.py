# (C) 2026, bNovate
#
# Helpers for the print format of the Quotation (they are exposed to Jinja in hooks.py), the cost simulation of the Sales Proposal and the
# quotation templates API, so that they all show the same figures.

import re

from frappe.utils import flt


# Price indication items (table "optional_items" of a Quotation)
# ----------------------------------------------------------------
# The lines of this table show a price only. ERPNext only calculates the lines of the table "Items", so the amounts of an optional line
# are 0 (and they stay 0: a report that adds up Quotation Item amounts must not count them as quoted value). The form does calculate the
# rate of an optional line, from its list price and its discount, like for any line, so the amount to show is its quantity times its
# stored rate. It is calculated when it is displayed.

def get_optional_rate(row):
    """ Unit price of an optional line after its discount: the rate stored on the line, as calculated by the form. """
    return flt(row.get("rate"))


def get_optional_amount(row):
    """ Quantity times the unit price after discount, rounded to 2 decimals: the amount to show for an optional line. """
    return flt(flt(row.get("qty")) * get_optional_rate(row), 2)


# Section titles
# --------------
# The section header of a Quotation Item usually starts with a letter that identifies the section, and that the print format repeats in
# the subtotal ("Subtotal A").

# Either 1 to 4 letters or digits followed by a closing parenthesis ("A) Title", "A)Title", "A1) Title"), or a single capital letter
# or a number of 1 or 2 digits followed by a full stop or a colon, by a dash, or only by a space ("A. Title", "A - Title", "A Title").
SECTION_TAG = re.compile(r"^\s*(?:([A-Za-z0-9]{1,4})\)|([A-Z]|\d{1,2})(?:[.:]\s|\s+[-\u2013\u2014:]\s|\s))")


def get_section_tag(title):
    """ The tag of a section title: "A" for "A) Title", "A. Title", "A - Title" and "A Title". Empty if the title does not start with one. """
    match = SECTION_TAG.match(title or "")
    return (match.group(1) or match.group(2)) if match else ""


def split_section_title(title):
    """ The tag and the text of a section title: ("A", "Title") for "A) Title", "A. Title", "A - Title" and "A Title", ("", "Title") if there is no tag. """
    title = title or ""
    match = SECTION_TAG.match(title)
    if not match:
        return "", title.strip()
    return (match.group(1) or match.group(2)), title[match.end():].strip()
