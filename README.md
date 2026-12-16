# VieGo — Trợ lý hỏi đáp địa giới hành chính và du lịch Việt Nam

VieGo là chatbot tiếng Việt trả lời câu hỏi về **địa giới hành chính cũ–mới sau đợt sắp xếp năm 2025** và **địa điểm du lịch, di sản Việt Nam**. Mỗi câu trả lời đi kèm nguồn minh chứng. Câu nào dữ liệu không đủ để xác nhận thì hệ thống từ chối thay vì đoán.

Đây là đồ án tốt nghiệp, xây theo kiến trúc ba lớp: **đồ thị tri thức (KG) + tìm kiếm vector (FAISS RAG) + mô hình ngôn ngữ (Qwen3-0.6B)**.

## Hỏi được gì

| Loại câu hỏi | Ví dụ |
|---|---|
| Tra đơn vị, mã, tỉnh trực thuộc | `Phường Long Biên thuộc tỉnh nào?` · `Mã tỉnh của Đà Nẵng là bao nhiêu?` |
| Sáp nhập cũ → mới | `Tỉnh Hà Giang sáp nhập vào đâu?` · `Bình Dương giờ thuộc tỉnh nào?` |
| Đơn vị mới hình thành từ đâu | `TP.HCM được sáp nhập từ những tỉnh nào?` |
| Quận/huyện cũ nay thành gì | `Quận 1 bây giờ là phường nào?` |
| Đếm và xếp hạng | `Cả nước có bao nhiêu tỉnh?` · `Hà Nội có bao nhiêu phường?` · `Tỉnh nào có nhiều xã nhất?` |
| Danh sách | `Liệt kê 34 tỉnh thành hiện nay` · `Những tỉnh nào không bị sáp nhập?` |
| Du lịch theo tỉnh | `Đi Ninh Bình nên tham quan những đâu?` · `Du lịch Hà Giang có gì?` |
| Đặc khu, Hoàng Sa, Trường Sa | `Phú Quốc là đặc khu của tỉnh nào?` · `Việt Nam có bao nhiêu đặc khu?` |

Hệ thống hiểu được các kiểu gõ thường gặp:
- viết tắt: `TPHCM`, `HN`, `BR-VT`;
- tên cũ: `Sài Gòn`;
- câu không dấu: `ha noi co bao nhieu phuong`.

Tên tỉnh đã sáp nhập được tự chuyển sang tỉnh mới, kèm một dòng ghi chú.

Hệ thống **không** có dữ liệu về dân số, diện tích, giá vé, đặc sản, thời tiết hay trụ sở cơ quan. Với những câu này, VieGo nói rõ là thiếu thông tin.

## Cách hệ thống trả lời

```text
Câu hỏi
  → chuẩn hóa: viết tắt, thêm dấu, tên cũ
  → router TF-IDF + Logistic Regression: chọn miền (hành chính / du lịch) và cách truy xuất (KG / RAG / kết hợp)
  → truy vấn SPARQL trên KG (rdflib) và/hoặc tìm vector FAISS (E5)
  → chọn minh chứng: danh sách và phép đếm lấy thẳng từ KG; Qwen chỉ chọn mệnh đề khi cần
  → kiểm tra chéo (cross-check): mọi mệnh đề phải khớp đúng dữ liệu gốc
  → câu trả lời + nguồn minh chứng
```

Chi tiết từng lớp: [SOURCE/docs/ARCHITECTURE.md](SOURCE/docs/ARCHITECTURE.md) và [SOURCE/docs/GIAI_THICH_BACKEND_3_LOP.md](SOURCE/docs/GIAI_THICH_BACKEND_3_LOP.md).

## Thư mục

