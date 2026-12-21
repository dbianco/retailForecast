# Decision 005: how a B2B opportunity carries its product category in Odoo

Status: accepted, 2026-12-21 (feature F5, `specs/005-b2b-known-demand/`).

## Context

The forecast needs the product category of each won B2B contract to turn its monthly value into units. Until now the category
existed only as text inside the opportunity name ("Cafe Norte: Dairy monthly supply"). Parsing names breaks as soon as a
salesperson renames a deal, so the category has to be structured data that the extractor carries into the lakehouse.

## Options compared

| Option | What it is | For | Against |
| --- | --- | --- | --- |
| **Tag** (chosen) | A standard `crm.tag` named `Cat: Dairy` on the opportunity | Standard Odoo feature, already used for the store (`S04 Nueva Cordoba`), already extracted (`tag_ids` on `crm.lead`, `crm.tag`), visible and editable in the normal CRM UI | Free text: a typo or a missing tag is possible, so the pipeline counts `no_category` and `multiple_category_tags` |
| Product line | `crm.lead` product lines (`sale` module, `sale_crm`) | Real products, quantities, prices | Needs the Sales app and a product catalogue in Odoo that mirrors the retail catalogue; heavier than a CRM-only deployment; a contract here is one monthly value, not a basket |
| Custom field | A selection field `x_category` on `crm.lead` | A closed list, no typos | A custom field per deployment, outside the standard UI filters, and one more field to maintain; it adds nothing a tag does not give for five values |

## Decision

Use one standard tag per category, `Cat: Beverages`, `Cat: Snacks`, `Cat: Dairy`, `Cat: Household`, `Cat: Personal Care`, exactly
one per opportunity. `dim_crm_tag` parses the text after `Cat: ` into `category`. The pipeline reads the tag and never the name.
Several category tags, or none, make the contract unusable and are counted in `gold_b2b_quality`.

The contract start date is an optional custom date field `x_contract_start`, created by the seed script through
`ir.model.fields`. The extractor asks for it only when `fields_get` lists it, and the pipeline falls back to the close date.

## Why no custom module

A custom Odoo module would give a closed category list and a proper field in the CRM form, but it means writing, packaging,
versioning and installing code in every Odoo database the extract reads, and keeping it compatible across Odoo upgrades.
The demo runs on Odoo 19 Community with the standard CRM app only, and the category is one of five fixed values. A tag
already does the job, the data-quality counts cover its weakness, and the manual field `x_contract_start` is created
through the API rather than shipped as a module. Stock Odoo stays stock.

## When to revisit

- Salespeople make category mistakes often enough that `no_category` or `multiple_category_tags` stays high: add a required
  selection field, ideally from a small module.
- The business needs several categories or quantities per contract: move to product lines (Sales app).
- The category list changes often: a tag is already the easiest to extend.
