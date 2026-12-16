"""Explore and clean Bruno's two workbooks, then load the result into SQLite.

Run: python3 pipeline/cleaning/prepare_tableurs.py
"""

import json
import re
import sqlite3
import unicodedata
from collections import Counter
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from openpyxl import load_workbook


ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw" / "01-Tableurs-de-Bruno"
OUT = ROOT / "data" / "prepared"
QUOTE_FILE = RAW / "SUIVI DEVIS 2026 v3 FINAL (2).xlsx"
PLANNING_FILE = RAW / "planning poses 2026.xlsx"


def text(value):
    return " ".join(str(value or "").split())


def key(value):
    value = unicodedata.normalize("NFKD", text(value).lower())
    return "".join(char for char in value if not unicodedata.combining(char))


def workbook_rows(path):
    sheet = load_workbook(path, data_only=True, read_only=True).worksheets[0]
    values = iter(sheet.values)
    next(values)  # exercise banner
    columns = [text(value) for value in next(values)]
    for row_number, values in enumerate(values, 3):
        if any(value is not None and text(value) for value in values):
            yield row_number, dict(zip(columns, values))


def quote_id(raw):
    match = re.fullmatch(r"(?:D2026-|D|2026/)(\d+)", text(raw), re.I)
    return f"D2026-{int(match.group(1)):03d}" if match else None


def date(raw):
    if isinstance(raw, datetime):
        return raw.date().isoformat()
    value = text(raw)
    for pattern in ("%d/%m/%Y", "%d-%m-%Y", "%d-%m-%y", "%d/%m"):
        try:
            parsed = datetime.strptime(value, pattern)
            if pattern == "%d/%m":
                parsed = parsed.replace(year=2026)
            return parsed.date().isoformat()
        except ValueError:
            pass
    return None


def cents(raw):
    if raw is None or text(raw) in ("", "?"):
        return None
    value = text(raw).replace("€", "").replace(" ", "").replace("\u202f", "")
    value = value.replace(",", ".")
    try:
        return int((Decimal(value) * 100).quantize(Decimal("1")))
    except InvalidOperation:
        return None


def hours(raw):
    if raw is None or text(raw) in ("", "?"):
        return None
    value = text(raw).lower().removesuffix("h").strip().replace(",", ".")
    try:
        number = Decimal(value)
    except InvalidOperation:
        return None
    return float(number) if number.is_finite() and number >= 0 else None


def tax_rate(raw):
    match = re.search(r"\d+(?:[,.]\d+)?", text(raw))
    if not match:
        return None
    rate = float(match.group().replace(",", "."))
    return rate if rate in (5.5, 10.0, 20.0) else None


def status(raw):
    return {
        "signe": "signed", "envoye": "sent", "perdu": "lost",
        "relance 2x": "follow_up", "en attente": "pending",
        "a refaire": "redo",
    }.get(key(raw))


def clean_quotes():
    quotes, duplicates, conflicts, seen = [], [], [], {}
    source_count = 0
    for row_number, raw in workbook_rows(QUOTE_FILE):
        source_count += 1
        record = {
            "quote_id": quote_id(raw["N°"]), "raw_id": text(raw["N°"]),
            "date": date(raw["date"]), "client": text(raw["client"]),
            "client_key": key(raw["client"]), "city": text(raw["ville"]),
            "description": text(raw["objet"]), "amount_cents": cents(raw["montant"]),
            "amount_basis": "unknown", "vat_rate_pct": tax_rate(raw["TVA?"]),
            "status": status(raw["statut"]), "raw_status": text(raw["statut"]),
            "follow_up": text(raw["relance"]), "note": text(raw["remarque"]),
            "source_file": str(QUOTE_FILE.relative_to(ROOT)), "source_row": row_number,
        }
        issues = []
        for field in ("quote_id", "date", "amount_cents", "vat_rate_pct", "status"):
            if record[field] is None:
                issues.append(f"{field}_needs_review")
        record["issues"] = issues
        identifier = record["quote_id"]
        if identifier is not None and identifier in seen:
            previous = seen[identifier]
            comparable = (
                "raw_id", "date", "client", "city", "description", "amount_cents",
                "vat_rate_pct", "status", "raw_status", "follow_up", "note",
            )
            differences = [field for field in comparable if previous[field] != record[field]]
            if not differences:
                duplicates.append({"quote_id": identifier, "kept_row": previous["source_row"], "duplicate_row": row_number})
                continue
            conflicts.append({
                "quote_id": identifier, "first_row": previous["source_row"],
                "other_row": row_number, "different_fields": differences,
            })
            record["issues"].append("quote_id_conflict")
            if "quote_id_conflict" not in previous["issues"]:
                previous["issues"].append("quote_id_conflict")
        else:
            seen[identifier] = record
        quotes.append(record)
    return {"source_file": str(QUOTE_FILE.relative_to(ROOT)), "source_rows": source_count,
            "quotes": quotes, "exact_duplicates": duplicates, "quote_id_conflicts": conflicts}


