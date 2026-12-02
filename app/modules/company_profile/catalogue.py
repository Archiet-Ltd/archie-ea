"""The company profile field catalogue (ECB-01).

Groups follow the UK Find a Tender Central Digital Platform supplier groups
(core business information, accreditations, financial information, connected
persons). Every entry is stored as a ``ProfileFact`` so each carries
visibility and provenance; there are no flat columns without metadata.
"""

from __future__ import annotations

from dataclasses import dataclass

GROUP_CORE = "core_business"
GROUP_ACCREDITATIONS = "accreditations"
GROUP_FINANCIAL = "financial"
GROUP_PERSONS = "connected_persons"


@dataclass(frozen=True)
class FieldSpec:
    key: str
    group: str
    label: str
    required: bool = False
    personal: bool = False


_FIELDS = (
    FieldSpec("legal_name", GROUP_CORE, "Legal name", required=True),
    FieldSpec("company_number", GROUP_CORE, "Company number", required=True),
    FieldSpec("incorporation_date", GROUP_CORE, "Incorporation date"),
    FieldSpec("pic_number", GROUP_CORE, "PIC number"),
    FieldSpec("registered_office", GROUP_CORE, "Registered office", required=True),
    FieldSpec("trading_address", GROUP_CORE, "Trading address"),
    FieldSpec("sic_code", GROUP_CORE, "SIC code"),
    FieldSpec("duns_number", GROUP_CORE, "DUNS number"),
    FieldSpec("employee_count", GROUP_CORE, "Employee count"),
    FieldSpec("accreditations", GROUP_ACCREDITATIONS, "Accreditations"),
    FieldSpec("vat_status", GROUP_FINANCIAL, "VAT status", required=True),
    FieldSpec("turnover_band", GROUP_FINANCIAL, "Turnover band"),
    FieldSpec("filed_accounts_date", GROUP_FINANCIAL, "Filed accounts date"),
    # Personal data about one individual: always stored against a person_ref so
    # the right to erasure can find every value (ECB-32).
    FieldSpec("director", GROUP_PERSONS, "Director", personal=True),
    FieldSpec("connected_person", GROUP_PERSONS, "Connected person", personal=True),
    FieldSpec("person_address", GROUP_PERSONS, "Person address", personal=True),
    FieldSpec("person_bio", GROUP_PERSONS, "Person bio", personal=True),
)

FIELD_CATALOGUE: dict[str, FieldSpec] = {spec.key: spec for spec in _FIELDS}
REQUIRED_KEYS = tuple(spec.key for spec in _FIELDS if spec.required)

VAT_REGISTERED = "registered"
VAT_NOT_REGISTERED = "not_registered"
VAT_STATUSES = (VAT_REGISTERED, VAT_NOT_REGISTERED)
VAT_NOT_REGISTERED_TEXT = "not VAT registered"

COVER_TYPES = (
    "public_liability",
    "professional_indemnity",
    "employers_liability",
    "cyber",
    "product_liability",
    "other",
)

REDACTED = "[redacted-erasure]"
