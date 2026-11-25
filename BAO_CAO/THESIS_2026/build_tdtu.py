"""Build the thesis on top of template/mau_tdtu.docx (TDTU report format).

The template's own paragraphs are cloned as prototypes, so fonts, spacing,
chapter numbering ("CHƯƠNG n."), captions, tables and sections match it.
TOC / list-of-figures fields are emptied here and filled by update_fields.ps1 (Word).
"""
import copy
import re
from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Emu
from docx.text.paragraph import Paragraph

BASE = Path(__file__).resolve().parent
MD = BASE / "markdown"
OUT = BASE / "output/docx/Bao_cao_Do_an_Tot_nghiep_Tri_Viet_2026_mau_TDTU.docx"
TITLE = "HỆ THỐNG HỎI ĐÁP TỰ ĐỘNG VỀ ĐỊA GIỚI HÀNH CHÍNH MỚI VÀ THÔNG TIN DU LỊCH VIỆT NAM"
SUPERVISOR = "TS. Trần Thanh Phước"
STUDENTS = ["Nguyễn Anh Kiệt - MSSV 52300123", "Trần Cao Phong - MSSV 52300144"]
DATE = "TP. Hồ Chí Minh, ngày 19 tháng 11 năm 2026"
ABBREVIATIONS = [
    ("API", "Application Programming Interface - giao diện lập trình ứng dụng"),
    ("BM25", "Best Matching 25 - phương pháp truy xuất từ vựng"),
    ("FAISS", "Thư viện tìm kiếm vector của Meta/Facebook AI Research"),
    ("KG", "Knowledge Graph - đồ thị tri thức"),
    ("LLM", "Large Language Model - mô hình ngôn ngữ lớn"),
    ("MRR", "Mean Reciprocal Rank - trung bình nghịch đảo thứ hạng"),
    ("nDCG", "normalized Discounted Cumulative Gain"),
    ("QA", "Question Answering - hỏi đáp"),
    ("RAG", "Retrieval-Augmented Generation - sinh có tăng cường truy xuất"),
    ("RDF", "Resource Description Framework"),
    ("RRF", "Reciprocal Rank Fusion - gộp nghịch đảo thứ hạng"),
    ("SPARQL", "Ngôn ngữ truy vấn RDF"),
    ("TF-IDF", "Term Frequency - Inverse Document Frequency"),
    ("TITC", "Trung tâm Thông tin du lịch"),
    ("UI", "User Interface - giao diện người dùng"),
]
SYMBOLS = [
    ("q", "Câu hỏi hoặc query"),
    ("d", "Tài liệu; t: từ trong công thức từ vựng, hoặc thời điểm tùy ngữ cảnh"),
    ("N", "Số tài liệu/chunk của corpus đang xét"),
    ("tf(t,d)", "Số lần từ t xuất hiện trong d"),
    ("df(t)", "Số tài liệu chứa t"),
    ("dl, avgdl", "Độ dài tài liệu và độ dài trung bình của corpus"),
    ("k1, b, k", "Tham số BM25; k = 60 là hằng số RRF trong thực nghiệm"),
    ("r_i(d)", "Thứ hạng của d trong danh sách thứ i"),
    ("D0, D1", "Corpus trước mở rộng và corpus nghiên cứu mở rộng"),
    ("TP, FP, FN", "Số binding dương đúng, dương sai và dương bị bỏ sót"),
    ("MRR@10", "Trung bình nghịch đảo thứ hạng của tài liệu dương đầu tiên trong top 10"),
    ("CI", "Khoảng tin cậy bootstrap trong phạm vi bộ câu hỏi được đo"),
]

doc = Document(BASE / "template/mau_tdtu.docx")
body = doc.element.body


def text_of(el):
    return "".join(el.xpath(".//w:t/text()"))


def paras(start):
    return [el for el in body if el.tag == qn("w:p") and text_of(el).strip().startswith(start)]


def find(start, nth=0):
    found = paras(start)
    assert len(found) > nth, f"template paragraph not found: {start!r}"
    return found[nth]


