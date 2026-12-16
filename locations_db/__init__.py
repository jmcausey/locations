"""Read-only Python interface to the canonical GeoNames SQLite database.

Build the database with scripts/build_database.py, then use this module to
search and resolve canonical places without duplicating the GeoNames schema.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any


class LocationDatabase:
    """Small read-only query interface for a built locations.sqlite3 snapshot."""

    def __init__(self, database: str | Path):
        self.path = Path(database)
        if not self.path.is_file():
            raise FileNotFoundError(f"Locations database not found: {self.path}")
        self._db = sqlite3.connect(
            f"file:{self.path.resolve()}?mode=ro", uri=True, check_same_thread=False
        )
        self._db.row_factory = sqlite3.Row

    def close(self) -> None:
        self._db.close()

    def __enter__(self) -> "LocationDatabase":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    @staticmethod
    def _display_name(row: dict[str, Any]) -> str:
        parts = [row.get("city")]
        region = row.get("state_province")
        country = row.get("country")
        if region:
            parts.append(region)
        if country:
            parts.append(country)
        return ", ".join(part for part in parts if part)

    def search(
        self, query: str = "", *, country_code: str | None = None,
        state: str | None = None, limit: int = 20, offset: int = 0,
    ) -> list[dict[str, Any]]:
        """Search populated places and return canonical GeoNames records."""
        limit = min(max(int(limit), 1), 500)
        offset = max(int(offset), 0)
        clauses: list[str] = []
        params: list[Any] = []
        if query.strip():
            term = f"%{query.strip()}%"
            clauses.append("(city LIKE ? COLLATE NOCASE OR ascii_name LIKE ? COLLATE NOCASE)")
            params.extend((term, term))
        if country_code:
            clauses.append("country_code = ? COLLATE NOCASE")
            params.append(country_code.strip())
        if state:
            clauses.append("(state_province = ? COLLATE NOCASE OR state_province_code = ? COLLATE NOCASE)")
            params.extend((state.strip(), state.strip()))
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        rows = self._db.execute(
            "SELECT * FROM location_hierarchy" + where +
            " ORDER BY population DESC, city COLLATE NOCASE, geoname_id LIMIT ? OFFSET ?",
            [*params, limit, offset],
        ).fetchall()
        results = []
        for item in rows:
            row = dict(item)
            row["display_name"] = self._display_name(row)
            results.append(row)
        return results

    def get(self, geoname_id: int) -> dict[str, Any] | None:
        """Return one canonical place by its stable GeoNames ID."""
        row = self._db.execute(
            "SELECT * FROM location_hierarchy WHERE geoname_id = ?",
            (int(geoname_id),),
        ).fetchone()
        if row is None:
            return None
        result = dict(row)
        result["display_name"] = self._display_name(result)
        return result

    def resolve(self, query: str, *, country_code: str | None = None) -> dict[str, Any] | None:
        """Resolve a text query to the highest-population matching place."""
        rows = self.search(query, country_code=country_code, limit=1)
        return rows[0] if rows else None
