"""
PII Detection and Masking — Phase 5: Governance
================================================
Automated PII detection with configurable masking strategies.
Drawn from NiData's Quality Validator agent pattern.

Supports: email, phone, SSN/EIN, names, addresses, financial account numbers.

Masking strategies:
  HASH      — consistent SHA-256 hash (preserves join-ability)
  REDACT    — replace with [REDACTED]
  TOKENIZE  — reversible token stored in a vault (for authorized re-identification)
  GENERALIZE — replace with a less-specific value (e.g., address → census tract)

Usage:
    from src.governance.pii_masking import PIIDetector, MaskingStrategy
    detector = PIIDetector()
    result = detector.scan_record({"email": "jane@example.org", "amount": 50000})
    masked = detector.mask_record(result)
"""

from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class PIIType(str, Enum):
    EMAIL = "email"
    PHONE = "phone"
    SSN = "ssn"
    EIN = "ein"
    CREDIT_CARD = "credit_card"
    BANK_ACCOUNT = "bank_account"
    FULL_NAME = "full_name"
    ADDRESS = "address"
    DATE_OF_BIRTH = "date_of_birth"
    IP_ADDRESS = "ip_address"


class MaskingStrategy(str, Enum):
    HASH = "HASH"
    REDACT = "REDACT"
    TOKENIZE = "TOKENIZE"
    GENERALIZE = "GENERALIZE"
    TRUNCATE = "TRUNCATE"


# ---------------------------------------------------------------------------
# PII patterns
# ---------------------------------------------------------------------------

PII_PATTERNS: dict[PIIType, re.Pattern] = {
    PIIType.EMAIL: re.compile(
        r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Z|a-z]{2,}\b"
    ),
    PIIType.PHONE: re.compile(
        r"\b(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b"
    ),
    PIIType.SSN: re.compile(
        r"\b\d{3}[-\s]?\d{2}[-\s]?\d{4}\b"
    ),
    PIIType.EIN: re.compile(
        r"\b\d{2}[-]?\d{7}\b"
    ),
    PIIType.CREDIT_CARD: re.compile(
        r"\b(?:4[0-9]{12}(?:[0-9]{3})?|5[1-5][0-9]{14}|3[47][0-9]{13}|6(?:011|5[0-9]{2})[0-9]{12})\b"
    ),
    PIIType.IP_ADDRESS: re.compile(
        r"\b(?:\d{1,3}\.){3}\d{1,3}\b"
    ),
    PIIType.DATE_OF_BIRTH: re.compile(
        r"\b(?:0?[1-9]|1[0-2])[/\-](?:0?[1-9]|[12]\d|3[01])[/\-](?:19|20)\d{2}\b"
    ),
}

# Default masking strategy per PII type
DEFAULT_STRATEGIES: dict[PIIType, MaskingStrategy] = {
    PIIType.EMAIL: MaskingStrategy.TOKENIZE,
    PIIType.PHONE: MaskingStrategy.REDACT,
    PIIType.SSN: MaskingStrategy.HASH,
    PIIType.EIN: MaskingStrategy.HASH,
    PIIType.CREDIT_CARD: MaskingStrategy.HASH,
    PIIType.BANK_ACCOUNT: MaskingStrategy.HASH,
    PIIType.FULL_NAME: MaskingStrategy.REDACT,
    PIIType.ADDRESS: MaskingStrategy.GENERALIZE,
    PIIType.DATE_OF_BIRTH: MaskingStrategy.GENERALIZE,
    PIIType.IP_ADDRESS: MaskingStrategy.HASH,
}


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------


@dataclass
class PIIFinding:
    field_name: str
    pii_type: PIIType
    original_value: str
    matched_pattern: str
    confidence: float         # 0.0 – 1.0


@dataclass
class ScanResult:
    record: dict[str, Any]
    findings: list[PIIFinding] = field(default_factory=list)
    contains_pii: bool = False

    def __post_init__(self) -> None:
        self.contains_pii = len(self.findings) > 0


# ---------------------------------------------------------------------------
# Detector
# ---------------------------------------------------------------------------


