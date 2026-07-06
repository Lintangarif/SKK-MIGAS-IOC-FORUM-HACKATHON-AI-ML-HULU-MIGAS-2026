"""
Compliance Engine - PTK 007 SKK Migas (v2)
5-Layer Neuro-Symbolic Architecture.
Layer 2: Deterministic rule engine (no LLM).
Layer 4: Gemma3:4B narrator with strict structured prompt (no decision-making).
"""

import json
import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional
from datetime import datetime


# ============================================================
# ENUMS & DATA MODELS
# ============================================================

class ComplianceStatus(Enum):
    COMPLIANT = "COMPLIANT"
    REVIEW_NEEDED = "REVIEW_NEEDED"
    NON_COMPLIANT = "NON_COMPLIANT"


class Severity(Enum):
    CRITICAL = "CRITICAL"
    MAJOR = "MAJOR"
    MINOR = "MINOR"


@dataclass
class Flag:
    rule_id: str
    parameter: str
    severity: Severity
    message: str
    expected: str
    actual: str


@dataclass
class RuleResult:
    rule_id: str
    parameter: str
    passed: bool
    score: float
    max_score: float
    flags: list = field(default_factory=list)


@dataclass
class ComplianceReport:
    contract_id: str
    timestamp: str
    total_score: float
    max_possible_score: float
    status: ComplianceStatus
    results: list = field(default_factory=list)
    flags: list = field(default_factory=list)
    llm_narrative: Optional[str] = None


# ============================================================
# PTK 007 RULES - UPSTREAM OIL & GAS SPECIFIC
# ============================================================

PTK007_RULES = {
    "R001": {
        "name": "Ambang Batas Nilai Kontrak",
        "description": "Kesesuaian metode pengadaan dengan nilai kontrak per PTK 007 Rev-04",
        "max_score": 20,
        "severity": Severity.CRITICAL,
        "thresholds": {
            "pengadaan_langsung": 500_000_000,
            "pemilihan_langsung": 5_000_000_000,
            "pelelangan_umum": float("inf"),
            "penunjukan_langsung": float("inf"),
        }
    },
    "R002": {
        "name": "Kelengkapan Dokumen Wajib",
        "description": "Ketersediaan dokumen pendukung pengadaan sesuai PTK 007",
        "max_score": 20,
        "severity": Severity.CRITICAL,
        "required_documents": [
            "kerangka_acuan_kerja",
            "harga_perkiraan_sendiri",
            "spesifikasi_teknis",
            "rencana_anggaran_biaya",
            "surat_pernyataan_minat",
        ]
    },
    "R003": {
        "name": "Jangka Waktu Kontrak",
        "description": "Durasi kontrak dalam batas wajar operasi hulu migas",
        "max_score": 15,
        "severity": Severity.MAJOR,
        "max_duration_days": 730,
        "min_duration_days": 14,
    },
    "R004": {
        "name": "Klausul Mandatori Kontrak",
        "description": "Keberadaan klausul wajib dalam kontrak hulu migas",
        "max_score": 20,
        "severity": Severity.CRITICAL,
        "mandatory_clauses": [
            "force_majeure",
            "penyelesaian_sengketa",
            "sanksi_keterlambatan",
            "jaminan_pelaksanaan",
            "keselamatan_kerja",
        ]
    },
    "R005": {
        "name": "Klausul Tata Kelola & Kepatuhan",
        "description": "Klausul governance wajib untuk kontrak hulu migas",
        "max_score": 15,
        "severity": Severity.MAJOR,
        "governance_clauses": [
            "anti_korupsi",
            "kerahasiaan",
            "hukum_berlaku",
        ]
    },
    "R006": {
        "name": "Identitas dan Kelengkapan Data Kontrak",
        "description": "Kelengkapan informasi dasar kontrak",
        "max_score": 10,
        "severity": Severity.MINOR,
        "required_fields": [
            "contract_id",
            "vendor_name",
            "nilai_kontrak",
            "metode_pengadaan",
            "tanggal_mulai",
            "tanggal_selesai",
        ]
    },
}


# ============================================================
# LAYER 2: RULE ENGINE (DETERMINISTIC, NO LLM)
# ============================================================

