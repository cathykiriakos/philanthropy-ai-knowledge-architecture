"""
Structured Data Ingestor — Phase 1: Bronze Layer Ingestion
==========================================================
Configurable ETL pipeline that ingests structured data from grants management
systems (Fluxx, Salesforce NPSP, Submittable) and financial systems into the
Bronze layer of the Lakehouse medallion architecture.

To adapt for a new data source: add a connector class that inherits from
BaseGrantsConnector and register it in CONNECTOR_REGISTRY below.

Usage:
    python -m src.ingestion.structured_ingestor --source fluxx --batch-date 2024-01-15
"""

from __future__ import annotations

import hashlib
import json
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Iterator

import yaml

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------


@dataclass
class IngestionRecord:
    """A single record as it enters the Bronze layer."""

    source_system: str
    record_type: str          # e.g. "grant", "organization", "disbursement"
    source_id: str            # Primary key in the source system
    payload: dict[str, Any]   # Raw fields — never modified
    ingested_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    batch_id: str = ""
    content_hash: str = ""

    def __post_init__(self) -> None:
        if not self.content_hash:
            self.content_hash = hashlib.sha256(
                json.dumps(self.payload, sort_keys=True, default=str).encode()
            ).hexdigest()
        if not self.batch_id:
            self.batch_id = f"{self.source_system}_{self.ingested_at.strftime('%Y%m%d_%H%M%S')}"


@dataclass
class IngestionResult:
    """Summary of a completed ingestion run."""

    source_system: str
    batch_id: str
    records_extracted: int = 0
    records_written: int = 0
    records_skipped: int = 0  # Duplicates (same content_hash already in Bronze)
    errors: list[str] = field(default_factory=list)
    started_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: datetime | None = None

    @property
    def success(self) -> bool:
        return len(self.errors) == 0


# ---------------------------------------------------------------------------
# Connector interface
# ---------------------------------------------------------------------------


class BaseGrantsConnector(ABC):
    """
    Abstract base for grants management system connectors.

    Implement `extract_records()` for each source system. The rest of the
    pipeline (hashing, dedup, Bronze write) is handled by StructuredIngestor.
    """

    def __init__(self, config: dict[str, Any]) -> None:
        self.config = config

    @property
    @abstractmethod
    def source_system_name(self) -> str:
        """Human-readable name of the source system."""

    @abstractmethod
    def extract_records(self, since: datetime | None = None) -> Iterator[dict[str, Any]]:
        """
        Yield raw records from the source system.

        Args:
            since: If provided, only extract records modified after this timestamp
                   (incremental / CDC mode). If None, perform a full extract.

        Yields:
            Raw record dicts. Must include a field that maps to `source_id`
            as configured in `config["connectors"][source]["id_field"]`.
        """


class FluxxConnector(BaseGrantsConnector):
    """
    Connector for Fluxx Grants Management System via REST API.

    Config keys:
        connectors.fluxx.base_url
        connectors.fluxx.client_id
        connectors.fluxx.client_secret
        connectors.fluxx.record_types  (list of Fluxx model names to extract)
    """

    @property
    def source_system_name(self) -> str:
        return "fluxx"

    def extract_records(self, since: datetime | None = None) -> Iterator[dict[str, Any]]:
        # In production: use the Fluxx REST API with OAuth2 authentication.
        # Fluxx supports `updated_at[gt]=<timestamp>` filters for incremental loads.
        #
        # Reference: https://fluxx.readme.io/docs/getting-started
        #
        # Example implementation outline:
        #   token = self._authenticate()
        #   for model in self.config["connectors"]["fluxx"]["record_types"]:
        #       page = 1
        #       while True:
        #           response = requests.get(
        #               f"{base_url}/api/rest/v2/{model}",
        #               headers={"Authorization": f"Bearer {token}"},
        #               params={"page": page, "per_page": 100,
        #                       "updated_at[gt]": since.isoformat() if since else None}
        #           )
        #           for record in response.json()["records"]:
        #               yield record
        #           if not response.json().get("next_page"):
        #               break
        #           page += 1
        logger.warning("FluxxConnector.extract_records: stub — replace with live API calls")
        yield from []


class SalesforceNPSPConnector(BaseGrantsConnector):
    """
    Connector for Salesforce Nonprofit Success Pack via simple-salesforce.

    Config keys:
        connectors.salesforce.username
        connectors.salesforce.password
        connectors.salesforce.security_token
        connectors.salesforce.objects  (list of Salesforce object API names)
    """

    @property
    def source_system_name(self) -> str:
        return "salesforce_npsp"

    def extract_records(self, since: datetime | None = None) -> Iterator[dict[str, Any]]:
        # In production: use simple-salesforce with SOQL queries.
        #
        # from simple_salesforce import Salesforce
        # sf = Salesforce(username=..., password=..., security_token=...)
        # for obj in self.config["connectors"]["salesforce"]["objects"]:
        #     where_clause = f"WHERE LastModifiedDate > {since.isoformat()}Z" if since else ""
        #     result = sf.query_all(f"SELECT FIELDS(ALL) FROM {obj} {where_clause}")
        #     for record in result["records"]:
        #         yield record
        logger.warning("SalesforceNPSPConnector.extract_records: stub — replace with live API calls")
        yield from []


