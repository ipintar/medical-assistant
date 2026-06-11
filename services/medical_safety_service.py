from dataclasses import dataclass
import logging
import re

from clients.open_fda_label_client import OpenFdaLabelClient
from clients.rxnav_client import RxNavClient
from dtos.report_dto import InteractionWarningDto, LabResultDto, MedicationDto

logger = logging.getLogger(__name__)


@dataclass
# Small internal container that keeps normalized medication context together.
class MedicationKnowledgeContext:
    display_name: str
    medication_name: str
    normalized_name: str
    rxcui: str | None
    label: dict | None


# Service that enriches extracted medications with safety correlations and warnings.
class MedicalSafetyService:
    def __init__(self, rxnav_client: RxNavClient, open_fda_label_client: OpenFdaLabelClient) -> None:
        self._rxnav_client = rxnav_client
        self._open_fda_label_client = open_fda_label_client

    def build_warnings(
        self,
        *,
        medications: list[MedicationDto],
        diagnoses: list[str],
        allergies: list[str],
        labs: list[LabResultDto],
    ) -> list[InteractionWarningDto]:
        logger.info(
            "Starting medical safety enrichment. medications=%s diagnoses=%s allergies=%s",
            len(medications),
            len(diagnoses),
            len(allergies),
        )
        knowledge = [self._build_medication_knowledge(medication) for medication in _deduplicate_medications(medications)]
        warnings: list[InteractionWarningDto] = []
        warnings.extend(self._build_medication_pair_warnings(knowledge))
        warnings.extend(self._build_condition_warnings(knowledge, diagnoses, allergies))
        warnings.extend(self._build_manual_clinical_rules(knowledge, diagnoses, labs))
        deduplicated_warnings = _deduplicate_warnings(warnings)
        logger.info(
            "Completed medical safety enrichment. medication_contexts=%s warnings=%s",
            len(knowledge),
            len(deduplicated_warnings),
        )
        return deduplicated_warnings

    def _build_medication_knowledge(self, medication: MedicationDto) -> MedicationKnowledgeContext:
        medication_name = medication.name.strip()
        display_name = medication.source_text or medication.name
        normalized_name = _normalize_text(medication_name)
        rxcui = self._rxnav_client.resolve_rxcui(medication_name)
        label = None

        if rxcui:
            label = self._open_fda_label_client.fetch_label_by_rxcui(rxcui)
        if label is None:
            label = self._open_fda_label_client.fetch_label_by_name(medication_name)

        logger.info(
            "Resolved medication knowledge. medication=%s normalized=%s has_rxcui=%s has_label=%s",
            medication_name,
            normalized_name,
            bool(rxcui),
            bool(label),
        )

        return MedicationKnowledgeContext(
            display_name=display_name,
            medication_name=medication_name,
            normalized_name=normalized_name,
            rxcui=rxcui,
            label=label,
        )

    def _build_medication_pair_warnings(
        self,
        knowledge: list[MedicationKnowledgeContext],
    ) -> list[InteractionWarningDto]:
        warnings: list[InteractionWarningDto] = []

        for current in knowledge:
            if not current.label:
                continue

            sections = _extract_sections(current.label)

            for other in knowledge:
                if other.display_name == current.display_name:
                    continue

                warning = _build_evidence_warning(
                    current_name=current.display_name,
                    other_name=other.display_name,
                    other_terms=_build_medication_search_terms(other),
                    sections=sections,
                    title=f"{current.display_name} and {other.display_name}",
                    source="openFDA label + RxNav normalization",
                    action=(
                        "Review the official prescribing information and confirm "
                        "whether the interaction is clinically relevant for this patient."
                    ),
                )
                if warning:
                    warnings.append(warning)

        return warnings

    def _build_condition_warnings(
        self,
        knowledge: list[MedicationKnowledgeContext],
        diagnoses: list[str],
        allergies: list[str],
    ) -> list[InteractionWarningDto]:
        warnings: list[InteractionWarningDto] = []
        diagnosis_terms = {item: _normalize_text(item) for item in _deduplicate_items(diagnoses)}
        allergy_terms = {item: _normalize_text(item) for item in _deduplicate_items(allergies)}

        for current in knowledge:
            if not current.label:
                continue

            sections = _extract_sections(current.label)

            for original_term, normalized_term in diagnosis_terms.items():
                warning = _build_evidence_warning(
                    current_name=current.display_name,
                    other_name=original_term,
                    other_terms={normalized_term},
                    sections=sections,
                    title=f"{current.display_name} and diagnosis context",
                    source="openFDA label + document diagnosis extraction",
                    action=(
                        "Check whether the diagnosis changes the safety profile, "
                        "monitoring plan, or prescribing decision."
                    ),
                )
                if warning:
                    warnings.append(warning)

            for original_term, normalized_term in allergy_terms.items():
                warning = _build_evidence_warning(
                    current_name=current.display_name,
                    other_name=original_term,
                    other_terms={normalized_term},
                    sections=sections,
                    title=f"{current.display_name} and allergy context",
                    source="openFDA label + document allergy extraction",
                    action=(
                        "Verify that the recorded allergy is not a contraindication "
                        "or ingredient-related warning for this medication."
                    ),
                )
                if warning:
                    warnings.append(warning)

        return warnings

    def _build_manual_clinical_rules(
        self,
        knowledge: list[MedicationKnowledgeContext],
        diagnoses: list[str],
        labs: list[LabResultDto],
    ) -> list[InteractionWarningDto]:
        warnings: list[InteractionWarningDto] = []
        diagnosis_terms = {_normalize_text(item) for item in diagnoses}
        potassium_value = _extract_numeric_lab_value(labs, "potassium")

        warfarin_medication = _find_medication_by_keywords(knowledge, {"warfarin"})
        nsaid_medications = [
            medication
            for medication in knowledge
            if medication.normalized_name in {"ibuprofen", "naproxen", "diclofenac", "ketoprofen"}
        ]
        ace_inhibitor_medications = [
            medication
            for medication in knowledge
            if medication.normalized_name in {"ramipril", "lisinopril", "enalapril", "perindopril"}
        ]

        if warfarin_medication:
            for nsaid_medication in nsaid_medications:
                warnings.append(
                    InteractionWarningDto(
                        severity="high",
                        title=f"{warfarin_medication.display_name} and {nsaid_medication.display_name}",
                        message=(
                            "Warfarin combined with an NSAID may increase bleeding risk, "
                            "especially when the INR is already elevated."
                        ),
                        action=(
                            "Review the need for NSAID therapy, assess bleeding risk, and "
                            "consider safer analgesic alternatives."
                        ),
                        medications=[warfarin_medication.display_name, nsaid_medication.display_name],
                        evidence="Manual clinical rule: anticoagulant + NSAID.",
                        source="Manual clinical rule",
                    )
                )

        has_chronic_kidney_disease = any(
            term in {"chronic kidney disease", "chronic kidney disease stage 3", "ckd", "renal impairment"}
            for term in diagnosis_terms
        )
        if has_chronic_kidney_disease:
            for nsaid_medication in nsaid_medications:
                warnings.append(
                    InteractionWarningDto(
                        severity="medium",
                        title=f"{nsaid_medication.display_name} and chronic kidney disease",
                        message="NSAID use may worsen kidney function in patients with chronic kidney disease.",
                        action="Review renal function, reassess NSAID exposure, and consider safer pain control options.",
                        medications=[nsaid_medication.display_name],
                        evidence="Manual clinical rule: CKD + NSAID.",
                        source="Manual clinical rule",
                    )
                )

        if potassium_value is not None and potassium_value >= 5.0:
            for ace_inhibitor_medication in ace_inhibitor_medications:
                warnings.append(
                    InteractionWarningDto(
                        severity="medium",
                        title=f"{ace_inhibitor_medication.display_name} and elevated potassium",
                        message="ACE inhibitor therapy may contribute to hyperkalemia when potassium is elevated.",
                        action="Review potassium trend, renal function, and whether ACE inhibitor dose adjustment is needed.",
                        medications=[ace_inhibitor_medication.display_name],
                        evidence=f"Manual clinical rule: potassium={potassium_value}.",
                        source="Manual clinical rule",
                    )
                )

        return warnings


