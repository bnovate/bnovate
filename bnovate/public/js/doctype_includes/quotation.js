/* Customisations for Quotation
 * 
 * Included by hooks.py to add client-side code
 * (same effect as writing a custom script)
 * 
 * - Removes legacy Create Subscription action
 */

frappe.ui.form.on("Quotation", {
    before_load(frm) {
        frm.dashboard.add_transactions({
            'items': ['Subscription Contract'],
            'label': 'Subscription',
        });
        frm.dashboard.add_transactions({
            'items': ['Service Report'],
            'label': __('Service'),
        });
        frm.dashboard.add_transactions({
            'items': ['Sales Proposal'],
            'label': __('Sales Proposal'),
        });
    },
    async dashboard_update(frm) {
        // Sales Proposals list the quotation in a child table: count them ourselves (see dashboards.py)
        if (frm.is_new()) return;

        const resp = await frappe.call({
            method: 'bnovate.bnovate.doctype.sales_proposal.sales_proposal.get_proposals_of_quotation',
            args: { quotation: frm.doc.name },
        });
        const names = resp.message || [];
        if (!names.length) return;

        frm.dashboard.set_badge_count('Sales Proposal', 0, names.length, names);
        $(frm.dashboard.transactions_area).find('.document-link[data-doctype="Sales Proposal"] a').removeAttr('disabled');
    },
    onload(frm) {
        frm.set_query("custom_shipping_rule", () => {
            return {
                filters: {
                    country: frm.doc.shipping_country,
                    company: frm.doc.company,
                }
            }
        })
    },
    setup(frm) {
        frm.custom_make_buttons['Subscription'] = 'Make Subscription';
        frm.cscript['Make Subscription'] = function () {
            frappe.model.open_mapped_doc({
                method: "bnovate.bnovate.doctype.subscription_contract.subscription_contract.make_from_quotation",
                frm: cur_frm
            });
        }
    },
    refresh(frm) {
        setTimeout(() => {
            frm.remove_custom_button("Subscription", "Create")
            if (frm.doc.docstatus == 1 && frm.doc.status !== 'Lost') {
                if (!frm.doc.valid_till || frappe.datetime.get_diff(frm.doc.valid_till, frappe.datetime.get_today()) >= 0) {
                    frm.add_custom_button(__('Subscription'),
                        frm.cscript['Make Subscription'], __('Create'));
                }
            };
        }, 500);
    },

    async party_name(frm) {

        if (frm.doc.quotation_to != "Customer") {
            return;
        }

        // Get default discount
        let resp = await frappe.db.get_value("Customer", { name: frm.doc.party_name }, "default_discount");
        const default_discount = resp.message.default_discount || 0;
        frm.set_value("default_discount", default_discount);

        bnovate.utils.set_item_discounts(frm);
    },

    apply_default_discount(frm) {
        bnovate.utils.set_item_discounts(frm);
    },

    custom_shipping_rule(frm) {
        if (frm.doc.custom_shipping_rule) {
            return frappe.call({
                method: 'bnovate.bnovate.doctype.custom_shipping_rule.custom_shipping_rule.apply_rule',
                args: {
                    doc: frm.doc,
                },
                callback: (r) => {
                    if (!r.exc) {
                        frm.refresh_fields();
                        frm.cscript.calculate_taxes_and_totals();
                    }
                },
                error: () => frm.set_value('custom_shipping_rule', ''),
            })
        } else {
            frm.cscript.calculate_taxes_and_totals();
        }

    },

    async translate_all(frm) {
        if (!frm.doc.language) {
            frappe.msgprint(__("Please select a Print Language first."));
            return;
        }

        // The texts of all the lines. Leave out the empty ones: an empty string in the request makes the model skip other texts.
        const lines = [...frm.doc.items, ...(frm.doc.optional_items || [])];
        const texts = lines.map(line => {
            const text = {};
            if (line.section_header) text.section_header = line.section_header;
            if (line.item_name) text.item_name = line.item_name;
            if (line.description) text.description = line.description;
            return text;
        });

        // The model follows the system instructions and the glossary of bNovate Settings
        const translations = await bnovate.ai.translate(texts, frm.doc.language);

        lines.forEach((line, i) => {
            const t = translations[i];
            if (t.section_header) frappe.model.set_value(line.doctype, line.name, "section_header", t.section_header);
            if (t.item_name) frappe.model.set_value(line.doctype, line.name, "item_name", t.item_name);
            if (t.description) frappe.model.set_value(line.doctype, line.name, "description", t.description);
        });
    },
})

frappe.ui.form.on('Quotation Item', {
    async price_list_rate(frm, cdt, cdn) {
        if (frm.doc.ignore_default_discount) {
            return;
        }

        await frappe.model.set_value(cdt, cdn, "discount_percentage", frm.doc.default_discount);
    },

    async translate(frm, cdt, cdn) {
        if (!frm.doc.language) {
            frappe.msgprint(__("Please select a Print Language first."));
            return;
        }

        const line = locals[cdt][cdn];
        const text = {};
        if (line.section_header) text.section_header = line.section_header;
        if (line.item_name) text.item_name = line.item_name;
        if (line.description) text.description = line.description;

        const t = await bnovate.ai.translate(text, frm.doc.language);

        frappe.confirm(
            __('Are these translations suitable?<br><p><b>Section Header:</b></p> <p>{0}</p> <p><b>Item Name:</b></p> <p>{1}</p> <p><b>Description:</b></p> <p>{2}</p>',
                [t.section_header || "", t.item_name || "", t.description || ""]),
            function () {
                if (t.section_header) frappe.model.set_value(cdt, cdn, "section_header", t.section_header);
                if (t.item_name) frappe.model.set_value(cdt, cdn, "item_name", t.item_name);
                if (t.description) frappe.model.set_value(cdt, cdn, "description", t.description);
            },
            function () {
                // Do nothing on cancel
            }
        );
    }
})

frappe.ui.form.on("Quotation Item", {
    async item_code(frm, cdt, cdn) {
        // The category is fetched from the item only if the line has none: a line that changes item must take the one of the new item
        const row = locals[cdt][cdn];
        if (!row.item_code) return;
        const resp = await frappe.db.get_value("Item", row.item_code, "customer_expense_category");
        frappe.model.set_value(cdt, cdn, "customer_expense_category", (resp.message || {}).customer_expense_category || "");
    },
});
