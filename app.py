import re
import io
import os
import tempfile
from pathlib import Path

import streamlit as st
import pdfplumber
from pypdf import PdfReader, PdfWriter
from reportlab.pdfgen import canvas


PATTERN_BEHAVIOR = re.compile(r"\d{1,2}\.\s*행동특성\s*및\s*종합의견")
PATTERN_STOP = re.compile(r"학교생활세부사항기록부")


def find_phrase_top(words):
    for w in words:
        if re.match(r"\d{1,2}\.", w["text"].strip()):
            same_line = [ww["text"] for ww in words if abs(ww["top"] - w["top"]) < 5]
            if PATTERN_BEHAVIOR.search(" ".join(same_line)):
                return w["top"]
    return None


def analyze_pages(pdf_path):
    pages_info = []

    with pdfplumber.open(pdf_path) as pdf:
        for page_num, page in enumerate(pdf.pages):
            text = page.extract_text() or ""
            pages_info.append({
                "page_idx": page_num,
                "text": text,
                "words": page.extract_words(),
                "height": float(page.height),
                "width": float(page.width),
            })

    results = []
    in_behavior_section = False

    for i, info in enumerate(pages_info):
        text = info["text"]

        if in_behavior_section:
            if PATTERN_STOP.search(text):
                in_behavior_section = False
                results.append({"page_idx": i, "action": "keep"})
            else:
                results.append({
                    "page_idx": i,
                    "action": "white_full",
                    "page_width": info["width"],
                    "page_height": info["height"],
                })
            continue

        match = PATTERN_BEHAVIOR.search(text)
        if match:
            phrase_top = find_phrase_top(info["words"])
            lines_before = text[:match.start()].strip()

            if lines_before and phrase_top is not None:
                pdf_y_cut = info["height"] - phrase_top + 5
                results.append({
                    "page_idx": i,
                    "action": "redact",
                    "pdf_y_cut": pdf_y_cut,
                    "page_width": info["width"],
                    "page_height": info["height"],
                })
            else:
                results.append({
                    "page_idx": i,
                    "action": "white_full",
                    "page_width": info["width"],
                    "page_height": info["height"],
                })

            in_behavior_section = True
            continue

        results.append({"page_idx": i, "action": "keep"})

    return results


def make_white_overlay(page_width, page_height, pdf_y_cut=None):
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(page_width, page_height))
    c.setFillColorRGB(1, 1, 1)
    c.setStrokeColorRGB(1, 1, 1)

    h = pdf_y_cut if pdf_y_cut is not None else page_height
    c.rect(0, 0, page_width, h, fill=1, stroke=0)
    c.save()

    buf.seek(0)
    return buf.read()


def apply_overlay(page, overlay_bytes):
    overlay_page = PdfReader(io.BytesIO(overlay_bytes)).pages[0]
    page.merge_page(overlay_page)
    return page


def process_pdf_to_bytes(pdf_path):
    results = analyze_pages(pdf_path)

    to_redact = [r for r in results if r["action"] == "redact"]
    to_white = [r for r in results if r["action"] == "white_full"]

    if not to_redact and not to_white:
        return None, results

    reader = PdfReader(pdf_path)
    writer = PdfWriter()

    for info in results:
        idx = info["page_idx"]
        action = info["action"]
        page = reader.pages[idx]

        if action == "keep":
            writer.add_page(page)

        elif action == "redact":
            overlay = make_white_overlay(
                info["page_width"],
                info["page_height"],
                info["pdf_y_cut"]
            )
            writer.add_page(apply_overlay(page, overlay))

        elif action == "white_full":
            overlay = make_white_overlay(
                info["page_width"],
                info["page_height"]
            )
            writer.add_page(apply_overlay(page, overlay))

    output_buffer = io.BytesIO()
    output_buffer.seek(0)

    return output_buffer.getvalue(), results


st.set_page_config(
    page_title="행동특성 제거 PDF 처리기",
    page_icon="📄",
    layout="wide",
    initial_sidebar_state="auto"
)

