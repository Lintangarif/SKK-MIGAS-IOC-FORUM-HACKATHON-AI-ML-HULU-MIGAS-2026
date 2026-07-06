"""
PDF Extractor - PTK 007 SKK Migas (v2)
Switched to PyMuPDF4LLM for better text fidelity and layout handling.
Robust regex with multiple pattern variants per field.
"""

import re
import json
from dataclasses import dataclass, field
from typing import Optional
from datetime import datetime


@dataclass
class ContractData:
    contract_id: str = ""
    vendor_name: str = ""
    metode_pengadaan: str = ""
    nilai_kontrak: float = 0
    mata_uang: str = "IDR"
    durasi_hari: int = 0
    tanggal_mulai: str = ""
    tanggal_selesai: str = ""
    ruang_lingkup: str = ""
    lokasi_kerja: str = ""
    dokumen_tersedia: list = field(default_factory=list)
    klausul_ditemukan: list = field(default_factory=list)
    raw_text: str = ""
    extraction_confidence: float = 0.0
    extraction_warnings: list = field(default_factory=list)


class PDFExtractor:
    """
    Extracts structured contract data from digital PDF.
    Uses PyMuPDF4LLM for reliable text extraction with layout-aware markdown output.
    Multiple regex variants per field to handle real-world format variation.
    """

    PATTERNS = {
        "contract_id": [r"(?:Nomor|No\.?)\s*[:\-]?\s*([A-Z0-9][\w\-\/\.]+)"],
        "vendor_name": [
            r"(?:Vendor|Penyedia|Pihak\s+Kedua)[^\n]{0,40}?(PT\s+[A-Z0-9][^\n]*?)(?=\s*(?:\||:|\n|$|No\.?\s*Kontrak|Nomor\s*Kontrak|Metode|Nilai|Tanggal|Dokumen|Pasal))",
            r"^\s*(?:\*\*)?\s*(PT\s+[A-Z0-9][^\n\|:]{2,}?)\s*(?:\*\*)?\s*$",
        ],
        "nilai_kontrak": [
            # Nangkep angka miliaran dengan titik dan abaikan ,- di belakang
            r"(?:Nilai|Harga|Total)\s*(?:Kontrak|Penawaran)?\s*[:\-]?\s*(?:Rp\.?\s*)?([\d\.]+)"
        ],
        "metode_pengadaan": [
            # Prioritas nangkep istilah teknis PTK 007
            r"(pelelangan[\s_]+umum|pemilihan[\s_]+langsung|penunjukan[\s_]+langsung|pengadaan[\s_]+langsung)"
        ],
        "tanggal_mulai": [
            r"\b(\d{1,2}[\-\/.]\d{1,2}[\-\/.]\d{2,4})\b",
            r"\b(\d{1,2}\s+(?:jan|januari|feb|februari|mar|maret|apr|april|mei|jun|juni|jul|juli|aug|agus|agustus|sep|september|okt|oktober|nov|november|des|desember)\s+\d{4})\b",
        ],
    }

    # Oil & gas upstream specific document types
    DOCUMENT_KEYWORDS = {
        "kerangka_acuan_kerja": ["kerangka acuan kerja", "kak", "terms of reference", "tor"],
        "harga_perkiraan_sendiri": ["harga perkiraan sendiri", "hps", "owner estimate", "oe", "harga perkiraan", "perkiraan sendiri"],
        "spesifikasi_teknis": ["spesifikasi teknis", "technical specification", "spec teknis", "spesifikasi", "spesifikasi tehnis", "spesifikasi tekhnis"],
        "rencana_anggaran_biaya": ["rencana anggaran biaya", "rab", "cost estimate", "bill of quantity"],
        "surat_pernyataan_minat": ["surat pernyataan minat", "letter of interest", "expression of interest", "surat minat", "pernyataan minat"],
        "izin_lingkungan": ["izin lingkungan", "amdal", "ukl-upl", "environmental permit"],
        "tkdn_certificate": ["tkdn", "tingkat komponen dalam negeri", "local content"],
        "jaminan_penawaran": ["jaminan penawaran", "bid bond", "bid guarantee"],
        "dokumen": ["dokumen", "dogumen", "dokuman"],
    }

    # Mandatory contract clauses for oil & gas upstream
    CLAUSE_KEYWORDS = {
        "force_majeure": ["force majeure", "keadaan kahar", "keadaan memaksa"],
        "penyelesaian_sengketa": ["penyelesaian sengketa", "dispute resolution", "arbitrase", "bani"],
        "sanksi_keterlambatan": ["sanksi keterlambatan", "denda keterlambatan", "liquidated damages", "ld"],
        "jaminan_pelaksanaan": ["jaminan pelaksanaan", "performance bond", "bank garansi pelaksanaan"],
        "keselamatan_kerja": ["keselamatan kerja", "k3", "hse", "health safety environment", "keselamatan dan kesehatan kerja"],
        "anti_korupsi": ["anti korupsi", "anti-corruption", "gratifikasi", "suap"],
        "kerahasiaan": ["kerahasiaan", "confidentiality", "non-disclosure"],
        "pengalihan_kontrak": ["pengalihan", "assignment", "subcontracting", "sub-kontrak"],
        "pemutusan_kontrak": ["pemutusan kontrak", "termination", "pengakhiran"],
        "hukum_berlaku": ["hukum yang berlaku", "governing law", "hukum indonesia", "hukum berlaku", "ketentuan hukum"],
    }

    METODE_MAP = {
        "pengadaan langsung": "pengadaan_langsung",
        "pemilihan langsung": "pemilihan_langsung",
        "pelelangan umum": "pelelangan_umum",
        "pelelangan terbatas": "pelelangan_umum",
        "penunjukan langsung": "penunjukan_langsung",
        "direct procurement": "pengadaan_langsung",
        "direct selection": "pemilihan_langsung",
        "open tender": "pelelangan_umum",
    }

    def extract_from_pdf(self, pdf_path: str) -> ContractData:
        raw_text = self._read_pdf(pdf_path)
        return self._parse_text(raw_text)

    def extract_from_text(self, raw_text: str) -> ContractData:
        return self._parse_text(raw_text)

    def _read_pdf(self, pdf_path: str) -> str:
        try:
            import pymupdf4llm
            import fitz
        except ImportError:
            raise ImportError("PyMuPDF4LLM required: pip install pymupdf4llm pymupdf")

        # Primary: markdown extraction keeps layout cues useful for regex + keyword scanning.
        md_text = pymupdf4llm.to_markdown(pdf_path) or ""
        if md_text.strip():
            return md_text

        # Fallback: direct page text extraction if markdown extraction returns empty output.
        full_text = []
        with fitz.open(pdf_path) as doc:
            for page in doc:
                full_text.append(page.get_text("text") or "")

        return "\n".join(full_text)

    def _parse_text(self, raw_text: str) -> ContractData:
        normalized_text = self._normalize_for_regex(raw_text)
        text_lower = normalized_text.lower()
        data = ContractData(raw_text=raw_text)
        fields_found = 0
        total_fields = 6  # contract_id, vendor, nilai, metode, tgl_mulai, tgl_selesai

        # Extract basic fields except date first.
        for field_name in ["contract_id", "vendor_name", "nilai_kontrak", "metode_pengadaan"]:
            patterns = self.PATTERNS[field_name]
            match_value = ""
            for pattern in patterns:
                match = re.search(pattern, normalized_text, re.IGNORECASE | re.MULTILINE)
                if not match:
                    continue
                match_value = match.group(1).strip()
                if field_name == "vendor_name":
                    match_value = self._clean_vendor_name(match_value)
                    if not match_value:
                        continue
                if field_name == "nilai_kontrak":
                    if "usd" in normalized_text.lower()[:match.start() + 50]:
                        data.mata_uang = "USD"
                    data.nilai_kontrak = self._parse_currency(match_value)
                elif field_name == "metode_pengadaan":
                    data.metode_pengadaan = self._normalize_metode(match_value)
                else:
                    setattr(data, field_name, match_value)
                fields_found += 1
                break

            if not match_value and field_name in ["contract_id", "vendor_name", "nilai_kontrak", "metode_pengadaan"]:
                data.extraction_warnings.append(f"Field '{field_name}' tidak ditemukan dalam dokumen")

        if not data.vendor_name:
            recovered_vendor = self._extract_vendor_name_fallback(normalized_text)
            if recovered_vendor:
                data.vendor_name = recovered_vendor
                fields_found += 1
                data.extraction_warnings = [
                    w for w in data.extraction_warnings if w != "Field 'vendor_name' tidak ditemukan dalam dokumen"
                ]

        # Extract dates using label-first then generic fallback.
        date_token = r"(\d{1,2}[\-\/.]\d{1,2}[\-\/.]\d{2,4}|\d{1,2}\s+\w+\s+\d{4})"
        tanggal_mulai_match = re.search(
            rf"(?:Tanggal\s*Mulai|Mulai)\s*[:\-]?\s*{date_token}",
            normalized_text,
            re.IGNORECASE,
        )
        tanggal_selesai_match = re.search(
            rf"(?:Tanggal\s*Selesai|Selesai|Berakhir)\s*[:\-]?\s*{date_token}",
            normalized_text,
            re.IGNORECASE,
        )

        if tanggal_mulai_match:
            data.tanggal_mulai = tanggal_mulai_match.group(1).strip()
            fields_found += 1
        if tanggal_selesai_match:
            data.tanggal_selesai = tanggal_selesai_match.group(1).strip()
            fields_found += 1

        if not data.tanggal_mulai or not data.tanggal_selesai:
            dates = []
            for date_pattern in self.PATTERNS["tanggal_mulai"]:
                dates.extend(re.findall(date_pattern, normalized_text, re.IGNORECASE))

            unique_dates = []
            for date_item in dates:
                cleaned_date = date_item.strip()
                if cleaned_date not in unique_dates:
                    unique_dates.append(cleaned_date)

            if not data.tanggal_mulai and unique_dates:
                data.tanggal_mulai = unique_dates[0]
                fields_found += 1
            if not data.tanggal_selesai and len(unique_dates) >= 2:
                data.tanggal_selesai = unique_dates[1]
                fields_found += 1

        if not data.tanggal_mulai:
            data.extraction_warnings.append("Field 'tanggal_mulai' tidak ditemukan dalam dokumen")
        if not data.tanggal_selesai:
            data.extraction_warnings.append("Field 'tanggal_selesai' tidak ditemukan dalam dokumen")

        # Duration calculation
        if data.tanggal_mulai and data.tanggal_selesai:
            data.durasi_hari = self._calculate_duration(data.tanggal_mulai, data.tanggal_selesai)

        # Document detection
        for doc_key, keywords in self.DOCUMENT_KEYWORDS.items():
            for kw in keywords:
                if kw in text_lower:
                    if doc_key not in data.dokumen_tersedia:
                        data.dokumen_tersedia.append(doc_key)
                    break

        # Tambahan manual buat nangkep TKDN yang nyempil di tabel
        tkdn_match = re.search(r"(\d+[\,\.]\d+)\%", raw_text)
        if tkdn_match:
            # Lu bisa simpen ini ke field baru atau dokumen_tersedia
            if "tkdn_certificate" not in data.dokumen_tersedia:
                data.dokumen_tersedia.append("tkdn_certificate")

        # Clause detection
        for clause_key, keywords in self.CLAUSE_KEYWORDS.items():
            for kw in keywords:
                if kw in text_lower:
                    if clause_key not in data.klausul_ditemukan:
                        data.klausul_ditemukan.append(clause_key)
                    break

        # Confidence score based on fields extracted
        data.extraction_confidence = round((fields_found / total_fields) * 100, 1)
        return data

    def _normalize_for_regex(self, text: str) -> str:
        # Bersihkan artefak markdown agar regex bekerja pada teks polos.
        cleaned = text.replace("\r\n", "\n")
        cleaned = cleaned.replace("**", "")
        cleaned = cleaned.replace("__", "")
        cleaned = cleaned.replace("`", "")
        cleaned = re.sub(r"\[(.*?)\]\([^\)]*\)", r"\1", cleaned)
        cleaned = re.sub(r"^\s{0,3}#+\s*", "", cleaned, flags=re.MULTILINE)
        cleaned = re.sub(r"[ \t]+", " ", cleaned)
        return cleaned

    def _extract_vendor_name_fallback(self, text: str) -> str:
        for line in text.splitlines():
            if re.search(r"vendor|penyedia|pihak\s+kedua", line, re.IGNORECASE):
                pt_match = re.search(r"(PT\s+[A-Z0-9][A-Za-z0-9&.,\-()/ ]{2,})", line, re.IGNORECASE)
                if pt_match:
                    return self._clean_vendor_name(pt_match.group(1))

        # Last fallback: first standalone PT line near top of document.
        for line in text.splitlines()[:40]:
            pt_match = re.search(r"^\s*(PT\s+[A-Z0-9][A-Za-z0-9&.,\-()/ ]{2,})\s*$", line, re.IGNORECASE)
            if pt_match:
                return self._clean_vendor_name(pt_match.group(1))
        return ""

    def _clean_vendor_name(self, value: str) -> str:
        # Potong vendor di delimiter tabel/label agar tidak over-capture.
        cleaned = value.strip(" -|:")
        cleaned = re.split(
            r"\s*(?:\||:|\n|No\.?\s*Kontrak|Nomor\s*Kontrak|Metode|Nilai|Tanggal|Dokumen|Pasal)\s*",
            cleaned,
            maxsplit=1,
            flags=re.IGNORECASE,
        )[0].strip(" -|:")
        return cleaned

    def _normalize_indonesian_date(self, value: str) -> str:
        month_map = {
            "jan": "01", "januari": "01",
            "feb": "02", "februari": "02",
            "mar": "03", "maret": "03",
            "apr": "04", "april": "04",
            "mei": "05",
            "jun": "06", "juni": "06",
            "jul": "07", "juli": "07",
            "agu": "08", "agus": "08", "agustus": "08", "aug": "08",
            "sep": "09", "sept": "09", "september": "09",
            "okt": "10", "oktober": "10", "oct": "10",
            "nov": "11", "november": "11",
            "des": "12", "desember": "12", "dec": "12",
        }
        compact = re.sub(r"\s+", " ", value.strip().lower())
        match = re.match(r"^(\d{1,2})\s+([a-z]+)\s+(\d{2,4})$", compact)
        if not match:
            return value

        day, month_text, year = match.groups()
        month = month_map.get(month_text)
        if not month:
            return value

        if len(year) == 2:
            year = f"20{year}"
        return f"{int(day):02d}-{month}-{year}"

    def _parse_currency(self, value: str) -> float:
        val_lower = value.lower()
        multiplier = 1
        if "miliar" in val_lower or "milyar" in val_lower:
            multiplier = 1_000_000_000
        elif "juta" in val_lower or "million" in val_lower:
            multiplier = 1_000_000
        elif "thousand" in val_lower:
            multiplier = 1_000

        cleaned = re.sub(r"[^\d\.\,]", "", value)
        # Handle Indonesian format: 3.200.000.000 vs 3,200,000,000
        if cleaned.count(".") > 1:
            cleaned = cleaned.replace(".", "")
        elif cleaned.count(",") > 1:
            cleaned = cleaned.replace(",", "")
        else:
            cleaned = cleaned.replace(",", ".")

        try:
            return float(cleaned) * multiplier
        except ValueError:
            digits = re.sub(r"[^\d]", "", value)
            return float(digits) if digits else 0

    def _normalize_metode(self, value: str) -> str:
        value_lower = value.lower().strip()
        for key, normalized in self.METODE_MAP.items():
            if key in value_lower:
                return normalized
        return value_lower.replace(" ", "_")

    def _calculate_duration(self, start: str, end: str) -> int:
        start = self._normalize_indonesian_date(start)
        end = self._normalize_indonesian_date(end)
        formats = ["%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", "%d-%m-%y", "%d/%m/%y"]
        for fmt in formats:
            try:
                d_start = datetime.strptime(start, fmt)
                d_end = datetime.strptime(end, fmt)
                return (d_end - d_start).days
            except ValueError:
                continue
        return 0

    def to_dict(self, data: ContractData) -> dict:
        return {
            "contract_id": data.contract_id,
            "vendor_name": data.vendor_name,
            "metode_pengadaan": data.metode_pengadaan,
            "nilai_kontrak": data.nilai_kontrak,
            "mata_uang": data.mata_uang,
            "durasi_hari": data.durasi_hari,
            "tanggal_mulai": data.tanggal_mulai,
            "tanggal_selesai": data.tanggal_selesai,
            "ruang_lingkup": data.ruang_lingkup,
            "lokasi_kerja": data.lokasi_kerja,
            "dokumen_tersedia": data.dokumen_tersedia,
            "klausul_ditemukan": data.klausul_ditemukan,
            "extraction_confidence": data.extraction_confidence,
            "extraction_warnings": data.extraction_warnings,
        }