def set_text(p, text, bold=None):
    """Replace a paragraph's content with plain runs that keep its first run's format."""
    rpr = p.find(".//" + qn("w:r") + "/" + qn("w:rPr"))
    for child in list(p):
        if child.tag != qn("w:pPr"):
            p.remove(child)
    r = OxmlElement("w:r")
    if rpr is not None:
        rpr = copy.deepcopy(rpr)
        if bold is not None:
            for b in rpr.findall(qn("w:b")):
                rpr.remove(b)
            b = OxmlElement("w:b")
            b.set(qn("w:val"), "1" if bold else "0")
            rpr.insert(0, b)
        r.append(rpr)
    t = OxmlElement("w:t")
    t.set(qn("xml:space"), "preserve")
    t.text = text
    r.append(t)
    p.append(r)
    return p


def clone(proto, text=None):
    el = copy.deepcopy(proto)
    return set_text(el, text) if text is not None else el


def insert_after(anchor, *els):
    for el in els:
        anchor.addnext(el)
        anchor = el
    return anchor


def ppr_flag(p, name, on):
    ppr = p.get_or_add_pPr()
    for old in ppr.findall(qn("w:" + name)):
        ppr.remove(old)
    el = OxmlElement("w:" + name)
    el.set(qn("w:val"), "1" if on else "0")
    ppr.insert(1, el)


def section(md_text):
    """'# TITLE' blocks of MO_DAU.md -> {title: [paragraph, ...]}"""
    out = {}
    for block in re.split(r"(?m)^# ", md_text):
        if block.strip():
            title, _, rest = block.partition("\n")
            out[title.strip()] = [x.strip() for x in rest.split("\n\n") if x.strip()]
    return out


# ---------- prototypes (taken before the template body is removed) ----------
H1N = copy.deepcopy(find("MỞ ĐẦU VÀ TỔNG QUAN ĐỀ TÀI"))
H2N = copy.deepcopy(find("Lý do chọn đề tài"))
H3N = copy.deepcopy(find("Chủ đề và mô hình chủ đề"))
H1U = copy.deepcopy(find("TÀI LIỆU THAM KHẢO"))
BODY = copy.deepcopy(find("Chủ đề (topic) của"))
REF = copy.deepcopy(find("Blei, D. M."))
CODE = copy.deepcopy(find("def normalize_for_matching"))
TAB_CAP = copy.deepcopy(find("Bảng 3.1: Thống kê", 0))
FIG_CAP = copy.deepcopy(find("Hình 3.1: Quy trình", 0))
tables = [el for el in body if el.tag == qn("w:tbl")]
DATA_TBL = copy.deepcopy(next(t for t in tables if text_of(t).startswith("Chủ đềSố từ khóa")))
ABBR_TBL = next(t for t in tables if text_of(t).startswith("CSV"))
H2U = copy.deepcopy(H2N)
H2U.pPr.remove(H2U.pPr.find(qn("w:numPr")))
FIG_P = copy.deepcopy(FIG_CAP)
ppr_flag(FIG_P, "keepNext", True)

# ---------- cover pages ----------
for start in ("Nguyễn Anh Kiệt-MSSV", "Nguyễn Anh Kiệt, MSSV"):
    p = find(start)
    set_text(p, STUDENTS[0])
    insert_after(p, clone(p, STUDENTS[1]))
for p in paras("PHÂN LOẠI CHỦ ĐỀ LỜI BÀI HÁT"):
    set_text(p, TITLE)
for p in paras("BÁO CÁO DỰ ÁN"):
    set_text(p, "ĐỒ ÁN TỐT NGHIỆP")
set_text(find("ThS. Nguyễn Quốc Bình"), SUPERVISOR)

# ---------- acknowledgement, declaration ----------
front = section((MD / "MO_DAU.md").read_text(encoding="utf-8"))
thanks = find("Em xin cảm ơn")
set_text(thanks, front["LỜI CẢM ƠN"][0])
p = find("Em cũng xin cảm ơn")
set_text(p, front["LỜI CẢM ƠN"][1])
for p in paras("TP. Hồ Chí Minh, ngày"):
    set_text(p, DATE)
for p in paras("Tác giả"):
    set_text(p, "Nhóm tác giả")
for p in [el for el in body if el.tag == qn("w:p") and text_of(el).strip() == "Nguyễn Anh Kiệt"]:
    set_text(p, "Nguyễn Anh Kiệt          Trần Cao Phong")