class RuleEngine:
    """
    Pure deterministic compliance validator.
    Every decision is traceable to a specific rule + threshold.
    No LLM involvement. 100% reproducible.
    """

    def __init__(self, rules: dict = None):
        self.rules = rules or PTK007_RULES

    def validate(self, contract_data: dict) -> ComplianceReport:
        results = []
        all_flags = []

        checks = [
            self._check_threshold,
            self._check_documents,
            self._check_duration,
            self._check_mandatory_clauses,
            self._check_governance_clauses,
            self._check_data_completeness,
        ]

        for check in checks:
            result = check(contract_data)
            results.append(result)
            all_flags.extend(result.flags)

        total_score = sum(r.score for r in results)
        max_score = sum(r.max_score for r in results)
        percentage = (total_score / max_score * 100) if max_score > 0 else 0

        if percentage >= 85:
            status = ComplianceStatus.COMPLIANT
        elif percentage >= 50:
            status = ComplianceStatus.REVIEW_NEEDED
        else:
            status = ComplianceStatus.NON_COMPLIANT

        return ComplianceReport(
            contract_id=contract_data.get("contract_id", "UNKNOWN"),
            timestamp=datetime.now().isoformat(),
            total_score=total_score,
            max_possible_score=max_score,
            status=status,
            results=results,
            flags=all_flags,
        )

    def _check_threshold(self, data: dict) -> RuleResult:
        rule = self.rules["R001"]
        metode = data.get("metode_pengadaan", "").lower()
        nilai = data.get("nilai_kontrak", 0)
        threshold = rule["thresholds"].get(metode)

        if threshold is None:
            return RuleResult(
                rule_id="R001", parameter=rule["name"],
                passed=False, score=0, max_score=rule["max_score"],
                flags=[Flag(
                    rule_id="R001", parameter=rule["name"],
                    severity=rule["severity"],
                    message=f"Metode pengadaan '{metode}' tidak dikenali dalam PTK 007",
                    expected="pengadaan_langsung / pemilihan_langsung / pelelangan_umum / penunjukan_langsung",
                    actual=metode or "(kosong)",
                )]
            )

        passed = nilai <= threshold
        flags = []
        if not passed:
            flags.append(Flag(
                rule_id="R001", parameter=rule["name"],
                severity=rule["severity"],
                message=f"Nilai kontrak Rp {nilai:,.0f} melebihi batas Rp {threshold:,.0f} untuk metode {metode}",
                expected=f"<= Rp {threshold:,.0f}",
                actual=f"Rp {nilai:,.0f}",
            ))

        return RuleResult(
            rule_id="R001", parameter=rule["name"],
            passed=passed, score=rule["max_score"] if passed else 0,
            max_score=rule["max_score"], flags=flags,
        )

    def _check_documents(self, data: dict) -> RuleResult:
        rule = self.rules["R002"]
        present = data.get("dokumen_tersedia", [])
        required = rule["required_documents"]
        missing = [d for d in required if d not in present]
        score_per = rule["max_score"] / len(required)
        score = score_per * (len(required) - len(missing))

        flags = [
            Flag(
                rule_id="R002", parameter=rule["name"],
                severity=rule["severity"],
                message=f"Dokumen wajib tidak ditemukan: {doc.replace('_', ' ').title()}",
                expected="Tersedia", actual="Tidak ditemukan",
            )
            for doc in missing
        ]

        return RuleResult(
            rule_id="R002", parameter=rule["name"],
            passed=len(missing) == 0, score=round(score, 2),
            max_score=rule["max_score"], flags=flags,
        )

    def _check_duration(self, data: dict) -> RuleResult:
        rule = self.rules["R003"]
        durasi = data.get("durasi_hari", 0)

        if durasi == 0:
            return RuleResult(
                rule_id="R003", parameter=rule["name"],
                passed=False, score=0, max_score=rule["max_score"],
                flags=[Flag(
                    rule_id="R003", parameter=rule["name"],
                    severity=rule["severity"],
                    message="Durasi kontrak tidak dapat dihitung (tanggal tidak lengkap)",
                    expected=f"{rule['min_duration_days']}-{rule['max_duration_days']} hari",
                    actual="0 hari (data tidak tersedia)",
                )]
            )

        passed = rule["min_duration_days"] <= durasi <= rule["max_duration_days"]
        flags = []
        if not passed:
            flags.append(Flag(
                rule_id="R003", parameter=rule["name"],
                severity=rule["severity"],
                message=f"Durasi {durasi} hari di luar batas {rule['min_duration_days']}-{rule['max_duration_days']} hari",
                expected=f"{rule['min_duration_days']}-{rule['max_duration_days']} hari",
                actual=f"{durasi} hari",
            ))

        return RuleResult(
            rule_id="R003", parameter=rule["name"],
            passed=passed, score=rule["max_score"] if passed else 0,
            max_score=rule["max_score"], flags=flags,
        )

    def _check_mandatory_clauses(self, data: dict) -> RuleResult:
        rule = self.rules["R004"]
        found = data.get("klausul_ditemukan", [])
        required = rule["mandatory_clauses"]
        missing = [c for c in required if c not in found]
        score_per = rule["max_score"] / len(required)
        score = score_per * (len(required) - len(missing))

        flags = [
            Flag(
                rule_id="R004", parameter=rule["name"],
                severity=rule["severity"],
                message=f"Klausul mandatori tidak ditemukan: {c.replace('_', ' ').title()}",
                expected="Tersedia", actual="Tidak ditemukan",
            )
            for c in missing
        ]

        return RuleResult(
            rule_id="R004", parameter=rule["name"],
            passed=len(missing) == 0, score=round(score, 2),
            max_score=rule["max_score"], flags=flags,
        )

    def _check_governance_clauses(self, data: dict) -> RuleResult:
        rule = self.rules["R005"]
        found = data.get("klausul_ditemukan", [])
        required = rule["governance_clauses"]
        missing = [c for c in required if c not in found]
        score_per = rule["max_score"] / len(required)
        score = score_per * (len(required) - len(missing))

        flags = [
            Flag(
                rule_id="R005", parameter=rule["name"],
                severity=rule["severity"],
                message=f"Klausul governance tidak ditemukan: {c.replace('_', ' ').title()}",
                expected="Tersedia", actual="Tidak ditemukan",
            )
            for c in missing
        ]

        return RuleResult(
            rule_id="R005", parameter=rule["name"],
            passed=len(missing) == 0, score=round(score, 2),
            max_score=rule["max_score"], flags=flags,
        )

    def _check_data_completeness(self, data: dict) -> RuleResult:
        rule = self.rules["R006"]
        required = rule["required_fields"]
        missing = [f for f in required if not data.get(f)]
        score_per = rule["max_score"] / len(required)
        score = score_per * (len(required) - len(missing))

        flags = [
            Flag(
                rule_id="R006", parameter=rule["name"],
                severity=rule["severity"],
                message=f"Data kontrak tidak lengkap: {f.replace('_', ' ').title()}",
                expected="Terisi", actual="Kosong",
            )
            for f in missing
        ]

        return RuleResult(
            rule_id="R006", parameter=rule["name"],
            passed=len(missing) == 0, score=round(score, 2),
            max_score=rule["max_score"], flags=flags,
        )