```text
Graduation_Project/
├── SOURCE/        Mã nguồn, truy vấn SPARQL, script, kiểm thử, tài liệu
│   ├── src/vn_assistant/   Backend FastAPI và giao diện web (static/)
│   ├── queries/            18 truy vấn SPARQL (.rq)
│   ├── scripts/            Thu thập dữ liệu, dựng chỉ mục, kiểm thử hệ thống
│   ├── tests/              Unit test (pytest)
│   └── docs/               Tài liệu kỹ thuật
├── data/          Dữ liệu hành chính, văn bản RAG, tập huấn luyện router
├── artifacts/     KG, chỉ mục FAISS, router đã huấn luyện, kết quả đánh giá
├── models/        Cấu hình Qwen3-0.6B (trọng số tải riêng)
└── BAO_CAO/       Báo cáo đồ án (Word/PDF)
```

## Cài đặt và chạy

Dùng Python 3.12 trở lên cho bộ kiểm thử dữ liệu đầy đủ. Ứng dụng cần Python 3.10 trở lên và khoảng 4 GB RAM trống. Chạy được trên CPU.

Git không chứa trọng số mô hình (`*.safetensors`) và file chỉ mục FAISS (`vn.index`). Lần đầu chạy cần tải mô hình và dựng lại chỉ mục.

**Windows (PowerShell)**, chạy từ thư mục gốc repo:

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -e "SOURCE[dev,data]"
Set-Location SOURCE
$env:PYTHONPATH = "src"; $env:PYTHONUTF8 = "1"
..\.venv\Scripts\python scripts\download_runtime_models.py --models all
..\.venv\Scripts\python scripts\rebuild_index_from_metadata.py --device cpu
..\.venv\Scripts\python -m vn_assistant.cli serve --port 8001
```

**macOS / Linux:**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e 'SOURCE[dev,data]'
cd SOURCE
../.venv/bin/python scripts/download_runtime_models.py --models all
../.venv/bin/python scripts/rebuild_index_from_metadata.py --device cpu   # Mac Apple Silicon: --device mps
bash scripts/run_assistant.sh
```

Sau khi chạy:
- Giao diện: <http://127.0.0.1:8001/>
- Tài liệu API: <http://127.0.0.1:8001/docs>
- Lượt hỏi đầu tiên chậm hơn các lượt sau vì phải nạp mô hình.

Đổi cấu hình bằng biến môi trường hoặc file `SOURCE/.env`, ví dụ:
- `LLM_MODEL`: đường dẫn mô hình;
- `EMBEDDING_DEVICE`: thiết bị chạy E5;
- `TOP_K`: số đoạn văn lấy về.

Danh sách đầy đủ nằm trong `SOURCE/src/vn_assistant/config.py`.

## API chính

| Endpoint | Chức năng |
|---|---|
| `GET /` | Giao diện chat |
| `GET /health` | Trạng thái dữ liệu và dịch vụ |
| `POST /v1/answer` | Hỏi một câu, nhận câu trả lời, nguồn và kết quả kiểm tra chéo |
| `POST /v1/chat` | Hỏi đáp có lịch sử hội thoại |
| `POST /v1/system/warmup` | Nạp trước KG, E5, FAISS và Qwen |

```bash
curl -X POST http://127.0.0.1:8001/v1/answer -H "Content-Type: application/json" -d "{\"question\": \"Hà Nội có bao nhiêu phường?\"}"
```

Mô tả đầy đủ: [SOURCE/docs/API.md](SOURCE/docs/API.md).

## Kiểm thử

Chạy trong `SOURCE` với `PYTHONPATH=src`:

```bash
python -m pytest -q tests                    # unit test
python -m vn_assistant.cli eval-kg           # 17 ca truy vấn SPARQL mẫu
python -m vn_assistant.cli eval-router       # độ chính xác router
python scripts/verify_system.py              # 65 ca HTTP trên server thật (cổng 8001)
python scripts/verify_ui.py                  # 28 kiểm tra giao diện (cần Playwright)
python scripts/probe_questions.py out.json   # 47 câu hỏi ngoài tập huấn luyện
```

### Kiểm tra cục bộ ngày 16/12/2026

