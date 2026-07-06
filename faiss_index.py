"""
FAISS Knowledge Base - PTK 007 SKK Migas (v2)
Stores regulation chunks, retrieves evidence for Layer 4 narrator.
"""

import json
import os
import numpy as np
from dataclasses import dataclass


@dataclass
class SearchResult:
    chunk_id: str
    text: str
    section: str
    score: float


class PTK007KnowledgeBase:

    def __init__(
        self,
        model_name: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        index_path: str = "data/ptk007_index",
    ):
        self.model_name = model_name
        self.index_path = index_path
        self.chunks = []
        self.metadata = []
        self.index = None
        self.embedder = None

    def _load_embedder(self):
        if self.embedder is None:
            import torch
            from sentence_transformers import SentenceTransformer
            # Force CPU if GPU unavailable or error
            device = "cpu"
            if torch.cuda.is_available():
                try:
                    torch.cuda.init()
                    device = "cuda"
                except Exception:
                    print("[WARN] GPU init failed, falling back to CPU for embeddings")
            self.embedder = SentenceTransformer(self.model_name, device=device)
            self._device = device
            print(f"[INFO] Embedding model loaded on: {device}")

    def _load_faiss(self):
        import faiss
        return faiss

    def build_index(self, documents: list[dict]) -> int:
        self._load_embedder()
        faiss = self._load_faiss()

        self.chunks = [doc["text"] for doc in documents]
        self.metadata = [{"chunk_id": doc["chunk_id"], "section": doc["section"]} for doc in documents]

        embeddings = self.embedder.encode(self.chunks, show_progress_bar=False)
        embeddings = np.array(embeddings, dtype="float32")

        dimension = embeddings.shape[1]
        self.index = faiss.IndexFlatIP(dimension)
        faiss.normalize_L2(embeddings)
        self.index.add(embeddings)

        self._save_index()
        return len(self.chunks)

    def search(self, query: str, top_k: int = 3) -> list[SearchResult]:
        self._load_embedder()
        faiss = self._load_faiss()

        if self.index is None:
            self._load_index(faiss)

        q = self.embedder.encode([query])
        q = np.array(q, dtype="float32")
        faiss.normalize_L2(q)

        scores, indices = self.index.search(q, top_k)
        results = []
        for i, idx in enumerate(indices[0]):
            if idx == -1:
                continue
            results.append(SearchResult(
                chunk_id=self.metadata[idx]["chunk_id"],
                text=self.chunks[idx],
                section=self.metadata[idx]["section"],
                score=float(scores[0][i]),
            ))
        return results

    def _save_index(self):
        faiss = self._load_faiss()
        os.makedirs(self.index_path, exist_ok=True)
        faiss.write_index(self.index, os.path.join(self.index_path, "index.faiss"))
        with open(os.path.join(self.index_path, "chunks.json"), "w") as f:
            json.dump({"chunks": self.chunks, "metadata": self.metadata}, f, ensure_ascii=False)

    def _load_index(self, faiss):
        idx_file = os.path.join(self.index_path, "index.faiss")
        ch_file = os.path.join(self.index_path, "chunks.json")
        if not os.path.exists(idx_file):
            raise FileNotFoundError(f"Index not found at {idx_file}. Run build_index first.")
        self.index = faiss.read_index(idx_file)
        with open(ch_file, "r") as f:
            data = json.load(f)
            self.chunks = data["chunks"]
            self.metadata = data["metadata"]


# ============================================================
# PTK 007 REGULATION CHUNKS - UPSTREAM OIL & GAS
# ============================================================