# ============================================================
# LAYER 4: GEMMA3 NARRATOR (NO DECISION-MAKING)
# ============================================================

class GemmaNarrator:
    """
    LLM layer that ONLY writes narrative from pre-decided data.
    Receives: structured JSON verdict + FAISS evidence.
    Returns: human-readable narrative.
    The LLM CANNOT change the verdict. It only explains it.
    """

    def __init__(self, base_url: str = "http://localhost:11434", model: str = "gemma3:4b"):
        self.base_url = base_url
        self.model = model
        self.api_endpoint = f"{base_url}/api/generate"

    def generate_narrative(self, verdict_json: dict, evidence_texts: list[str]) -> dict:
        prompt = self._build_strict_prompt(verdict_json, evidence_texts)

        try:
            import requests
            response = requests.post(
                self.api_endpoint,
                json={
                    "model": self.model,
                    "prompt": prompt,
                    "stream": False,
                    "options": {
                        "temperature": 0.05,
                        "top_p": 0.85,
                        "num_predict": 400,
                        "repeat_penalty": 1.2,
                    }
                },
                timeout=90,
            )
            response.raise_for_status()
            result = response.json()
            narrative = result.get("response", "")

            # Post-validation: strip any verdict override attempts
            narrative = self._sanitize_output(narrative, verdict_json)

            return {
                "status": "success",
                "narrative": narrative,
                "model": self.model,
                "tokens_used": result.get("eval_count", 0),
            }
        except ImportError:
            return {"status": "error", "message": "requests library not installed"}
        except Exception as e:
            return {"status": "error", "message": str(e)}

    def _build_strict_prompt(self, verdict: dict, evidence: list[str]) -> str:
        evidence_text = "\n---\n".join(evidence) if evidence else "(tidak ada kutipan tersedia)"

        return f"""INSTRUKSI KETAT:
Kamu adalah penulis laporan audit. Kamu TIDAK BOLEH mengubah vonis.
Tugasmu HANYA menulis narasi penjelasan berdasarkan data di bawah.

DATA VONIS (sudah final, TIDAK BOLEH diubah):
- Contract ID: {verdict.get('contract_id')}
- Status: {verdict.get('status')}
- Score: {verdict.get('compliance_score')}/{verdict.get('max_score')}

TEMUAN:
{json.dumps(verdict.get('flags', []), indent=2, ensure_ascii=False)}

KUTIPAN REGULASI PTK 007:
{evidence_text}

TUGAS:
Tulis ringkasan audit dalam 3-5 paragraf bahasa Indonesia formal.
- Paragraf 1: Ringkasan status compliance kontrak.
- Paragraf 2-3: Jelaskan temuan berdasarkan data flags di atas.
- Paragraf 4: Kutip regulasi PTK 007 yang relevan.
- Paragraf 5: Rekomendasi tindak lanjut.

LARANGAN:
- JANGAN mengubah status vonis dari data di atas.
- JANGAN mengarang nomor pasal yang tidak ada di kutipan.
- JANGAN menambahkan temuan yang tidak ada di data flags.
- Jika kutipan regulasi tidak tersedia, tulis "Rujukan regulasi spesifik tidak tersedia dalam basis data."

NARASI:"""

    def _sanitize_output(self, narrative: str, verdict: dict) -> str:
        """
        Post-processing guard: if LLM output contradicts the verdict,
        prepend a warning. The badge/status shown to user always comes
        from Layer 2, never from this narrative.
        """
        status = verdict.get("status", "")
        contradictions = {
            "COMPLIANT": ["tidak patuh", "non-compliant", "non compliant", "tidak sesuai"],
            "NON_COMPLIANT": ["patuh sepenuhnya", "fully compliant", "sesuai sepenuhnya"],
        }

        check_phrases = contradictions.get(status, [])
        narrative_lower = narrative.lower()
        for phrase in check_phrases:
            if phrase in narrative_lower:
                warning = (
                    f"[PERINGATAN SISTEM: Narasi LLM mungkin mengandung inkonsistensi. "
                    f"Status resmi dari Rule Engine: {status}. "
                    f"Gunakan status Rule Engine sebagai acuan utama.]\n\n"
                )
                return warning + narrative
        return narrative


