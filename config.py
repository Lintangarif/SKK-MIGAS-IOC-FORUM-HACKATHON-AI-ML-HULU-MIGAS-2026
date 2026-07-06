"""
Configuration - PTK 007 Compliance Audit System (v2)
"""

import os
from dataclasses import dataclass


@dataclass
class Config:
    # Ollama / Gemma3
    OLLAMA_BASE_URL: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    LLM_MODEL: str = os.getenv("LLM_MODEL", "gemma3:4b")
    LLM_TEMPERATURE: float = 0.05
    LLM_TOP_P: float = 0.85
    LLM_MAX_TOKENS: int = 1024
    LLM_TIMEOUT: int = 90

    # Embedding / FAISS
    EMBEDDING_MODEL: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    FAISS_INDEX_PATH: str = "data/ptk007_index"
    FAISS_TOP_K: int = 3

    # Upload
    UPLOAD_DIR: str = "uploads"
    MAX_FILE_SIZE_MB: int = 50
    ALLOWED_EXTENSIONS: tuple = (".pdf",)

    # Scoring thresholds
    SCORE_COMPLIANT: int = 85
    SCORE_REVIEW: int = 50

    # Server
    HOST: str = os.getenv("HOST", "0.0.0.0")
    PORT: int = int(os.getenv("PORT", "8000"))
    DEBUG: bool = os.getenv("DEBUG", "false").lower() == "true"

    # Output
    REPORT_OUTPUT_DIR: str = "reports"

config = Config()