set_text(find("Tôi xin cam đoan"),
         f"Chúng tôi xin cam đoan đây là công trình nghiên cứu của riêng nhóm chúng tôi và được sự hướng dẫn khoa học "
         f"của {SUPERVISOR}. Các nội dung nghiên cứu, kết quả trong đề tài này là trung thực và chưa công bố dưới bất kỳ "
         "hình thức nào trước đây. Những số liệu trong các bảng biểu phục vụ cho việc phân tích, nhận xét, đánh giá được "
         "chính nhóm tác giả thu thập từ các nguồn khác nhau có ghi rõ trong phần tài liệu tham khảo.")
p = find("Ngoài ra, trong Dự án")
set_text(p, "Ngoài ra, trong Đồ án còn sử dụng một số nhận xét, đánh giá cũng như số liệu của các tác giả khác, "
            "cơ quan tổ chức khác đều có trích dẫn và chú thích nguồn gốc.")
insert_after(p, clone(p, front["CAM ĐOAN VỀ NGUỒN VÀ KẾT QUẢ"][0]))
# The extra paragraph needs the room of the template's blank spacer lines, or the page overflows.
el = find("TẠI TRƯỜNG ĐẠI HỌC TÔN ĐỨC THẮNG", 0).getnext()
while el.find(".//" + qn("w:sectPr")) is None:
    nxt = el.getnext()
    if el.tag == qn("w:p") and not text_of(el).strip() and nxt.find(".//" + qn("w:sectPr")) is None:
        body.remove(el)
    el = nxt
set_text(find("Nếu phát hiện có bất kỳ"),
         "Nếu phát hiện có bất kỳ sự gian lận nào chúng tôi xin hoàn toàn chịu trách nhiệm về nội dung Đồ án của mình. "
         "Trường Đại học Tôn Đức Thắng không liên quan đến những vi phạm tác quyền, bản quyền do chúng tôi gây ra "
         "trong quá trình thực hiện (nếu có).")

# ---------- summary + abstract ----------
summary = [find("Báo cáo trình bày việc"), find("Phương pháp đề xuất kết hợp"), find("Kết quả cho thấy 61.124")]
proto = copy.deepcopy(summary[0])
for p in summary:
    body.remove(p)
anchor = find("TÓM TẮT")
anchor = insert_after(anchor, *[clone(proto, t) for t in front["TÓM TẮT"]])
abstract_title = clone(find("TÓM TẮT"), "ABSTRACT")
ppr_flag(abstract_title, "pageBreakBefore", True)
insert_after(anchor, abstract_title, *[clone(proto, t) for t in front["ABSTRACT"]])


# ---------- TOC and list-of-figures fields: keep the field, drop stale cached entries ----------
def reset_field(sdt, placeholder):
    content = sdt.find(qn("w:sdtContent"))
    first = content.find(qn("w:p"))
    instr = first.xpath(".//w:instrText/text()")[0]
    if instr.strip().startswith("TOC \\h"):
        # The template's \t "Heading 1,..." list finds nothing in a localized Word; outline levels work everywhere.
        instr = ' TOC \\o "1-3" \\h \\z \\u '
    p = OxmlElement("w:p")
    p.append(copy.deepcopy(first.pPr))
    for kind in ("begin", "instr", "separate", "text", "end"):
        r = OxmlElement("w:r")
        if kind == "instr":
            el = OxmlElement("w:instrText")
            el.set(qn("xml:space"), "preserve")
            el.text = instr
        elif kind == "text":
            el = OxmlElement("w:t")
            el.text = placeholder
        else:
            el = OxmlElement("w:fldChar")
            el.set(qn("w:fldCharType"), kind)
        r.append(el)
        p.append(r)
    for child in list(content):
        content.remove(child)
    content.append(p)


# Captions below use SEQ Hình / SEQ Bảng, matching the \c "Hình" / \c "Bảng" identifiers of these fields.
for sdt in list(body.iter(qn("w:sdt"))):
    reset_field(sdt, "Nhấn chuột phải, chọn Update Field để cập nhật.")


