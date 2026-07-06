"""
Layer 5: Streamlit Dashboard - PTK 007 Compliance Audit
Visual interface for contract audit system.
Run: streamlit run streamlit_app.py
"""

import streamlit as st
import json
import time
import base64
import io
import textwrap
import csv
from pathlib import Path
from datetime import datetime
import streamlit.components.v1 as components
from audit_service import audit_pdf_file, audit_text, health_status, search_regulation


KPI_HISTORY_FILE = Path(__file__).resolve().parent / "reports" / "kpi_test_history.json"


def build_summary_pdf_bytes(result: dict) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    page_width, page_height = A4
    margin_x = 40
    y = page_height - 50
    line_height = 14

    def write_wrapped(text: str, font_name: str = "Helvetica", font_size: int = 10):
        nonlocal y
        pdf.setFont(font_name, font_size)
        max_chars = 110
        lines = textwrap.wrap(text, width=max_chars) if text else [""]
        for line in lines:
            if y <= 45:
                pdf.showPage()
                y = page_height - 50
                pdf.setFont(font_name, font_size)
            pdf.drawString(margin_x, y, line)
            y -= line_height

    pdf.setTitle("Ringkasan Audit PTK 007")
    write_wrapped("Ringkasan Hasil Audit PTK 007", "Helvetica-Bold", 14)
    write_wrapped(f"Waktu Generate: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    write_wrapped("")

    contract_id = result.get("contract_id", "unknown")
    status = result.get("status", "UNKNOWN")
    compliance_score = result.get("compliance_score", 0)
    max_score = result.get("max_score", 0)
    score_percentage = result.get("score_percentage", 0)
    summary = result.get("summary", {})

    write_wrapped("Kesimpulan Utama", "Helvetica-Bold", 12)
    write_wrapped(f"- Contract ID: {contract_id}")
    write_wrapped(f"- Status Compliance: {status}")
    write_wrapped(f"- Skor: {compliance_score}/{max_score} ({score_percentage}%)")
    write_wrapped(f"- Rules Checked: {summary.get('total_rules_checked', 0)}")
    write_wrapped(f"- Rules Passed: {summary.get('rules_passed', 0)} | Rules Failed: {summary.get('rules_failed', 0)}")
    write_wrapped(f"- Critical Flags: {summary.get('critical_flags', 0)}")
    write_wrapped("")

    write_wrapped("Skor Per Parameter", "Helvetica-Bold", 12)
    for detail in result.get("details", []):
        status_text = "PASS" if detail.get("passed", False) else "FAIL"
        write_wrapped(
            f"- {status_text} | {detail.get('rule_id', '-')} - {detail.get('parameter', '-')} "
            f"({detail.get('score', 0)}/{detail.get('max_score', 0)})"
        )
    write_wrapped("")

    flags = result.get("flags", [])
    write_wrapped("Temuan Utama", "Helvetica-Bold", 12)
    if flags:
        for flag in flags[:15]:
            write_wrapped(
                f"- [{flag.get('severity', 'MINOR')}] {flag.get('rule_id', '-')}: {flag.get('message', '-')}",
            )
            write_wrapped(
                f"  Kriteria: {flag.get('expected', '-')} | Aktual: {flag.get('actual', '-')}",
            )
    else:
        write_wrapped("- Tidak ada temuan ketidaksesuaian.")
    write_wrapped("")

    write_wrapped("Rujukan Regulasi (FAISS)", "Helvetica-Bold", 12)
    evidence = result.get("regulatory_evidence", [])
    if evidence:
        for ev in evidence[:5]:
            write_wrapped(
                f"- {ev.get('section', 'Unknown Section')} ({ev.get('chunk_id', '-')}) | "
                f"Relevansi: {ev.get('relevance', 0)}"
            )
            write_wrapped(ev.get("text", ""))
    else:
        write_wrapped("- Tidak ada evidence regulasi pada hasil ini.")
    write_wrapped("")

    narrative = result.get("llm_narrative", "")
    if narrative:
        narrative_plain = narrative.replace("**", "").replace("#", "")
        write_wrapped("Narasi Kesimpulan (LLM)", "Helvetica-Bold", 12)
        write_wrapped(narrative_plain[:1800])

    pdf.save()
    buffer.seek(0)
    return buffer.getvalue()


def load_kpi_history() -> list:
    if not KPI_HISTORY_FILE.exists():
        return []
    try:
        with open(KPI_HISTORY_FILE, "r", encoding="utf-8") as history_file:
            data = json.load(history_file)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def save_kpi_history(history: list) -> None:
    KPI_HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(KPI_HISTORY_FILE, "w", encoding="utf-8") as history_file:
        json.dump(history, history_file, indent=2, ensure_ascii=False)


def build_kpi_reason(result: dict) -> str:
    flags = result.get("flags", [])
    if not flags:
        return "Tidak ada temuan ketidaksesuaian yang terdeteksi oleh Rule Engine."
    messages = [flag.get("message", "-") for flag in flags[:2]]
    if len(flags) > 2:
        messages.append(f"... dan {len(flags) - 2} temuan lainnya")
    return " | ".join(messages)


def get_critical_field_fill_rate(result: dict) -> float:
    extracted = result.get("extracted_data", {})
    critical_fields = [
        "contract_id",
        "vendor_name",
        "nilai_kontrak",
        "metode_pengadaan",
        "tanggal_mulai",
        "tanggal_selesai",
    ]
    if not critical_fields:
        return 0.0

    filled = 0
    for field in critical_fields:
        value = extracted.get(field)
        if value not in (None, "", 0):
            filled += 1
    return round((filled / len(critical_fields)) * 100, 2)


def record_audit_kpi(elapsed_seconds: float, source: str, document_name: str, result: dict) -> None:
    history = st.session_state.setdefault("audit_kpi_history", load_kpi_history())
    summary = result.get("summary", {})
    critical_flags = int(summary.get("critical_flags", 0))
    history.append(
        {
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "source": source,
            "document_name": document_name,
            "status": result.get("status", "UNKNOWN"),
            "reason": build_kpi_reason(result),
            "processing_time_seconds": round(float(elapsed_seconds), 4),
            "critical_flags_count": critical_flags,
            "prioritized_critical_count": critical_flags,
            "critical_field_fill_rate": get_critical_field_fill_rate(result),
        }
    )
    save_kpi_history(history)

# ============================================================
# PAGE CONFIG
# ============================================================

st.set_page_config(
    page_title="PTK 007 Compliance Audit",
    page_icon="",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ============================================================
# CUSTOM CSS
# ============================================================

st.markdown("""
<style>
    .status-compliant {
        background-color: #27AE60; color: white; padding: 12px 24px;
        border-radius: 8px; font-size: 20px; font-weight: bold; text-align: center;
    }
    .status-review {
        background-color: #F39C12; color: white; padding: 12px 24px;
        border-radius: 8px; font-size: 20px; font-weight: bold; text-align: center;
    }
    .status-noncompliant {
        background-color: #E74C3C; color: white; padding: 12px 24px;
        border-radius: 8px; font-size: 20px; font-weight: bold; text-align: center;
    }
    .metric-card {
        background: #1E1E1E; border-radius: 10px; padding: 16px;
        border-left: 4px solid #3498DB; margin-bottom: 8px;
    }
    .flag-critical { border-left: 4px solid #E74C3C; padding: 10px; margin: 6px 0; background: #2C1010; border-radius: 4px; }
    .flag-major { border-left: 4px solid #F39C12; padding: 10px; margin: 6px 0; background: #2C2410; border-radius: 4px; }
    .flag-minor { border-left: 4px solid #3498DB; padding: 10px; margin: 6px 0; background: #10202C; border-radius: 4px; }
    .expander-label-pass {
        background-color: #d4edda;
        border: 1px solid #66bb6a;
        color: #1b5e20;
        border-radius: 8px;
        padding: 8px 12px;
        margin: 10px 0 4px 0;
        font-weight: 600;
    }
    .expander-label-fail {
        background-color: #f8d7da;
        border: 1px solid #e57373;
        color: #7f1d1d;
        border-radius: 8px;
        padding: 8px 12px;
        margin: 10px 0 4px 0;
        font-weight: 600;
    }
</style>
""", unsafe_allow_html=True)

# ============================================================
# SIDEBAR
# ============================================================

with st.sidebar:
    st.title("PTK 007 Audit System")
    st.caption("Neuro-Symbolic Compliance Engine v2.0")
    st.markdown("---")
    st.subheader("Arsitektur 5-Layer")
    st.markdown("""
    **L1** Extraction (PyMuPDF4LLM)
    **L2** Rule Engine (deterministik)
    **L3** Evidence Retrieval (FAISS)
    **L4** Narrator (Gemma3:4B)
    **L5** Dashboard (Streamlit)
    """)
    st.markdown("---")
    st.subheader("Status Sistem")

    # Health check
    try:
        health = health_status()
        st.success("Engine: Online")
        st.text(f"Model: {health.get('model', 'N/A')}")
    except Exception:
        st.error("Engine: Offline")
        st.caption("Periksa dependensi lokal dan Ollama")

    include_narrative = st.checkbox("Sertakan Narasi LLM", value=True)

    st.markdown("---")
    with st.expander("Baca Pedoman PTK-007", expanded=False):
        st.caption("Gunakan dokumen PDF PTK 007 untuk audit manual.")

        base_dir = Path(__file__).resolve().parent
        pedoman_files = sorted(base_dir.glob("*PTK*.pdf"))
        if not pedoman_files:
            pedoman_files = sorted(base_dir.glob("*.pdf"))

        if not pedoman_files:
            st.warning("File PDF pedoman tidak ditemukan di folder proyek.")
        else:
            labels = [pdf_file.name for pdf_file in pedoman_files]
            selected_name = st.selectbox("Pilih Dokumen Pedoman", labels, key="pedoman_pdf_select")
            selected_path = next((p for p in pedoman_files if p.name == selected_name), pedoman_files[0])

            with open(selected_path, "rb") as pdf_file:
                pdf_bytes = pdf_file.read()

            st.download_button(
                "Unduh Dokumen Asli",
                data=pdf_bytes,
                file_name=selected_path.name,
                mime="application/pdf",
                key="download_pedoman_pdf",
            )

            if st.button("Tampilkan Dokumen Asli", key="show_pedoman_pdf"):
                st.session_state["selected_pedoman_pdf_name"] = selected_path.name
                st.session_state["selected_pedoman_pdf_bytes"] = pdf_bytes

    st.markdown("---")
    st.caption("SKK Migas Hackathon 2026")


# ============================================================
# MAIN CONTENT
# ============================================================

st.title("Audit Compliance Kontrak Pengadaan")
st.caption("Upload dokumen kontrak PDF untuk validasi otomatis terhadap PTK 007 SKK Migas")

if "selected_pedoman_pdf_bytes" in st.session_state:
    selected_name = st.session_state.get("selected_pedoman_pdf_name", "pedoman_ptk007.pdf")
    st.subheader(f"Pedoman PTK 007 - Dokumen Asli ({selected_name})")
    pdf_base64 = base64.b64encode(st.session_state["selected_pedoman_pdf_bytes"]).decode("utf-8")
    components.html(
        f'<iframe src="data:application/pdf;base64,{pdf_base64}" width="100%" height="700" type="application/pdf"></iframe>',
        height=720,
        scrolling=True,
    )

# ============================================================
# TABS
# ============================================================

tab_upload, tab_text, tab_search, tab_history = st.tabs(["Upload PDF", "Input Teks", "Cari Regulasi", "History KPI"])

# --- TAB 1: PDF Upload ---
with tab_upload:
    uploaded_files = st.file_uploader(
        "Upload kontrak pengadaan (PDF)",
        type=["pdf"],
        accept_multiple_files=True,
        key="batch_pdf_uploader",
    )

    if uploaded_files:
        st.caption(f"{len(uploaded_files)} dokumen siap diaudit. Proses tetap dieksekusi satu per satu.")

        if st.button("Jalankan Audit (Batch)", key="btn_pdf_batch", type="primary"):
            batch_results = []
            batch_errors = []
            total_docs = len(uploaded_files)
            progress_bar = st.progress(0.0, text=f"Memulai audit batch 0/{total_docs}...")

            for idx, uploaded_file in enumerate(uploaded_files, start=1):
                doc_start = time.time()
                try:
                    result = audit_pdf_file(
                        filename=uploaded_file.name,
                        file_bytes=uploaded_file.getvalue(),
                        narrative=include_narrative,
                    )
                    elapsed = time.time() - doc_start
                    record_audit_kpi(elapsed, "pdf", uploaded_file.name, result)

                    batch_results.append(
                        {
                            "document_name": uploaded_file.name,
                            "status": result.get("status", "UNKNOWN"),
                            "elapsed_seconds": round(elapsed, 4),
                            "result": result,
                        }
                    )

                    # Tetap tampilkan hasil terbaru agar alur UI existing tetap berjalan.
                    st.session_state["audit_result"] = result
                    st.session_state["audit_time"] = elapsed
                except Exception as e:
                    batch_errors.append(
                        {
                            "document_name": uploaded_file.name,
                            "error": str(e),
                        }
                    )

                progress_bar.progress(
                    idx / total_docs,
                    text=f"Memproses audit batch {idx}/{total_docs}: {uploaded_file.name}",
                )

            st.session_state["batch_audit_results"] = batch_results

            if batch_results:
                st.success(f"Batch audit selesai: {len(batch_results)} dokumen berhasil diproses.")
            if batch_errors:
                st.warning(f"{len(batch_errors)} dokumen gagal diproses.")
                with st.expander("Lihat daftar error batch"):
                    for err in batch_errors:
                        st.write(f"- {err['document_name']}: {err['error']}")

    batch_audit_results = st.session_state.get("batch_audit_results", [])
    if batch_audit_results:
        st.markdown("#### Hasil Audit Batch")
        batch_rows = [
            {
                "Dokumen": item.get("document_name", "-"),
                "Status": item.get("status", "UNKNOWN"),
                "Waktu (detik)": item.get("elapsed_seconds", 0),
            }
            for item in batch_audit_results
        ]
        st.dataframe(batch_rows, use_container_width=True, hide_index=True)

        selected_doc = st.selectbox(
            "Pilih dokumen untuk ditampilkan detail auditnya",
            [item.get("document_name", "-") for item in batch_audit_results],
            key="batch_result_selector",
        )
        if st.button("Tampilkan Hasil Dokumen Terpilih", key="btn_show_selected_batch"):
            selected_item = next(
                (item for item in batch_audit_results if item.get("document_name") == selected_doc),
                None,
            )
            if selected_item:
                st.session_state["audit_result"] = selected_item.get("result", {})
                st.session_state["audit_time"] = selected_item.get("elapsed_seconds", 0)
                st.success(f"Menampilkan hasil audit untuk: {selected_doc}")

# --- TAB 2: Text Input ---
with tab_text:
    sample = """Nomor Kontrak: CTR/2024/SKK/00142
Penyedia: PT Energi Nusantara Mandiri
Metode Pengadaan: Pemilihan Langsung
Nilai Kontrak: Rp 3.200.000.000
Tanggal Mulai: 01-03-2024
Tanggal Selesai: 28-08-2024
Wilayah Kerja: Blok Cepu, Jawa Timur

Dokumen: KAK, HPS, Spesifikasi Teknis, RAB

Pasal 15: Force Majeure
Pasal 16: Penyelesaian Sengketa
Pasal 17: Sanksi Keterlambatan 1/1000 per hari
Pasal 18: Jaminan Pelaksanaan 5%
Pasal 19: Keselamatan Kerja K3
Pasal 20: Anti Korupsi"""

    text_input = st.text_area("Teks kontrak", value=sample, height=250)
    if st.button("Jalankan Audit", key="btn_text", type="primary"):
        with st.spinner("Memproses audit..."):
            start = time.time()
            try:
                result = audit_text(text_input, narrative=include_narrative)
                elapsed = time.time() - start
                st.session_state["audit_result"] = result
                st.session_state["audit_time"] = elapsed
                text_doc_name = f"text_input_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
                record_audit_kpi(elapsed, "text", text_doc_name, result)
            except Exception as e:
                st.error(f"Error: {str(e)}")

# --- TAB 3: Regulation Search ---
with tab_search:
    query = st.text_input("Cari regulasi PTK 007", placeholder="contoh: ambang batas nilai kontrak")
    if query:
        try:
            results = search_regulation(query, top_k=5).get("results", [])
            for r in results:
                with st.expander(f"{r['section']} (skor: {r['score']:.4f})"):
                    st.write(r["text"])
        except Exception as e:
            st.error(f"Search error: {str(e)}")


# --- TAB 4: KPI History ---
with tab_history:
    st.subheader("History KPI Pengujian POC")
    history = st.session_state.setdefault("audit_kpi_history", load_kpi_history())

    if not history:
        st.info("Belum ada history pengujian. Jalankan audit dokumen untuk mulai merekam KPI.")
    else:
        latest_first = list(reversed(history))
        processing_times = [item.get("processing_time_seconds", 0) for item in latest_first if item.get("processing_time_seconds", 0) > 0]
        avg_time = (sum(processing_times) / len(processing_times)) if processing_times else 0
        latest_doc_time = latest_first[0].get("processing_time_seconds", 0) if latest_first else 0
        sorted_times = sorted(processing_times)
        median_time = sorted_times[len(sorted_times) // 2] if sorted_times else 0
        p95_time = sorted_times[max(int(len(sorted_times) * 0.95) - 1, 0)] if sorted_times else 0
        critical_field_rates = [item.get("critical_field_fill_rate", 0) for item in latest_first if item.get("critical_field_fill_rate", 0) > 0]
        avg_critical_field_rate = (sum(critical_field_rates) / len(critical_field_rates)) if critical_field_rates else 0
        total_critical_flags = sum(int(item.get("critical_flags_count", 0) or 0) for item in latest_first)
        total_prioritized_critical = sum(int(item.get("prioritized_critical_count", 0) or 0) for item in latest_first)
        prioritization_rate = (total_prioritized_critical / total_critical_flags * 100) if total_critical_flags > 0 else 100.0

        col_h1, col_h2, col_h3 = st.columns(3)
        col_h1.metric("Total Dokumen Tercatat", len(latest_first))
        col_h2.metric("Rata-rata Waktu", f"{avg_time:.2f} dtk")
        col_h3.metric("Terakhir Diuji", latest_first[0].get("timestamp", "-"))

        st.markdown("### KPI")

        kpi_a1, kpi_a2, kpi_a3 = st.columns(3)
        kpi_a1.metric("Akurasi Ekstraksi Field Kritikal (Proxy)", f"{avg_critical_field_rate:.2f}%")
        kpi_a2.metric("Waktu Proses Dokumen Terakhir", f"{latest_doc_time:.2f} dtk")
        kpi_a3.metric("Temuan Kritikal Diprioritaskan", f"{total_prioritized_critical}/{total_critical_flags}")
        st.caption(
            f"Prioritization Rate: {prioritization_rate:.2f}% | "
            f"Median Waktu: {median_time:.2f} dtk | P95 Waktu: {p95_time:.2f} dtk"
        )

        st.markdown("#### KPI Validasi Ground Truth (Manual Label)")
        gt_col1, gt_col2 = st.columns(2)
        with gt_col1:
            gt_correct_fields = st.number_input("Field kritikal benar (GT)", min_value=0, value=0, step=1)
            gt_total_fields = st.number_input("Total field kritikal diperiksa (GT)", min_value=1, value=1, step=1)
        with gt_col2:
            tp = st.number_input("TP non-compliance", min_value=0, value=0, step=1)
            fp = st.number_input("FP non-compliance", min_value=0, value=0, step=1)
            fn = st.number_input("FN non-compliance", min_value=0, value=0, step=1)

        extraction_accuracy_gt = (gt_correct_fields / gt_total_fields * 100) if gt_total_fields > 0 else 0
        precision = (tp / (tp + fp)) if (tp + fp) > 0 else 0
        recall = (tp / (tp + fn)) if (tp + fn) > 0 else 0
        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0

        gt_metric_1, gt_metric_2, gt_metric_3, gt_metric_4 = st.columns(4)
        gt_metric_1.metric("Akurasi Ekstraksi (GT)", f"{extraction_accuracy_gt:.2f}%")
        gt_metric_2.metric("Precision Non-Compliance", f"{precision * 100:.2f}%")
        gt_metric_3.metric("Recall Non-Compliance", f"{recall * 100:.2f}%")
        gt_metric_4.metric("F1-Score Non-Compliance", f"{f1 * 100:.2f}%")

        st.markdown("#### KPI Efisiensi Review")
        rv_col1, rv_col2 = st.columns(2)
        with rv_col1:
            baseline_review_minutes = st.number_input("Baseline review awal manual (menit/dokumen)", min_value=1.0, value=60.0, step=1.0)
        with rv_col2:
            poc_review_minutes = st.number_input("Review awal dengan POC (menit/dokumen)", min_value=0.1, value=max(avg_time / 60.0, 0.1), step=0.1)

        review_reduction_pct = ((baseline_review_minutes - poc_review_minutes) / baseline_review_minutes * 100) if baseline_review_minutes > 0 else 0
        st.metric("Persentase Pengurangan Waktu Review Awal", f"{review_reduction_pct:.2f}%")

        st.markdown("#### Target Pilot 30-90 Hari")
        target_day = st.select_slider("Horizon Pilot", options=[30, 60, 90], value=60)

        target_rules = {
            "Akurasi Ekstraksi (GT)": 90.0,
            "Precision Non-Compliance": 85.0,
            "Recall Non-Compliance": 85.0,
            "Waktu Proses per Dokumen (detik)": 120.0,
            "Pengurangan Waktu Review Awal": 50.0,
            "Prioritization Rate Temuan Kritikal": 95.0,
        }

        current_values = {
            "Akurasi Ekstraksi (GT)": extraction_accuracy_gt,
            "Precision Non-Compliance": precision * 100,
            "Recall Non-Compliance": recall * 100,
            "Waktu Proses per Dokumen (detik)": avg_time,
            "Pengurangan Waktu Review Awal": review_reduction_pct,
            "Prioritization Rate Temuan Kritikal": prioritization_rate,
        }

        pilot_rows = []
        for metric_name, target_value in target_rules.items():
            current_value = current_values.get(metric_name, 0)
            if "Waktu Proses" in metric_name:
                achieved = current_value <= target_value
                display_target = f"<= {target_value:.2f}"
            else:
                achieved = current_value >= target_value
                display_target = f">= {target_value:.2f}%"

            pilot_rows.append(
                {
                    "Horizon Pilot (hari)": target_day,
                    "Metrik": metric_name,
                    "Target": display_target,
                    "Aktual": f"{current_value:.2f}" + ("" if "Waktu Proses" in metric_name else "%"),
                    "Status": "ON TRACK" if achieved else "NEED IMPROVEMENT",
                }
            )

        st.dataframe(pilot_rows, use_container_width=True, hide_index=True)

        display_rows = []
        for idx, item in enumerate(latest_first, start=1):
            display_rows.append(
                {
                    "No": idx,
                    "Timestamp": item.get("timestamp", "-"),
                    "Dokumen": item.get("document_name", "-"),
                    "Sumber": item.get("source", "-"),
                    "Status": item.get("status", "UNKNOWN"),
                    "Alasan": item.get("reason", "-"),
                    "Critical Flags": item.get("critical_flags_count", 0),
                    "Prioritized Critical": item.get("prioritized_critical_count", 0),
                    "Critical Field Fill Rate (%)": item.get("critical_field_fill_rate", 0),
                    "Lama Proses (detik)": item.get("processing_time_seconds", 0),
                }
            )

        st.dataframe(display_rows, use_container_width=True, hide_index=True)

        csv_buffer = io.StringIO()
        writer = csv.DictWriter(csv_buffer, fieldnames=[
            "timestamp", "document_name", "source", "status", "reason", "critical_flags_count",
            "prioritized_critical_count", "critical_field_fill_rate", "processing_time_seconds"
        ])
        writer.writeheader()
        for row in history:
            writer.writerow(row)

        col_export_json, col_export_csv, col_clear = st.columns(3)
        with col_export_json:
            st.download_button(
                "Download History JSON",
                data=json.dumps(history, indent=2, ensure_ascii=False),
                file_name=f"kpi_history_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json",
                mime="application/json",
            )
        with col_export_csv:
            st.download_button(
                "Download History CSV",
                data=csv_buffer.getvalue(),
                file_name=f"kpi_history_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
                mime="text/csv",
            )
        with col_clear:
            if st.button("Reset History KPI", type="secondary"):
                st.session_state["audit_kpi_history"] = []
                save_kpi_history([])
                st.success("History KPI berhasil direset.")


# ============================================================
# AUDIT RESULTS DISPLAY
# ============================================================

if "audit_result" in st.session_state:
    result = st.session_state["audit_result"]
    elapsed = st.session_state.get("audit_time", 0)

    st.markdown("---")
    st.header("Hasil Audit")

    # --- Status Badge ---
    status = result.get("status", "UNKNOWN")
    score_pct = result.get("score_percentage", 0)

    if status == "COMPLIANT":
        st.markdown(f'<div class="status-compliant">COMPLIANT - Skor: {score_pct}%</div>', unsafe_allow_html=True)
    elif status == "REVIEW_NEEDED":
        st.markdown(f'<div class="status-review">REVIEW NEEDED - Skor: {score_pct}%</div>', unsafe_allow_html=True)
    else:
        st.markdown(f'<div class="status-noncompliant">NON-COMPLIANT - Skor: {score_pct}%</div>', unsafe_allow_html=True)

    st.caption(f"Waktu proses: {elapsed:.2f} detik")

    # --- KPI POC: End-to-end audit timing ---
    kpi_history = st.session_state.get("audit_kpi_history", [])
    history_times = [item.get("processing_time_seconds", 0.0) for item in kpi_history if item.get("processing_time_seconds", 0) > 0]
    avg_time = (sum(history_times) / len(history_times)) if history_times else elapsed
    min_time = min(history_times) if history_times else elapsed
    max_time = max(history_times) if history_times else elapsed

    st.subheader("KPI Pengujian POC")
    kpi_col1, kpi_col2, kpi_col3, kpi_col4 = st.columns(4)
    kpi_col1.metric("Total Waktu Audit Dokumen", f"{elapsed:.2f} dtk")
    kpi_col2.metric("Rata-rata Sesi", f"{avg_time:.2f} dtk")
    kpi_col3.metric("Tercepat", f"{min_time:.2f} dtk")
    kpi_col4.metric("Terlama", f"{max_time:.2f} dtk")
    st.caption(f"Jumlah sampel pengujian sesi ini: {len(history_times)} dokumen")

    # --- Metrics Row ---
    summary = result.get("summary", {})
    col1, col2, col3, col4, col5 = st.columns(5)
    col1.metric("Rules Checked", summary.get("total_rules_checked", 0))
    col2.metric("Passed", summary.get("rules_passed", 0))
    col3.metric("Failed", summary.get("rules_failed", 0))
    col4.metric("Critical Flags", summary.get("critical_flags", 0))
    col5.metric("Skor", f"{result.get('compliance_score', 0)}/{result.get('max_score', 0)}")

    # --- Detail per Rule + Flag Messages + Relevant Evidence ---
    st.subheader("Detail Validasi per Parameter")
    details = result.get("details", [])
    flags = result.get("flags", [])
    evidence = result.get("regulatory_evidence", [])

    flags_by_rule = {}
    for flag in flags:
        rule_id = flag.get("rule_id", "")
        if not rule_id:
            continue
        flags_by_rule.setdefault(rule_id, []).append(flag)

    def _find_relevant_evidence(parameter: str, fail_messages: list, evidence_items: list, top_k: int = 2) -> list:
        if not evidence_items:
            return []

        keywords = set()
        for token in parameter.lower().split():
            if len(token) >= 4:
                keywords.add(token)

        for msg in fail_messages:
            for token in msg.lower().split():
                if len(token) >= 4:
                    keywords.add(token)

        scored = []
        for ev in evidence_items:
            haystack = f"{ev.get('section', '')} {ev.get('text', '')}".lower()
            overlap = sum(1 for key in keywords if key in haystack)
            base_score = float(ev.get("relevance", 0.0))
            combined_score = base_score + (0.05 * overlap)
            scored.append((combined_score, overlap, ev))

        scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
        filtered = [item[2] for item in scored if item[1] > 0]
        if filtered:
            return filtered[:top_k]
        return [item[2] for item in scored[:top_k]]

    def _build_score_reason(rule_id: str, is_pass: bool, score: float, max_score: float, fail_flags: list) -> str:
        proportional_rules = {"R002": 5, "R004": 5, "R005": 3, "R006": 6}

        if rule_id in proportional_rules:
            total_items = proportional_rules[rule_id]
            per_item = (max_score / total_items) if total_items else 0
            missing = len(fail_flags)
            found = max(total_items - missing, 0)
            return (
                f"Skor dihitung proporsional oleh Rule Engine: {max_score:.2f}/{total_items} = {per_item:.2f} poin per item. "
                f"Item terpenuhi: {found}, item tidak terpenuhi: {missing}. "
                f"Skor akhir: {score:.2f}/{max_score:.2f}."
            )

        if is_pass:
            return (
                f"Skor full {score:.2f}/{max_score:.2f} karena parameter memenuhi ambang Rule Engine "
                "(model all-or-nothing untuk rule ini)."
            )

        return (
            f"Skor {score:.2f}/{max_score:.2f} karena parameter tidak lolos ambang Rule Engine "
            "(model all-or-nothing untuk rule ini)."
        )

    for detail in details:
        is_pass = detail.get("passed", False)
        rule_id = detail.get("rule_id", "-")
        parameter = detail.get("parameter", "-")
        score = detail.get("score", 0)
        max_score = detail.get("max_score", 0)
        status_text = "PASS" if is_pass else "FAIL"

        fail_flags = flags_by_rule.get(rule_id, [])
        summary_label = f"{status_text} | {rule_id} - {parameter} ({score}/{max_score})"

        label_css = "expander-label-pass" if is_pass else "expander-label-fail"
        st.markdown(f'<div class="{label_css}">{summary_label}</div>', unsafe_allow_html=True)

        with st.expander(f"Lihat Detail {rule_id}", expanded=False):
            if is_pass:
                st.markdown("**Status Evaluasi:** Memenuhi ketentuan Rule Engine.")
                st.caption("Ringkasan: Tidak ditemukan indikator ketidaksesuaian pada parameter ini.")
            else:
                st.markdown("**Status Evaluasi:** Belum memenuhi ketentuan Rule Engine.")
                st.caption("Ringkasan: Terdapat indikator ketidaksesuaian yang memerlukan tindak lanjut.")

            st.markdown("**Dasar Perhitungan Skor:**")
            st.caption(_build_score_reason(rule_id, is_pass, float(score), float(max_score), fail_flags))

            if fail_flags:
                st.markdown("**Temuan Ketidaksesuaian:**")
                for flag in fail_flags:
                    severity = flag.get("severity", "MINOR")
                    message = flag.get("message", "-")
                    expected = flag.get("expected", "-")
                    actual = flag.get("actual", "-")
                    st.markdown(f"- [{severity}] {message}")
                    st.caption(f"Kriteria: {expected} | Kondisi Aktual: {actual}")

            fail_messages = [flag.get("message", "") for flag in fail_flags]
            evidence_top_k = 2 if not is_pass else 1
            related_evidence = _find_relevant_evidence(parameter, fail_messages, evidence, top_k=evidence_top_k)
            if related_evidence:
                ev = related_evidence[0]
                section = ev.get("section", "Unknown Section")
                chunk_id = ev.get("chunk_id", "-")
                relevance = float(ev.get("relevance", 0.0))
                st.markdown("**Rujukan Regulasi Pendukung:**")
                st.caption(f"Sumber: {section} ({chunk_id}) | Relevansi: {relevance:.4f}")
                st.write(ev.get("text", ""))

    # --- Extracted Data ---
    extracted = result.get("extracted_data", {})
    if extracted:
        st.subheader("Data Terekstraksi (Layer 1)")
        col_a, col_b = st.columns(2)
        with col_a:
            st.text(f"Contract ID  : {extracted.get('contract_id', '-')}")
            st.text(f"Vendor       : {extracted.get('vendor_name', '-')}")
            st.text(f"Metode       : {extracted.get('metode_pengadaan', '-')}")
            st.text(f"Nilai        : Rp {extracted.get('nilai_kontrak', 0):,.0f}")
        with col_b:
            st.text(f"Durasi       : {extracted.get('durasi_hari', 0)} hari")
            st.text(f"Mulai        : {extracted.get('tanggal_mulai', '-')}")
            st.text(f"Selesai      : {extracted.get('tanggal_selesai', '-')}")
            st.text(f"Lokasi       : {extracted.get('lokasi_kerja', '-')}")

        conf = extracted.get("extraction_confidence", 0)
        st.progress(conf / 100, text=f"Extraction Confidence: {conf}%")

        warnings = extracted.get("extraction_warnings", [])
        if warnings:
            for w in warnings:
                st.warning(w)

    # --- Regulatory Evidence (FAISS) ---
    if evidence:
        st.subheader("Kutipan Regulasi PTK 007 (Layer 3)")
        for ev in evidence:
            with st.expander(f"{ev['section']} ({ev['chunk_id']}) - Relevansi: {ev['relevance']:.4f}"):
                st.write(ev["text"])

    # --- LLM Narrative ---
    narrative = result.get("llm_narrative")
    if narrative:
        st.subheader("Narasi Audit (Layer 4 - Gemma3:4B)")
        st.info("Status di atas (badge) berasal dari Rule Engine (Layer 2) dan bersifat final. Narasi di bawah adalah penjelasan tambahan dari LLM.")
        st.markdown(narrative)
        tokens = result.get("llm_tokens_used", 0)
        if tokens:
            st.caption(f"Tokens used: {tokens}")

    # --- Raw JSON ---
    with st.expander("Raw JSON Response"):
        st.json(result)

    # --- Download ---
    col_download_json, col_download_pdf = st.columns(2)
    with col_download_json:
        st.download_button(
            "Download Laporan JSON",
            data=json.dumps(result, indent=2, ensure_ascii=False),
            file_name=f"audit_report_{result.get('contract_id', 'unknown')}_{datetime.now().strftime('%Y%m%d')}.json",
            mime="application/json",
        )

    with col_download_pdf:
        try:
            pdf_bytes = build_summary_pdf_bytes(result)
            st.download_button(
                "Download Laporan PDF",
                data=pdf_bytes,
                file_name=f"audit_report_{result.get('contract_id', 'unknown')}_{datetime.now().strftime('%Y%m%d')}.pdf",
                mime="application/pdf",
            )
        except Exception as e:
            st.warning(f"PDF belum dapat digenerate: {str(e)}")