def clean_planning():
    poses = []
    for row_number, raw in workbook_rows(PLANNING_FILE):
        planned = hours(raw["heures prévues"])
        actual = hours(raw["heures réelles"])
        poses.append({
            "pose_id": f"POSE-{row_number:03d}", "week": text(raw["semaine"]),
            "day": text(raw["jour"]), "team": text(raw["équipe"]),
            "client": text(raw["client"]), "client_key": key(raw["client"]),
            "address": text(raw["adresse"]), "work": text(raw["ouvrage"]),
            "planned_hours": planned, "actual_hours": actual,
            "overrun_hours": max(actual - planned, 0) if planned is not None and actual is not None else None,
            "note": text(raw["note"]), "source_file": str(PLANNING_FILE.relative_to(ROOT)),
            "source_row": row_number,
        })
    return {"source_file": str(PLANNING_FILE.relative_to(ROOT)), "source_rows": len(poses), "poses": poses}


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load_sqlite(path, quote_data, planning_data):
    with sqlite3.connect(path) as database:
        database.executescript("""
            DROP TABLE IF EXISTS quotes;
            DROP TABLE IF EXISTS planning;
            CREATE TABLE quotes (
                quote_id TEXT, date TEXT, client TEXT, client_key TEXT, city TEXT,
                description TEXT, amount_cents INTEGER, amount_basis TEXT,
                vat_rate_pct REAL, status TEXT, raw_status TEXT, follow_up TEXT,
                note TEXT, issues_json TEXT, source_file TEXT, source_row INTEGER
            );
            CREATE TABLE planning (
                pose_id TEXT PRIMARY KEY, week TEXT, day TEXT, team TEXT,
                client TEXT, client_key TEXT, address TEXT, work TEXT,
                planned_hours REAL, actual_hours REAL, overrun_hours REAL,
                note TEXT, source_file TEXT, source_row INTEGER
            );
        """)
        for q in quote_data["quotes"]:
            database.execute("INSERT INTO quotes VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
                q["quote_id"], q["date"], q["client"], q["client_key"], q["city"],
                q["description"], q["amount_cents"], q["amount_basis"], q["vat_rate_pct"],
                q["status"], q["raw_status"], q["follow_up"], q["note"],
                json.dumps(q["issues"]), q["source_file"], q["source_row"],
            ))
        for p in planning_data["poses"]:
            database.execute("INSERT INTO planning VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", tuple(p.values()))


def verify_sqlite(path, quote_data, planning_data):
    with sqlite3.connect(path) as database:
        count, amount = database.execute("SELECT COUNT(*), COALESCE(SUM(amount_cents), 0) FROM quotes").fetchone()
        pose_count = database.execute("SELECT COUNT(*) FROM planning").fetchone()[0]
    expected_amount = sum(quote["amount_cents"] or 0 for quote in quote_data["quotes"])
    if (count, amount, pose_count) != (len(quote_data["quotes"]), expected_amount, len(planning_data["poses"])):
        raise ValueError("Les comptes ou les montants JSON et SQLite ne concordent pas")
    return {"quotes": count, "amount_cents": amount, "poses": pose_count}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    quote_data = clean_quotes()
    planning_data = clean_planning()
    write_json(OUT / "devis_2026.json", quote_data)
    write_json(OUT / "planning_poses_2026.json", planning_data)
    load_sqlite(OUT / "ateliers_michel.sqlite", quote_data, planning_data)
    sql_check = verify_sqlite(OUT / "ateliers_michel.sqlite", quote_data, planning_data)
    profile = {
        "quotes_source_rows": quote_data["source_rows"],
        "quotes_kept": len(quote_data["quotes"]),
        "exact_duplicates": len(quote_data["exact_duplicates"]),
        "quote_id_conflicts": len(quote_data["quote_id_conflicts"]),
        "quote_issues": dict(Counter(issue for q in quote_data["quotes"] for issue in q["issues"])),
        "planning_rows": planning_data["source_rows"],
        "pose_overruns": sum(p["overrun_hours"] > 0 for p in planning_data["poses"] if p["overrun_hours"] is not None),
        "sqlite_verification": sql_check,
    }
    write_json(OUT / "profil_tableurs.json", profile)
    print(json.dumps(profile, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