# ---------- abbreviation / symbol tables ----------
def fill_two_col(tbl, rows):
    proto_row = copy.deepcopy(tbl.find(qn("w:tr")))
    for tr in tbl.findall(qn("w:tr")):
        tbl.remove(tr)
    for a, b in rows:
        tr = copy.deepcopy(proto_row)
        for tc, value in zip(tr.findall(qn("w:tc")), (a, b)):
            set_text(tc.find(qn("w:p")), value)
        tbl.append(tr)


fill_two_col(ABBR_TBL, ABBREVIATIONS)
symbol_title = clone(find("DANH MỤC CÁC CHỮ VIẾT TẮT"), "DANH MỤC KÝ HIỆU")
symbol_tbl = copy.deepcopy(ABBR_TBL)
fill_two_col(symbol_tbl, SYMBOLS)
insert_after(ABBR_TBL, symbol_title, symbol_tbl)

# ---------- remove template body (between the front-matter section break and the final sectPr) ----------
front_end = symbol_tbl.getnext()
assert front_end.tag == qn("w:p") and front_end.find(".//" + qn("w:sectPr")) is not None
final_sect = body.find(qn("w:sectPr"))
el = front_end.getnext()
while el is not None and el is not final_sect:
    nxt = el.getnext()
    body.remove(el)
    el = nxt


def add(el):
    final_sect.addprevious(el)
    return el


def caption(proto, label, number, title):
    """'Bảng 3.' + SEQ Bảng field + ': title', as the template does."""
    p = clone(proto, f"{label} {number.rsplit('.', 1)[0]}.")
    rpr = p.find(".//" + qn("w:r") + "/" + qn("w:rPr"))
    seq = number.rsplit(".", 1)[1]
    for kind, value in (("begin", None), ("instr", f"SEQ {label} \\r {seq}"), ("separate", None), ("t", seq),
                        ("end", None), ("t", f": {title}")):
        r = OxmlElement("w:r")
        r.append(copy.deepcopy(rpr))
        if kind == "instr":
            el = OxmlElement("w:instrText")
            el.set(qn("xml:space"), "preserve")
            el.text = value
        elif kind == "t":
            el = OxmlElement("w:t")
            el.set(qn("xml:space"), "preserve")
            el.text = value
        else:
            el = OxmlElement("w:fldChar")
            el.set(qn("w:fldCharType"), kind)
        r.append(el)
        p.append(r)
    return add(p)


NUMERIC = re.compile(r"[\d.,;%\[\] ×/-]+")


def table(lines):
    rows = [[c.strip() for c in line.strip().strip("|").split("|")] for line in lines]
    rows = [rows[0]] + rows[2:]
    n = len(rows[0])
    total = 8750
    # Each column gets room for its longest word (no "MRR@1 / 0" breaks), the rest goes by average text length.
    floor = [min(max(len(w) for r in rows for w in r[j].split() or [""]) * 140 + 300, int(total / n * 1.3))
             for j in range(n)]
    spare = total - sum(floor)
    weights = [sum(len(r[j]) for r in rows) / len(rows) for j in range(n)]
    widths = [f + int(spare * w / sum(weights)) for f, w in zip(floor, weights)] if spare > 0 else \
        [int(total * f / sum(floor)) for f in floor]
    widths[-1] += total - sum(widths)
    tbl = copy.deepcopy(DATA_TBL)
    proto_head = copy.deepcopy(tbl.findall(qn("w:tr"))[0].find(qn("w:tc")))
    proto_cell = copy.deepcopy(tbl.findall(qn("w:tr"))[1].find(qn("w:tc")))
    head_tr = copy.deepcopy(tbl.findall(qn("w:tr"))[0])
    body_tr = copy.deepcopy(tbl.findall(qn("w:tr"))[1])
    for tr in tbl.findall(qn("w:tr")):
        tbl.remove(tr)
    grid = tbl.find(qn("w:tblGrid"))
    for child in list(grid):
        grid.remove(child)
    for w in widths:
        col = OxmlElement("w:gridCol")
        col.set(qn("w:w"), str(w))
        grid.append(col)
    for ri, row in enumerate(rows):
        tr = copy.deepcopy(head_tr if ri == 0 else body_tr)
        for tc in tr.findall(qn("w:tc")):
            tr.remove(tc)
        for j, value in enumerate(row):
            tc = copy.deepcopy(proto_head if ri == 0 else proto_cell)
            tcpr = tc.find(qn("w:tcPr"))
            for old in tcpr.findall(qn("w:tcW")):
                tcpr.remove(old)
            tcw = OxmlElement("w:tcW")
            tcw.set(qn("w:w"), str(widths[j]))
            tcw.set(qn("w:type"), "dxa")
            tcpr.insert(0, tcw)
            p = tc.find(qn("w:p"))
            set_text(p, value)
            if ri:
                ppr_flag(p, "keepNext", False)  # keep-with-next on every row would push long tables to a new page
                jc = p.pPr.find(qn("w:jc"))
                if jc is None:
                    jc = OxmlElement("w:jc")
                    p.pPr.append(jc)
                jc.set(qn("w:val"), "center" if NUMERIC.fullmatch(value) else "left")
            tr.append(tc)
        tbl.append(tr)
    add(tbl)