# ============================================================
# REPORT GENERATOR
# ============================================================

class ReportGenerator:

    @staticmethod
    def to_dict(report: ComplianceReport) -> dict:
        critical_count = sum(1 for f in report.flags if f.severity == Severity.CRITICAL)
        major_count = sum(1 for f in report.flags if f.severity == Severity.MAJOR)
        minor_count = sum(1 for f in report.flags if f.severity == Severity.MINOR)

        return {
            "contract_id": report.contract_id,
            "timestamp": report.timestamp,
            "compliance_score": report.total_score,
            "max_score": report.max_possible_score,
            "score_percentage": round(report.total_score / report.max_possible_score * 100, 1) if report.max_possible_score > 0 else 0,
            "status": report.status.value,
            "summary": {
                "total_rules_checked": len(report.results),
                "rules_passed": sum(1 for r in report.results if r.passed),
                "rules_failed": sum(1 for r in report.results if not r.passed),
                "critical_flags": critical_count,
                "major_flags": major_count,
                "minor_flags": minor_count,
            },
            "details": [
                {
                    "rule_id": r.rule_id,
                    "parameter": r.parameter,
                    "passed": r.passed,
                    "score": r.score,
                    "max_score": r.max_score,
                }
                for r in report.results
            ],
            "flags": [
                {
                    "rule_id": f.rule_id,
                    "parameter": f.parameter,
                    "severity": f.severity.value,
                    "message": f.message,
                    "expected": f.expected,
                    "actual": f.actual,
                }
                for f in report.flags
            ],
            "llm_narrative": report.llm_narrative,
        }

    @staticmethod
    def to_json(report: ComplianceReport, indent: int = 2) -> str:
        return json.dumps(ReportGenerator.to_dict(report), indent=indent, ensure_ascii=False)