if __name__ == "__main__":
    sample_text = """
    KONTRAK PENGADAAN BARANG DAN JASA HULU MIGAS
    Nomor Kontrak: CTR/2024/SKK/00142

    Pihak Kedua: PT Energi Nusantara Mandiri
    Metode Pengadaan: Pemilihan Langsung
    Nilai Kontrak: Rp 3.200.000.000
    Tanggal Mulai: 01-03-2024
    Tanggal Selesai: 28-08-2024
    Wilayah Kerja: Blok Cepu, Jawa Timur
    Ruang Lingkup: Pengadaan jasa well maintenance dan workover

    Dokumen Pendukung:
    - Kerangka Acuan Kerja (KAK)
    - Harga Perkiraan Sendiri (HPS)
    - Spesifikasi Teknis
    - Rencana Anggaran Biaya (RAB)
    - Sertifikat TKDN

    Pasal 15: Force Majeure
    Pasal 16: Penyelesaian Sengketa melalui BANI Arbitrase
    Pasal 17: Sanksi Keterlambatan sebesar 1/1000 per hari
    Pasal 18: Jaminan Pelaksanaan minimal 5% dari nilai kontrak
    Pasal 19: Keselamatan dan Kesehatan Kerja (K3)
    Pasal 20: Anti Korupsi dan Gratifikasi
    Pasal 21: Kerahasiaan
    Pasal 22: Hukum yang Berlaku - Hukum Indonesia
    """

    extractor = PDFExtractor()
    contract = extractor.extract_from_text(sample_text)
    print(json.dumps(extractor.to_dict(contract), indent=2, ensure_ascii=False))