Đã chạy 523/523 ca pytest, 17/17 ca KG, 25/26 ca router và 28/28 bước Chrome. Bộ chat qua TestClient đạt 56/65 khi không có trọng số Qwen, E5 và chỉ mục đầy đủ. Chi tiết và giới hạn ở [nhật ký sửa lỗi](SUA_LOI_1612.txt).

Khi chỉ cần tra hành chính, có thể chạy server sau khi cài thư viện, trước bước tải mô hình. Giao diện báo chế độ giới hạn khi thiếu Qwen. Tra cứu mã trên bản đồ, đếm và liệt kê theo KG vẫn hoạt động. Để kiểm tra đường RAG/LLM đầy đủ, tải cả hai mô hình và dựng chỉ mục như hướng dẫn ở trên. Nếu máy có Chrome, chạy `python scripts/verify_ui.py --channel chrome` từ SOURCE. Nếu dùng Chromium của Playwright, cài bằng `python -m playwright install chromium`.

### Kết quả lịch sử trước bản sửa tháng 12/2026

| Bộ kiểm thử | Kết quả |
|---|---|
| Unit test | 418 đạt trong môi trường cũ. 5 test cập nhật dữ liệu cần gói `vietnam-provinces` (Python ≥ 3.12, extra `data`) |
| Truy vấn KG mẫu | 17/17 |
| Router | 25/26 (0,96) |
| Ca HTTP hệ thống | 65/65 |
| Giao diện | 28/28 |
| 47 câu hỏi ngoài tập huấn luyện | 31 trả lời đủ, 6 một phần, 10 từ chối do thiếu dữ liệu hoặc ngoài phạm vi |

Báo cáo chi tiết nằm trong `artifacts/system_tests/`. Các tập đánh giá do nhóm tự xây, nên chưa đại diện cho toàn bộ người dùng thực tế.

## Dữ liệu

- **Hành chính:** gói [vietnam-provinces 2026.9.0](https://pypi.org/project/vietnam-provinces/2026.9.0/), đối chiếu với [danh mục Cục Thống kê](https://danhmuchanhchinh.nso.gov.vn/) (34 tỉnh/thành, 3.321 đơn vị cấp xã) và bảng chuyển đổi đơn vị hành chính năm 2025.
- **Du lịch:** 453 hồ sơ điểm đến, chủ yếu từ [Cơ sở dữ liệu ngành Du lịch](https://csdl.vietnamtourism.gov.vn/).
- **Tổng cộng:** 31.949 bản ghi.
- Nguồn, thời điểm thu thập và giới hạn: [SOURCE/docs/DATA_SOURCES.md](SOURCE/docs/DATA_SOURCES.md) và [SOURCE/docs/DATA_PIPELINE.md](SOURCE/docs/DATA_PIPELINE.md).

## Giới hạn đã biết

- Nguồn thiếu một số liên kết chuyển đổi, ví dụ Huyện Côn Đảo → Đặc khu Côn Đảo, nên những câu này bị từ chối.
- Dữ liệu du lịch không ghi loại địa điểm (bãi biển, chùa…), nên danh sách theo tỉnh không lọc được theo loại.
- Câu hỏi về năm công nhận di sản và về di sản phi vật thể nằm ngoài phạm vi.
- Thêm dấu tự động chỉ áp dụng khi cả câu không có dấu nào.

## Tài liệu khác

- [Hướng dẫn kỹ thuật chi tiết](SOURCE/README.md)
- [Đánh giá](SOURCE/docs/EVALUATION.md) · [Thiết kế RAG](SOURCE/docs/RAG_DESIGN.md) · [Dữ liệu hành chính](SOURCE/docs/ADMINISTRATIVE_DATA.md) · [Dữ liệu du lịch](SOURCE/docs/TOURISM_DATA.md) · [Triển khai](SOURCE/docs/DEPLOYMENT.md)
- [Báo cáo đồ án](BAO_CAO/THESIS_2026/README.md)