def image(path, title, number):
    p = add(clone(FIG_P))
    for child in list(p):
        if child.tag != qn("w:pPr"):
            p.remove(child)
    shape = Paragraph(p, doc._body).add_run().add_picture(str(path), width=Cm(14.5))
    if shape.height > Cm(17):
        shape.width = Emu(int(shape.width * Cm(17) / shape.height))
        shape.height = Cm(17)
    caption(FIG_CAP, "Hình", number, title)


# ---------- body ----------
files = sorted(MD.glob("CHUONG_*.md")) + [MD / "TAI_LIEU_THAM_KHAO.md", MD / "PHU_LUC.md"]
lines = "\n\n".join(f.read_text(encoding="utf-8") for f in files).splitlines()
in_refs = False
i = 0
while i < len(lines):
    line = lines[i].strip()
    i += 1
    if not line:
        continue
    if line.startswith("|"):
        group = [line]
        while i < len(lines) and lines[i].strip().startswith("|"):
            group.append(lines[i].strip())
            i += 1
        table(group)
        continue
    m = re.match(r"^(#{1,3})\s+(.+)", line)
    if m:
        level, title = len(m[1]), m[2].strip()
        if level == 1 and title.startswith("CHƯƠNG"):
            add(clone(H1N, re.sub(r"^CHƯƠNG\s+\d+\.?\s*", "", title)))
        elif level == 1:
            in_refs = title == "TÀI LIỆU THAM KHẢO"
            add(clone(H1U, re.sub(r"^(PHỤ LỤC [A-Z])\s+", r"\1. ", title)))
        elif re.match(r"\d+\.\d+", title):
            add(clone(H2N if level == 2 else H3N, re.sub(r"^[\d.]+\s+", "", title)))
        else:
            add(clone(H2U, title))
        continue
    m = re.match(r"!\[([^\]]+)\]\(([^)]+)\)", line)
    if m:
        cap = re.match(r"Hình (\S+)\s+(.+)", m[1])
        image((MD / m[2]).resolve(), cap[2], cap[1])
        continue
    m = re.match(r"Bảng ([A-Z\d]+\.\d+)\s+(.+)", line)
    if m:
        caption(TAB_CAP, "Bảng", m[1], m[2])
        continue
    if line.startswith("```"):
        while i < len(lines) and not lines[i].strip().startswith("```"):
            add(clone(CODE, lines[i].rstrip()))
            i += 1
        i += 1
        continue
    p = add(clone(REF if in_refs else BODY, line))
    if re.search(r"\b[0-9a-f]{40,}\b", line):  # a long hash cannot wrap; justified text would stretch the line
        p.pPr.find(qn("w:jc")).set(qn("w:val"), "left")

# Ask Word to refresh TOC/SEQ fields on open (update_fields.ps1 does it headlessly).
settings = doc.settings.element
if settings.find(qn("w:updateFields")) is None:
    uf = OxmlElement("w:updateFields")
    uf.set(qn("w:val"), "true")
    settings.append(uf)
doc.core_properties.title = TITLE.capitalize()
doc.core_properties.author = "Nguyễn Anh Kiệt; Trần Cao Phong"
OUT.parent.mkdir(parents=True, exist_ok=True)
doc.save(OUT)
print(OUT)
