# src/__init__.py
"""
carrefour_receipts_api: extract, model and analyze personal Carrefour receipts.

Modules:
    elt: dlt extract-load of receipts, Drive orders and loyalty JSON into DuckDB.
    categorization: product subcategory and pack size, read from the labels.
    assistant: natural-language questions over the marts, and label classification.
    user_api_extractor: classes to fetch data from the Carrefour API endpoints.
"""

name = "carrefour_receipts_api"