def _build_evidence_warning(
    *,
    current_name: str,
    other_name: str,
    other_terms: set[str],
    sections: dict[str, str],
    title: str,
    source: str,
    action: str,
) -> InteractionWarningDto | None:
    severity_order = [
        ("contraindications", "high"),
        ("boxed_warning", "high"),
        ("drug_interactions", "medium"),
        ("warnings_and_cautions", "low"),
        ("warnings", "low"),
    ]

    for section_name, severity in severity_order:
        section_text = sections.get(section_name, "")
        matched_term = _find_matching_term(section_text, other_terms)
        if not matched_term:
            continue

        evidence = _extract_evidence_snippet(section_text, matched_term)
        return InteractionWarningDto(
            severity=severity,
            title=title,
            message=(
                f"Potential safety correlation detected between '{current_name}' "
                f"and '{other_name}' in the {section_name.replace('_', ' ')} section."
            ),
            action=action,
            medications=[current_name] if current_name == other_name else [current_name, other_name],
            evidence=evidence,
            source=source,
        )

    return None


def _extract_sections(label: dict) -> dict[str, str]:
    interesting_fields = [
        "contraindications",
        "boxed_warning",
        "drug_interactions",
        "warnings",
        "warnings_and_cautions",
    ]

    sections: dict[str, str] = {}

    for field_name in interesting_fields:
        value = label.get(field_name)
        if isinstance(value, list):
            sections[field_name] = " ".join(str(item) for item in value if item)
        elif isinstance(value, str):
            sections[field_name] = value
        else:
            sections[field_name] = ""

    return {key: _normalize_text(value) for key, value in sections.items()}