# 반응형 디자인을 위한 CSS 추가
st.markdown("""
<style>
    /* 전체 레이아웃 반응형 설정 */
    .stApp {
        max-width: 100% !important;
        padding: 1rem !important;
    }
    
    /* 모바일 대응 */
    @media (max-width: 768px) {
        .stApp {
            padding: 0.5rem !important;
        }
        
        .stTitle {
            font-size: 1.8rem !important;
            text-align: center !important;
        }
        
        .stMarkdown h3 {
            font-size: 1.2rem !important;
        }
        
        .stButton button {
            width: 100% !important;
            margin: 0.5rem 0 !important;
        }
        
        .stDownloadButton button {
            width: 100% !important;
        }
        
        .stFileUploader {
            width: 100% !important;
        }
        
        .stInfo, .stSuccess, .stWarning {
            margin: 0.5rem 0 !important;
        }
    }
    
    /* 태블릿 대응 */
    @media (min-width: 769px) and (max-width: 1024px) {
        .stApp {
            padding: 1rem !important;
        }
        
        .stTitle {
            font-size: 2.2rem !important;
        }
    }
    
    /* 데스크톱 대응 */
    @media (min-width: 1025px) {
        .stApp {
            padding: 2rem !important;
        }
        
        .stTitle {
            font-size: 2.5rem !important;
        }
    }
    
    /* 컨테이너 반응형 */
    .main .block-container {
        max-width: 1200px !important;
        padding-top: 2rem !important;
        padding-bottom: 2rem !important;
    }
    
    /* 버튼 반응형 */
    .stButton > button {
        transition: all 0.3s ease !important;
        font-weight: 600 !important;
    }
    
    .stButton > button:hover {
        transform: translateY(-2px) !important;
        box-shadow: 0 4px 12px rgba(0,0,0,0.15) !important;
    }
    
    /* 파일 업로더 반응형 */
    .stFileUploader {
        border: 2px dashed #ccc !important;
        border-radius: 8px !important;
        padding: 1rem !important;
        transition: all 0.3s ease !important;
    }
    
    .stFileUploader:hover {
        border-color: #1f77b4 !important;
        background-color: #f8f9fa !important;
    }
    
    /* 정보 박스 반응형 */
    .stAlert {
        border-radius: 8px !important;
        margin: 1rem 0 !important;
    }
    
    /* 스피너 반응형 */
    .stSpinner {
        text-align: center !important;
        margin: 2rem 0 !important;
    }
    
    /* 결과 표시 반응형 */
    .stMarkdown {
        word-wrap: break-word !important;
    }
    
    /* 다운로드 버튼 반응형 */
    .stDownloadButton > button {
        background: linear-gradient(45deg, #28a745, #20c997) !important;
        border: none !important;
        font-weight: 600 !important;
        transition: all 0.3s ease !important;
    }
    
    .stDownloadButton > button:hover {
        transform: translateY(-2px) !important;
        box-shadow: 0 4px 12px rgba(40, 167, 69, 0.3) !important;
    }
</style>
""", unsafe_allow_html=True)

st.title("📄 행동특성 및 종합의견 제거")

st.markdown("""
### 📌 사용 방법

**1️⃣ 학교생활기록부 출력**
- [학교생활기록부] → [학생부조회 및 출력] → [학생부Ⅱ]
- → **양면출력 체크** → 전체출력 → PDF 인쇄

**2️⃣ PDF 업로드**
- 아래에서 PDF 파일 선택

**3️⃣ 처리 버튼 클릭**
- 자동으로 행동특성 및 종합의견 구간 삭제

**4️⃣ 결과 다운로드**
- 수정된 PDF 다운로드
""")

st.markdown("---")

st.success("💡 학교생활기록부 PDF를 업로드하면 행동특성 및 종합의견을 자동으로 흰색 처리합니다.")

uploaded_file = st.file_uploader("PDF 파일 업로드", type=["pdf"])

if uploaded_file is not None:
    st.info(f"업로드 파일: {uploaded_file.name}")

    if st.button("처리 시작", use_container_width=True):
        with st.spinner("PDF를 분석하고 처리하는 중입니다..."):
            with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
                tmp.write(uploaded_file.read())
                temp_input_path = tmp.name

            try:
                output_bytes, results = process_pdf_to_bytes(temp_input_path)

                to_keep = [r for r in results if r["action"] == "keep"]
                to_redact = [r for r in results if r["action"] == "redact"]
                to_white = [r for r in results if r["action"] == "white_full"]

                st.write("### 처리 결과")
                st.write(f"- 유지 페이지: {len(to_keep)}페이지")
                st.write(f"- 부분 흰색 처리: {len(to_redact)}페이지")
                st.write(f"- 전체 흰색 처리: {len(to_white)}페이지")

                if output_bytes is None:
                    st.warning(
                        "'행동특성 및 종합의견' 문구를 찾지 못했습니다. "
                        "스캔본(이미지 PDF)이거나 문구 형식이 다를 수 있습니다."
                    )
                else:
                    output_name = f"{Path(uploaded_file.name).stem}_행동특성제거.pdf"

                    st.success("처리가 완료되었습니다.")
                    st.download_button(
                        label="수정된 PDF 다운로드",
                        data=output_bytes,
                        file_name=output_name,
                        mime="application/pdf",
                        use_container_width=True
                    )

            finally:
                if os.path.exists(temp_input_path):
                    os.remove(temp_input_path)