PTK007_CHUNKS = [
    {
        "chunk_id": "PTK007-BAB3-001",
        "section": "Bab III - Perencanaan Pengadaan",
        "text": "Perencanaan pengadaan barang dan jasa harus disusun berdasarkan Rencana Kerja dan Anggaran (RKA) yang telah disetujui SKK Migas. Setiap pengadaan wajib memiliki Kerangka Acuan Kerja (KAK) dan Harga Perkiraan Sendiri (HPS) yang disusun secara profesional dan dapat dipertanggungjawabkan.",
    },
    {
        "chunk_id": "PTK007-BAB4-001",
        "section": "Bab IV - Metode Pengadaan",
        "text": "Pengadaan Langsung dilakukan untuk nilai kontrak sampai dengan Rp 500.000.000. Pemilihan Langsung untuk nilai di atas Rp 500.000.000 sampai dengan Rp 5.000.000.000. Pelelangan Umum wajib dilakukan untuk pengadaan dengan nilai di atas Rp 5.000.000.000.",
    },
    {
        "chunk_id": "PTK007-BAB4-002",
        "section": "Bab IV - Penunjukan Langsung",
        "text": "Penunjukan Langsung dapat dilakukan dalam keadaan darurat operasi hulu migas, pekerjaan bersifat rahasia, atau penyedia tunggal. Wajib disertai justifikasi tertulis yang disetujui pejabat berwenang SKK Migas.",
    },
    {
        "chunk_id": "PTK007-BAB6-001",
        "section": "Bab VI - Dokumen Pengadaan",
        "text": "Dokumen pengadaan wajib mencakup: Kerangka Acuan Kerja (KAK), Harga Perkiraan Sendiri (HPS), Spesifikasi Teknis, Rencana Anggaran Biaya (RAB), dan Surat Pernyataan Minat. Ketidaklengkapan dokumen dapat mengakibatkan pembatalan proses pengadaan.",
    },
    {
        "chunk_id": "PTK007-BAB8-001",
        "section": "Bab VIII - Klausul Kontrak",
        "text": "Setiap kontrak pengadaan hulu migas wajib memuat klausul Force Majeure, Penyelesaian Sengketa, Sanksi Keterlambatan minimal 1/1000 per hari dari nilai kontrak, dan Jaminan Pelaksanaan minimal 5% dari nilai kontrak untuk pekerjaan di atas Rp 500.000.000.",
    },
    {
        "chunk_id": "PTK007-BAB9-001",
        "section": "Bab IX - HSE",
        "text": "Kontraktor wajib menerapkan standar Keselamatan dan Kesehatan Kerja (K3) serta perlindungan lingkungan sesuai peraturan perundang-undangan. Klausul HSE wajib dicantumkan dalam setiap kontrak yang melibatkan pekerjaan lapangan di wilayah kerja hulu migas.",
    },
    {
        "chunk_id": "PTK007-BAB10-001",
        "section": "Bab X - Jangka Waktu",
        "text": "Durasi kontrak ditentukan berdasarkan kompleksitas pekerjaan. Kontrak standar tidak melebihi 365 hari kalender. Kontrak multi-tahun memerlukan persetujuan khusus SKK Migas. Perpanjangan diajukan minimal 30 hari sebelum berakhir.",
    },
    {
        "chunk_id": "PTK007-BAB11-001",
        "section": "Bab XI - TKDN",
        "text": "Kontraktor wajib memenuhi ketentuan Tingkat Komponen Dalam Negeri (TKDN) sesuai peraturan yang berlaku. Sertifikat TKDN dari lembaga verifikasi independen wajib dilampirkan dalam dokumen penawaran untuk pengadaan barang.",
    },
    {
        "chunk_id": "PTK007-BAB12-001",
        "section": "Bab XII - Anti Korupsi",
        "text": "Seluruh pihak dalam proses pengadaan wajib menandatangani pakta integritas dan klausul anti korupsi. Pelanggaran terhadap ketentuan anti korupsi dapat mengakibatkan pemutusan kontrak dan blacklist dari seluruh kegiatan pengadaan hulu migas.",
    },
    {
        "chunk_id": "PTK007-BAB13-001",
        "section": "Bab XIII - Pengawasan dan Audit",
        "text": "SKK Migas berhak melakukan audit terhadap seluruh proses pengadaan dan pelaksanaan kontrak. KKKS wajib menyimpan seluruh dokumen pengadaan selama minimal 10 tahun untuk keperluan audit dan pemeriksaan.",
    },
]


if __name__ == "__main__":
    kb = PTK007KnowledgeBase()
    num = kb.build_index(PTK007_CHUNKS)
    print(f"Indexed {num} chunks")

    results = kb.search("ambang batas nilai kontrak pengadaan langsung", top_k=3)
    for r in results:
        print(f"\n[{r.chunk_id}] Score: {r.score:.4f}")
        print(f"Section: {r.section}")
        print(f"Text: {r.text[:100]}...")