def _normalize_text(value: str) -> str:
    collapsed = re.sub(r"\s+", " ", value.lower()).strip()
    cleaned = re.sub(r"[^a-z0-9\s\-/]", " ", collapsed)
    return re.sub(r"\s+", " ", cleaned).strip()


def _find_matching_term(section_text: str, terms: set[str]) -> str | None:
    for term in sorted(terms, key=len, reverse=True):
        if len(term) < 3:
            continue
        if term in section_text:
            return term
    return None


def _extract_evidence_snippet(section_text: str, term: str) -> str:
    position = section_text.find(term)
    if position < 0:
        return section_text[:240].strip()

    start = max(0, position - 80)
    end = min(len(section_text), position + len(term) + 80)
    return section_text[start:end].strip()


def _deduplicate_items(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []

    for item in items:
        key = item.strip().lower()
        if not key or key in seen:
            continue
        seen.add(key)
        result.append(item.strip())

    return result


def _deduplicate_medications(medications: list[MedicationDto]) -> list[MedicationDto]:
    seen: set[str] = set()
    result: list[MedicationDto] = []

    for medication in medications:
        key = _normalize_text(medication.name)
        if not key or key in seen:
            continue
        seen.add(key)
        result.append(medication)

    return result


def _build_medication_search_terms(medication: MedicationKnowledgeContext) -> set[str]:
    search_terms = {medication.normalized_name}
    first_token = medication.normalized_name.split()[0] if medication.normalized_name.split() else ""
    if first_token:
        search_terms.add(first_token)
    for alias in _get_medication_class_aliases(medication.normalized_name):
        search_terms.add(alias)
    return {term for term in search_terms if term}


def _get_medication_class_aliases(normalized_name: str) -> set[str]:
    aliases: set[str] = set()
    if normalized_name in {"ibuprofen", "naproxen", "diclofenac", "ketoprofen"}:
        aliases.update({"nsaid", "nsaids", "nonsteroidal anti inflammatory"})
    if normalized_name == "warfarin":
        aliases.update({"anticoagulant"})
    if normalized_name in {"ramipril", "lisinopril", "enalapril", "perindopril"}:
        aliases.update({"ace inhibitor", "ace inhibitors"})
    return aliases


def _find_medication_by_keywords(
    knowledge: list[MedicationKnowledgeContext],
    keywords: set[str],
) -> MedicationKnowledgeContext | None:
    for medication in knowledge:
        if medication.normalized_name in keywords:
            return medication
    return None


def _extract_numeric_lab_value(labs: list[LabResultDto], lab_name: str) -> float | None:
    target_name = _normalize_text(lab_name)
    for lab in labs:
        if _normalize_text(lab.name) != target_name:
            continue
        if not lab.value:
            return None
        match = re.search(r"-?\d+(?:\.\d+)?", lab.value)
        if not match:
            return None
        try:
            return float(match.group(0))
        except ValueError:
            return None
    return None


def _deduplicate_warnings(warnings: list[InteractionWarningDto]) -> list[InteractionWarningDto]:
    seen: set[tuple[str, str, str]] = set()
    deduplicated: list[InteractionWarningDto] = []

    for warning in warnings:
        key = (
            warning.title.lower(),
            warning.message.lower(),
            (warning.evidence or "").lower(),
        )
        if key in seen:
            continue
        seen.add(key)
        deduplicated.append(warning)

    return deduplicated
