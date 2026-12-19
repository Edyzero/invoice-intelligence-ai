"""Idempotent reference data seeding for fictional vendors and purchase orders."""

from __future__ import annotations

import json
import re
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import PurchaseOrder, Vendor


def normalize_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()


def seed_reference_data(db: Session, repo_root: Path | None = None) -> dict[str, int]:
    """Load synthetic vendors and purchase orders from committed data/samples/ JSONs."""
    root = repo_root or get_settings().repo_root
    vendors_file = root / "data" / "samples" / "vendors.json"
    pos_file = root / "data" / "samples" / "purchase_orders.json"

    vendors_added = 0
    pos_added = 0

    if vendors_file.exists():
        vendors_data = json.loads(vendors_file.read_text(encoding="utf-8"))
        existing_codes = set(db.scalars(select(Vendor.vendor_code)).all())
        for v in vendors_data:
            if v["vendor_code"] in existing_codes:
                continue
            db.add(
                Vendor(
                    vendor_code=v["vendor_code"],
                    name=v["name"],
                    normalized_name=normalize_name(v["name"]),
                    default_currency=v.get("default_currency", "USD"),
                    default_tax_rate=str(v.get("default_tax_rate", "0.08")),
                    synthetic_tax_id=v.get("synthetic_tax_id", "00-0000000"),
                    status=v.get("status", "ACTIVE"),
                )
            )
            vendors_added += 1

    if pos_file.exists():
        pos_data = json.loads(pos_file.read_text(encoding="utf-8"))
        existing_pos = set(db.scalars(select(PurchaseOrder.po_number)).all())
        for po in pos_data:
            if po["po_number"] in existing_pos:
                continue
            db.add(
                PurchaseOrder(
                    po_number=po["po_number"],
                    vendor_code=po["vendor_code"],
                    vendor_name=po["vendor_name"],
                    currency=po["currency"],
                    expected_tax_rate=str(po.get("expected_tax_rate", "0.08")),
                    subtotal=str(po["subtotal"]),
                    tax=str(po["tax"]),
                    total=str(po["total"]),
                    status=po.get("status", "OPEN"),
                    issue_date=po["issue_date"],
                    line_items_json=po.get("line_items", []),
                )
            )
            pos_added += 1

    if vendors_added or pos_added:
        db.commit()
    return {"vendors_added": vendors_added, "purchase_orders_added": pos_added}
