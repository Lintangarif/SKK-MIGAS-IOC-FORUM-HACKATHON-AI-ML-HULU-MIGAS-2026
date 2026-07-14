# PTK 007 Neuro-Symbolic Compliance Audit System v2.0
![Sovereign Audit Copilot Poster](Sovereign_Audit_Copilot_Poster_Hackathon_AI_ML_Hulu_Migas_2026.png)
# Automated Contract Compliance for SKK Migas Upstream Oil & Gas

## Architecture: 5-Layer Neuro-Symbolic

```
PDF Input
   |
   v
[Layer 1] PyMuPDF4LLM + Regex -----> Structured JSON
   |
   v
[Layer 2] Rule Engine (if/else) --> Verdict (COMPLIANT / REVIEW / NON-COMPLIANT)
   |
   v
[Layer 3] FAISS Search -----------> Regulatory Evidence (PTK 007 kutipan)
   |
   v
[Layer 4] Gemma3:4B Narrator -----> Human-readable narrative (NO decision power)
   |
   v
[Layer 5] Streamlit Dashboard -----> Visual report + JSON download (direct local call)
```

**Key principle:** LLM hanya menulis narasi. Semua keputusan compliance dari Rule Engine deterministik.

---

## Quick Start

### 1. Install Ollama + Gemma3:4B
```bash
curl -fsSL https://ollama.com/install.sh | sh
ollama pull gemma3:4b
```

### 2. Install Python Dependencies
```bash
pip install -r requirements.txt
```

### 3. Start Dashboard
```bash
streamlit run streamlit_app.py
```
Dashboard at `http://localhost:8501`

---

## Opsional: CLI Lokal (tanpa HTTP)

```bash
python main.py health
python main.py audit-pdf ./contoh_kontrak.pdf
python main.py audit-text "Nomor Kontrak: CTR/2024/001..."
```

---

## Project Structure
```
ptk007-audit/
   main.py                 # CLI entrypoint (tanpa FastAPI)
   audit_service.py        # Local service orchestrator
  config.py               # Centralized configuration
  compliance_engine.py    # Rule engine + Gemma3 narrator
   pdf_extractor.py        # PyMuPDF4LLM extraction + regex parsing
  faiss_index.py          # FAISS vector store + PTK 007 chunks
  streamlit_app.py        # Dashboard UI (Layer 5)
  requirements.txt        # Python dependencies
  data/ptk007_index/      # FAISS index (auto-generated)
  uploads/                # Temp PDF uploads (auto-cleaned)
  reports/                # Audit reports JSON output
```

## Compliance Rules (6 Parameters, 100 Total Points)

| Rule | Parameter | Max Score | Severity |
|------|-----------|-----------|----------|
| R001 | Ambang Batas Nilai Kontrak | 20 | CRITICAL |
| R002 | Kelengkapan Dokumen Wajib | 20 | CRITICAL |
| R003 | Jangka Waktu Kontrak | 15 | MAJOR |
| R004 | Klausul Mandatori Kontrak | 20 | CRITICAL |
| R005 | Klausul Tata Kelola | 15 | MAJOR |
| R006 | Kelengkapan Data Kontrak | 10 | MINOR |

## Scoring
| Score | Status |
|-------|--------|
| >= 85% | COMPLIANT |
| 50-84% | REVIEW NEEDED |
| < 50% | NON-COMPLIANT |

## Anti-Hallucination Design
1. LLM receives pre-decided verdict as input (cannot override)
2. Prompt explicitly forbids inventing pasal numbers
3. Post-generation sanitizer detects verdict contradictions
4. Status badge in UI always from Rule Engine, never from LLM
5. Graceful degradation: system works without LLM