class CSVFileConnector(BaseGrantsConnector):
    """
    Connector for CSV exports from any grants management system.
    Useful for initial data migration or systems without an API.

    Config keys:
        connectors.csv.file_path
        connectors.csv.record_type
        connectors.csv.id_column
    """

    @property
    def source_system_name(self) -> str:
        return "csv_export"

    def extract_records(self, since: datetime | None = None) -> Iterator[dict[str, Any]]:
        import csv
        file_path = self.config["connectors"]["csv"]["file_path"]
        with open(file_path, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                yield dict(row)


# ---------------------------------------------------------------------------
# Connector registry — add new connectors here
# ---------------------------------------------------------------------------

CONNECTOR_REGISTRY: dict[str, type[BaseGrantsConnector]] = {
    "fluxx": FluxxConnector,
    "salesforce_npsp": SalesforceNPSPConnector,
    "csv": CSVFileConnector,
}


# ---------------------------------------------------------------------------
# Ingestor
# ---------------------------------------------------------------------------


class StructuredIngestor:
    """
    Orchestrates extraction from a source system connector and writes to the
    Bronze layer with deduplication, metadata enrichment, and error handling.
    """

    def __init__(self, config_path: str = "config/config.yaml") -> None:
        with open(config_path) as f:
            self.config = yaml.safe_load(f)
        self._setup_logging()

    def _setup_logging(self) -> None:
        logging.basicConfig(
            level=self.config.get("logging", {}).get("level", "INFO"),
            format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
        )

    def _get_connector(self, source: str) -> BaseGrantsConnector:
        if source not in CONNECTOR_REGISTRY:
            raise ValueError(
                f"Unknown source '{source}'. "
                f"Available: {list(CONNECTOR_REGISTRY.keys())}"
            )
        return CONNECTOR_REGISTRY[source](self.config)

    def _write_to_bronze(self, records: list[IngestionRecord]) -> int:
        """
        Write records to the Bronze layer.

        In production (Databricks): use Delta Lake MERGE to upsert on
        (source_system, source_id, content_hash) — this ensures true
        append-only semantics while preventing exact duplicates.

        In local/Docker mode: write to PostgreSQL bronze schema tables.
        """
        platform = self.config.get("platform", {}).get("type", "standalone")

        if platform == "databricks":
            return self._write_databricks(records)
        else:
            return self._write_postgres(records)

    def _write_databricks(self, records: list[IngestionRecord]) -> int:
        # from delta.tables import DeltaTable
        # import pyspark.sql.functions as F
        # spark.createDataFrame([r.__dict__ for r in records]).write \
        #     .format("delta") \
        #     .mode("append") \
        #     .saveAsTable(f"{catalog}.bronze.{records[0].record_type}_raw")
        logger.info("Databricks Delta write: %d records (stub)", len(records))
        return len(records)

    def _write_postgres(self, records: list[IngestionRecord]) -> int:
        # import psycopg2, json
        # conn = psycopg2.connect(self.config["database"]["connection_string"])
        # with conn.cursor() as cur:
        #     for r in records:
        #         cur.execute(
        #             "INSERT INTO bronze.grants_raw (source_system, source_id, record_type, payload, ingested_at, batch_id, content_hash)"
        #             " VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (source_system, source_id, content_hash) DO NOTHING",
        #             (r.source_system, r.source_id, r.record_type, json.dumps(r.payload), r.ingested_at, r.batch_id, r.content_hash)
        #         )
        # conn.commit()
        logger.info("PostgreSQL write: %d records (stub)", len(records))
        return len(records)

    def run(
        self,
        source: str,
        record_type: str,
        id_field: str,
        since: datetime | None = None,
        batch_size: int = 500,
    ) -> IngestionResult:
        """
        Execute a full or incremental ingestion run.

        Args:
            source:       Connector key from CONNECTOR_REGISTRY
            record_type:  Logical type of record (e.g. "grant", "organization")
            id_field:     Field in raw record that serves as the source primary key
            since:        Incremental watermark. None = full extract.
            batch_size:   Records per write batch

        Returns:
            IngestionResult with counts and any errors encountered.
        """
        connector = self._get_connector(source)
        batch_id = f"{source}_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}"
        result = IngestionResult(source_system=source, batch_id=batch_id)

        logger.info(
            "Starting ingestion: source=%s record_type=%s since=%s",
            source, record_type, since
        )

        buffer: list[IngestionRecord] = []

        try:
            for raw in connector.extract_records(since=since):
                result.records_extracted += 1
                record = IngestionRecord(
                    source_system=source,
                    record_type=record_type,
                    source_id=str(raw.get(id_field, "")),
                    payload=raw,
                    batch_id=batch_id,
                )
                buffer.append(record)

                if len(buffer) >= batch_size:
                    written = self._write_to_bronze(buffer)
                    result.records_written += written
                    result.records_skipped += len(buffer) - written
                    buffer.clear()

            if buffer:
                written = self._write_to_bronze(buffer)
                result.records_written += written
                result.records_skipped += len(buffer) - written

        except Exception as exc:
            logger.exception("Ingestion failed: %s", exc)
            result.errors.append(str(exc))

        result.completed_at = datetime.now(timezone.utc)
        logger.info(
            "Ingestion complete: extracted=%d written=%d skipped=%d errors=%d",
            result.records_extracted,
            result.records_written,
            result.records_skipped,
            len(result.errors),
        )
        return result


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Run structured data ingestion to Bronze layer")
    parser.add_argument("--source", required=True, choices=list(CONNECTOR_REGISTRY.keys()))
    parser.add_argument("--record-type", required=True, help="e.g. grant, organization, disbursement")
    parser.add_argument("--id-field", default="id", help="Primary key field name in source records")
    parser.add_argument("--since", help="ISO 8601 datetime for incremental load (optional)")
    parser.add_argument("--config", default="config/config.yaml")
    args = parser.parse_args()

    since_dt = datetime.fromisoformat(args.since) if args.since else None
    ingestor = StructuredIngestor(config_path=args.config)
    result = ingestor.run(
        source=args.source,
        record_type=args.record_type,
        id_field=args.id_field,
        since=since_dt,
    )
    print(f"Result: {result}")