class PIIDetector:
    """
    Scans records and free-form text for PII patterns.
    Applies configurable masking strategies.
    """

    def __init__(
        self,
        strategy_overrides: dict[PIIType, MaskingStrategy] | None = None,
        confidence_threshold: float = 0.8,
    ) -> None:
        self.strategies = {**DEFAULT_STRATEGIES, **(strategy_overrides or {})}
        self.confidence_threshold = confidence_threshold

    def scan_value(self, field_name: str, value: str) -> list[PIIFinding]:
        """Scan a single string value for PII patterns."""
        findings = []
        for pii_type, pattern in PII_PATTERNS.items():
            matches = pattern.findall(str(value))
            if matches:
                findings.append(PIIFinding(
                    field_name=field_name,
                    pii_type=pii_type,
                    original_value=str(value),
                    matched_pattern=matches[0],
                    confidence=0.95,  # Regex match = high confidence
                ))
        return findings

    def scan_record(self, record: dict[str, Any]) -> ScanResult:
        """Scan all string fields in a record for PII."""
        all_findings = []
        for field_name, value in record.items():
            if isinstance(value, str) and value:
                all_findings.extend(self.scan_value(field_name, value))
        return ScanResult(record=record, findings=all_findings)

    def scan_text(self, text: str, field_name: str = "text") -> list[PIIFinding]:
        """Scan free-form text (e.g., document chunks) for PII."""
        return self.scan_value(field_name, text)

    def mask_value(self, value: str, pii_type: PIIType) -> str:
        """Apply the configured masking strategy to a value."""
        strategy = self.strategies.get(pii_type, MaskingStrategy.REDACT)

        if strategy == MaskingStrategy.HASH:
            return "HASH_" + hashlib.sha256(value.encode()).hexdigest()[:16]

        elif strategy == MaskingStrategy.REDACT:
            return "[REDACTED]"

        elif strategy == MaskingStrategy.TOKENIZE:
            # In production: store value in a secure vault and return a token
            # token_id = vault.store(value)
            # return f"TOK_{token_id}"
            return "TOK_" + hashlib.sha256(value.encode()).hexdigest()[:12]

        elif strategy == MaskingStrategy.GENERALIZE:
            if pii_type == PIIType.DATE_OF_BIRTH:
                # Generalize to year only
                match = re.search(r"(19|20)\d{2}", value)
                return f"{match.group(0)}-01-01" if match else "[REDACTED]"
            elif pii_type == PIIType.ADDRESS:
                # In production: geocode to census tract
                return "[CENSUS_TRACT_GENERALIZED]"
            return "[GENERALIZED]"

        elif strategy == MaskingStrategy.TRUNCATE:
            if len(value) > 4:
                return "*" * (len(value) - 4) + value[-4:]
            return "****"

        return "[REDACTED]"

    def mask_record(self, scan_result: ScanResult) -> dict[str, Any]:
        """
        Return a copy of the record with all PII findings masked.
        Fields with no PII are returned unchanged.
        """
        masked = dict(scan_result.record)
        for finding in scan_result.findings:
            if finding.confidence >= self.confidence_threshold:
                original = masked.get(finding.field_name, "")
                masked_value = self.mask_value(str(original), finding.pii_type)
                masked[finding.field_name] = masked_value
                logger.debug(
                    "Masked %s field '%s' using %s strategy",
                    finding.pii_type.value,
                    finding.field_name,
                    self.strategies.get(finding.pii_type, "REDACT").value,
                )
        return masked

    def mask_text(self, text: str) -> str:
        """
        Mask all PII occurrences within free-form text (e.g., document chunks).
        Replaces matched patterns in-place.
        """
        masked = text
        for pii_type, pattern in PII_PATTERNS.items():
            strategy = self.strategies.get(pii_type, MaskingStrategy.REDACT)

            def _replace(match: re.Match) -> str:
                return self.mask_value(match.group(0), pii_type)

            masked = pattern.sub(_replace, masked)
        return masked


# ---------------------------------------------------------------------------
# Batch processor for Silver layer
# ---------------------------------------------------------------------------


class SilverLayerPIIProcessor:
    """
    Processes all records in a Silver layer table and produces:
    1. A masked version of the table (for general access)
    2. A PII detection results log (for governance audit trail)

    In production: reads from Delta/PostgreSQL, writes masked records back,
    and appends to pii_detection_results table.
    """

    def __init__(self, config_path: str = "config/config.yaml") -> None:
        import yaml
        with open(config_path) as f:
            config = yaml.safe_load(f)

        pii_config = config.get("governance", {}).get("pii", {})
        strategy_overrides = {
            PIIType(k): MaskingStrategy(v)
            for k, v in pii_config.get("strategy_overrides", {}).items()
        }
        self.detector = PIIDetector(strategy_overrides=strategy_overrides)

    def process_batch(
        self, records: list[dict[str, Any]]
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """
        Process a batch of records.

        Returns:
            (masked_records, pii_audit_log)
        """
        masked_records = []
        audit_log = []

        for record in records:
            scan_result = self.detector.scan_record(record)
            masked = self.detector.mask_record(scan_result)
            masked_records.append(masked)

            for finding in scan_result.findings:
                audit_log.append({
                    "record_id": record.get("id", "unknown"),
                    "field_name": finding.field_name,
                    "pii_type": finding.pii_type.value,
                    "masking_strategy": self.detector.strategies.get(
                        finding.pii_type, MaskingStrategy.REDACT
                    ).value,
                    "confidence": finding.confidence,
                })

        return masked_records, audit_log
