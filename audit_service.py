"""
Core audit service for local (non-HTTP) execution.
Used directly by Streamlit and optional CLI wrappers.
"""

import json
import os
from datetime import datetime

from compliance_engine import GemmaNarrator, ReportGenerator, RuleEngine
from config import config
from faiss_index import PTK007KnowledgeBase, PTK007_CHUNKS
from pdf_extractor import PDFExtractor


extractor = PDFExtractor()
rule_engine = RuleEngine()
narrator = GemmaNarrator(base_url=config.OLLAMA_BASE_URL, model=config.LLM_MODEL)
knowledge_base = PTK007KnowledgeBase(
    model_name=config.EMBEDDING_MODEL,
    index_path=config.FAISS_INDEX_PATH,
)

_initialized = False


def initialize_system() -> None:
    global _initialized
    if _initialized:
        return

    os.makedirs(config.UPLOAD_DIR, exist_ok=True)
    os.makedirs(config.REPORT_OUTPUT_DIR, exist_ok=True)

    index_file = os.path.join(config.FAISS_INDEX_PATH, "index.faiss")
    if not os.path.exists(index_file):
        print("[STARTUP] Building FAISS index...")
        knowledge_base.build_index(PTK007_CHUNKS)
        print(f"[STARTUP] Indexed {len(PTK007_CHUNKS)} PTK 007 chunks")
    else:
        print("[STARTUP] FAISS index loaded from disk")

    print("[STARTUP] Warming up embedding model...")
    knowledge_base.search("test warm up query", top_k=1)
    print("[STARTUP] Embedding model ready")

    print("[STARTUP] Warming up Gemma3:4B...")
    narrator.generate_narrative(
        {
            "contract_id": "WARMUP",
            "status": "TEST",
            "compliance_score": 0,
            "max_score": 0,
            "flags": [],
        },
        ["test"],
    )
    print("[STARTUP] Gemma3:4B ready")

    _initialized = True


def run_audit_pipeline(contract_dict: dict, include_narrative: bool = True) -> dict:
    report = rule_engine.validate(contract_dict)
    report_dict = ReportGenerator.to_dict(report)

    evidence_texts = []
    faiss_context = []
    if report.flags:
        queries = list(set(f.message for f in report.flags[:5]))
        for query in queries:
            results = knowledge_base.search(query, top_k=2)
            for result in results:
                if result.text not in evidence_texts:
                    evidence_texts.append(result.text)
                    faiss_context.append(
                        {
                            "chunk_id": result.chunk_id,
                            "section": result.section,
                            "text": result.text,
                            "relevance": round(result.score, 4),
                        }
                    )

    report_dict["regulatory_evidence"] = faiss_context

    if include_narrative:
        llm_result = narrator.generate_narrative(report_dict, evidence_texts)
        if llm_result["status"] == "success":
            report_dict["llm_narrative"] = llm_result["narrative"]
            report_dict["llm_tokens_used"] = llm_result.get("tokens_used", 0)
        else:
            report_dict["llm_narrative"] = (
                f"Narasi otomatis tidak tersedia ({llm_result.get('message', 'unknown')}). "
                "Gunakan data flags dan evidence di atas sebagai acuan."
            )
            report_dict["llm_error"] = llm_result.get("message", "")

    report_dict["pipeline_metadata"] = {
        "layer_1": "PyMuPDF4LLM + regex",
        "layer_2": "deterministic rule engine",
        "layer_3": "FAISS semantic search",
        "layer_4": config.LLM_MODEL,
        "layer_5": "structured JSON + Streamlit",
        "timestamp": datetime.now().isoformat(),
    }
    return report_dict


def health_status() -> dict:
    initialize_system()
    return {
        "status": "healthy",
        "service": "PTK 007 Neuro-Symbolic Compliance Audit",
        "version": "2.0.0",
        "model": config.LLM_MODEL,
        "timestamp": datetime.now().isoformat(),
    }


def audit_pdf_file(filename: str, file_bytes: bytes, narrative: bool = True) -> dict:
    initialize_system()

    if not filename.lower().endswith(config.ALLOWED_EXTENSIONS):
        raise ValueError("Only PDF files accepted")

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    file_path = os.path.join(config.UPLOAD_DIR, f"{ts}_{filename}")

    with open(file_path, "wb") as output_file:
        output_file.write(file_bytes)

    try:
        contract_data = extractor.extract_from_pdf(file_path)
        contract_dict = extractor.to_dict(contract_data)

        result = run_audit_pipeline(contract_dict, include_narrative=narrative)
        result["extracted_data"] = contract_dict

        contract_id = str(contract_dict.get("contract_id", "unknown"))
        contract_id = contract_id.replace("/", "_").replace("\\", "_")
        report_path = os.path.join(config.REPORT_OUTPUT_DIR, f"report_{contract_id}_{ts}.json")
        with open(report_path, "w") as report_file:
            json.dump(result, report_file, indent=2, ensure_ascii=False)

        return result
    finally:
        if os.path.exists(file_path):
            os.remove(file_path)


def audit_text(text: str, narrative: bool = True) -> dict:
    initialize_system()
    if not text:
        raise ValueError("Field 'text' required")

    contract_data = extractor.extract_from_text(text)
    contract_dict = extractor.to_dict(contract_data)
    result = run_audit_pipeline(contract_dict, include_narrative=narrative)
    result["extracted_data"] = contract_dict
    return result


def search_regulation(query: str, top_k: int = 3) -> dict:
    initialize_system()
    if not query:
        raise ValueError("Query required")

    results = knowledge_base.search(query, top_k=top_k)
    return {
        "query": query,
        "results": [
            {
                "chunk_id": r.chunk_id,
                "section": r.section,
                "text": r.text,
                "score": round(r.score, 4),
            }
            for r in results
        ],
    }
