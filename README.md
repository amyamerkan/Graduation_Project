# VieGo — Trợ lý hỏi đáp địa giới hành chính và du lịch Việt Nam

VieGo hỗ trợ tra cứu địa giới hành chính Việt Nam trước và sau đợt sắp xếp năm 2025, cùng thông tin về điểm đến du lịch. Người dùng có thể gõ câu hỏi, chọn một tỉnh trên bản đồ hoặc hỏi tiếp trong cùng cuộc hội thoại. Với các câu trả lời có dữ kiện, giao diện cho phép xem nguồn. Nếu thiếu căn cứ, hệ thống có thể trả lời một phần, hỏi lại hoặc từ chối.

[Báo cáo nghiên cứu (Word)](BAO_CAO/Đồ%20Án.docx) · [Bản PDF](BAO_CAO/Đồ%20Án.pdf) · [Hướng dẫn kỹ thuật](SOURCE/README.md) · [Mẫu truy vấn SPARQL](SOURCE/queries/)

[Thực nghiệm chuyển đổi địa danh và địa chỉ](artifacts/address_conversion_2026-12-26/README.md) · [Kết quả trước và sau](artifacts/address_conversion_2026-12-26/summary.json)

[Thực nghiệm bổ sung và hướng dẫn chấm độc lập](artifacts/review_2026-12-26/README.md) · [Kết quả truy xuất trên kho hiệu chỉnh](artifacts/review_2026-12-26/retrieval.json)

[Mã kiểm chứng](SOURCE/scripts/kiem_chung.py) · [Kết quả thực nghiệm ngày 25/12/2026](artifacts/qa_2026-12-25/ket_qua.json)

Để tính lại MRR@10, so sánh 60 cặp phản hồi và kiểm chứng mệnh đề trên 3.321 bản ghi, chạy lệnh sau từ thư mục gốc sau khi kích hoạt môi trường Python của dự án. Kết quả mới được ghi vào `local/ket_qua.json` để so sánh với bản đã lưu.

```bash
mkdir -p local
(cd local && python ../SOURCE/scripts/kiem_chung.py ..)
```

[Kiểm thử và các lỗi còn tồn tại ngày 24/12/2026](BAO_CAO/KIEM_THU_2026-12-24.md) · [Kho lưu trước khi dọn](https://github.com/amyamerkan/Graduation_Project/tree/2f5f87daf8cbb97626f4679d31654a91e52a4d3d/)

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

Khi có liên kết chuyển đổi phù hợp, hệ thống có thể đối chiếu tên tỉnh cũ với đơn vị kế thừa. Các quan hệ chuyển một phần địa bàn được giữ riêng.

Hệ thống **không** có dữ liệu về dân số, diện tích, giá vé, đặc sản, thời tiết hay trụ sở cơ quan. Với những câu này, VieGo nói rõ là thiếu thông tin.

## Cách hệ thống trả lời

![Kiến trúc giao diện, điều phối và tài nguyên](BAO_CAO/Diagrams/so_do_kien_truc_he_thong_viego.png)

1. Trình duyệt dựng bản đồ SVG từ `/assets/vn-map.json`. Chọn tỉnh sẽ tạo câu hỏi về mã hành chính và gửi qua `POST /v1/chat`.
2. FastAPI xử lý lịch sử hội thoại. Bộ định tuyến kết hợp TF-IDF, hồi quy logistic và quy tắc để chọn truy vấn đồ thị (KG), tìm văn bản (RAG) hoặc kết hợp cả hai.
3. RDFLib thực thi các mẫu SPARQL trên đồ thị. Nhánh văn bản dùng multilingual-E5-base, FAISS và siêu dữ liệu SQLite.
4. Với các truy vấn có cấu trúc được hỗ trợ, hệ thống lấy mệnh đề trực tiếp từ KG. Ở nhánh cần mô hình ngôn ngữ, Qwen3-0.6B chọn tối đa ba mã mệnh đề từ tập cho phép.
5. Bộ kiểm tra chéo đối chiếu mệnh đề với minh chứng và ràng buộc trước khi dựng câu trả lời. Việc khớp nguồn không bảo đảm bản thân nguồn luôn chính xác.

Xem [luồng xử lý câu hỏi](SOURCE/src/vn_assistant/question_processing.py), [lựa chọn mệnh đề](SOURCE/src/vn_assistant/generation.py) và [kiểm tra chéo](SOURCE/src/vn_assistant/cross_check.py).

## Thư mục

```text
Graduation_Project/
├── SOURCE/        Mã nguồn, truy vấn SPARQL, script, kiểm thử, tài liệu
│   ├── src/vn_assistant/   Backend FastAPI và giao diện web (static/)
│   ├── queries/            21 truy vấn SPARQL (.rq)
│   ├── scripts/            Thu thập dữ liệu, dựng chỉ mục, kiểm thử hệ thống
│   ├── tests/              Unit test (pytest)
│   └── docs/               Tài liệu kỹ thuật
├── data/          Dữ liệu hành chính, văn bản RAG, tập huấn luyện router
├── artifacts/     KG, chỉ mục FAISS, router đã huấn luyện, kết quả đánh giá
├── models/        Cấu hình Qwen3-0.6B (trọng số tải riêng)
└── BAO_CAO/       Báo cáo Word và PDF, sơ đồ và biên bản kiểm thử
```

## Cài đặt và chạy

Chạy lệnh từ thư mục gốc của kho mã. Gói ứng dụng khai báo Python ≥ 3.10. Để chạy đủ kiểm thử dữ liệu, dùng Python ≥ 3.12 vì gói `vietnam-provinces` được cài với điều kiện này. Phiên bản kiểm tra trên máy là Python 3.13.7.

Kho mã có đồ thị, bộ định tuyến và `metadata.sqlite3`. Trọng số Qwen, E5 và `vn.index` cần chuẩn bị riêng khi cài mới. Lệnh tải cả hai mô hình kiểm tra tối thiểu 3.850 MiB trống trên ổ dự án, đã tính phần dự phòng. Qwen lưu ở `models/Qwen3-0.6B/`, E5 dùng bộ nhớ đệm Hugging Face. Nếu máy đã có đầy đủ tài nguyên đúng phiên bản, có thể bỏ qua bước tải và dựng lại chỉ mục.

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

### Kiểm tra tài nguyên sau khi khởi động

Mở cửa sổ dòng lệnh thứ hai. Gọi `POST /v1/system/warmup` rồi `GET /health` trong Swagger. Bản chạy đầy đủ cần `status=ready` ở bước nạp và `retrieval_mode=full_faiss` ở bước kiểm tra. Riêng `/health` trả `ok` chỉ xác nhận dịch vụ đang phản hồi.

| Hiện tượng | Cách xử lý |
|---|---|
| `lexical_candidates_faiss` | Hệ thống dùng SQLite FTS5 để lọc ứng viên trước khi mã hóa bằng E5. Kiểm tra đường dẫn `vn.index`, dựng lại từ siêu dữ liệu nếu thiếu rồi khởi động lại dịch vụ. |
| Nạp mô hình trả HTTP 503 | Kiểm tra trọng số Qwen, bộ nhớ đệm E5, đồ thị và đường dẫn trong `SOURCE/.env`. Một số phép tra cứu trực tiếp bằng KG vẫn có thể hoạt động. |
| Yêu cầu trả HTTP 422 | Kiểm tra câu hỏi, `top_k` và lịch sử hội thoại theo hợp đồng bên dưới. |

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

Câu hỏi dài từ 2 đến 2.000 ký tự và phải còn ít nhất 2 ký tự sau khi làm sạch. `top_k` từ 1 đến 20, mặc định 5. Với `/v1/chat`, `history` có tối đa 12 lượt mang vai trò `user` hoặc `assistant`. Xem [khai báo API](SOURCE/src/vn_assistant/api.py) và [ví dụ sử dụng](SOURCE/docs/API.md).

## Kiểm thử

Trong cửa sổ thứ hai, kích hoạt môi trường từ thư mục gốc bằng `source .venv/bin/activate` trên macOS/Linux hoặc `.\.venv\Scripts\Activate.ps1` trong PowerShell. Chuyển vào `SOURCE` bằng `cd SOURCE`.

```bash
python -m pytest -q tests
python -m vn_assistant.cli eval-kg
python -m vn_assistant.cli eval-router
```

Ba lệnh sau cần máy chủ đang chạy trên cổng 8001. Nếu dùng Chromium do Playwright quản lý, chạy `python -m playwright install chromium` một lần và bỏ `--channel chrome`.

```bash
python scripts/verify_system.py --output ../artifacts/system_tests/local/backend_report.json
python scripts/verify_ui.py --channel chrome --output ../artifacts/system_tests/local/ui
python scripts/verify_report_examples.py --output ../artifacts/system_tests/local/report_examples.json
```

### Kiểm tra lại ngày 24/12/2026

Bộ pytest chạy đủ 644 ca trên Python 3.13. Kiểm thử API với mô hình thật cần khởi động máy chủ theo hướng dẫn trên. Để chạy thêm bộ 60 câu từ thư mục SOURCE, dùng `python scripts/verify_official_questions.py --output ../artifacts/system_tests/local/official.json`. Kết quả sau chỉnh sửa là số đo hồi quy.

### Kết quả kiểm tra ngày 22/12/2026

Bản này sửa danh mục cấp xã cũ theo Cục Thống kê, địa chỉ du lịch, cách hiểu mốc thời gian và câu có nhiều ý. Xem [kết quả](artifacts/qa_2026-12-22/). Lần chạy dùng máy chủ HTTP thật, Qwen, E5 và chỉ mục `full_faiss`.

| Nhóm | Đạt | Phạm vi |
|---|---:|---|
| pytest | 638/638 | Bộ đầy đủ có 644 ca. 6 ca của mô-đun cập nhật kho cần gói `vietnam_provinces`, chưa chạy trong lần này |
| KG | 17/17 | Truy vấn mẫu và các điều kiện bắt buộc |
| Định tuyến | 26/26 | Đúng cả miền và tuyến sau áp dụng quy tắc |
| API | 65/65 | [Kịch bản HTTP](SOURCE/evaluation/system_queries.json), gồm cả đầu vào sai |
| Chrome | 28/28 | Hội thoại, bản đồ, hiển thị và xử lý lỗi |
| 60 câu có đáp án chính thức | 47/60 lần đầu, 60/60 sau khi sửa | Lần đầu có 12 câu bị từ chối và 1 câu sai. Xem [EVALUATION.md](SOURCE/docs/EVALUATION.md) |

Trong 65 ca API, có 29 câu được trả lời đầy đủ, 1 câu được trả lời một phần, 5 câu cần làm rõ, 27 câu bị từ chối và 3 yêu cầu nhận HTTP 422 như dự kiến. Tỷ lệ đạt trên bộ ca phát triển không đo độ chính xác trên mọi câu hỏi thực tế. Các báo cáo có sẵn trong kho có thể thuộc lần chạy cũ. Dùng các lệnh trên để ghi kết quả mới vào thư mục `local`.

## Dữ liệu

![Quy trình xây dựng đồ thị và chỉ mục](BAO_CAO/Diagrams/so_do_pipeline_du_lieu_viego.png)

[Thống kê đồ thị](artifacts/kg/build_report.json) ghi nhận 17.955 nút và 28.459 quan hệ. [Cấu hình FAISS](artifacts/faiss/index_config.json) ghi nhận 33.218 vector 768 chiều, gồm 31.497 đoạn hành chính và 1.721 đoạn du lịch. Một tài liệu có thể tạo nhiều đoạn. Số vector vì thế khác số tài liệu.

- **Hành chính:** gói [vietnam-provinces 2026.9.0](https://pypi.org/project/vietnam-provinces/2026.9.0/), đối chiếu với [danh mục Cục Thống kê](https://danhmuchanhchinh.nso.gov.vn/) (34 tỉnh/thành, 3.321 đơn vị cấp xã) và bảng chuyển đổi đơn vị hành chính năm 2025.
- **Du lịch:** 451 hồ sơ điểm đến, chủ yếu từ [Cơ sở dữ liệu ngành Du lịch](https://csdl.vietnamtourism.gov.vn/).
- **Tổng cộng:** 31.948 bản ghi.
- Nguồn, thời điểm thu thập và giới hạn: [SOURCE/docs/DATA_SOURCES.md](SOURCE/docs/DATA_SOURCES.md) và [SOURCE/docs/DATA_PIPELINE.md](SOURCE/docs/DATA_PIPELINE.md).

## Giới hạn đã biết

- Đồ thị đã nối 5 huyện đảo với đặc khu tương ứng. Tra cứu theo ngày vẫn phụ thuộc vào các mốc danh mục đã lưu.
- Dữ liệu du lịch không ghi loại địa điểm (bãi biển, chùa…), nên danh sách theo tỉnh không lọc được theo loại.
- Một số mô tả có nêu năm công nhận di sản. Hệ thống chưa có danh mục đầy đủ về các lần công nhận hoặc di sản phi vật thể.
- Thêm dấu tự động chỉ áp dụng khi cả câu không có dấu nào.

## Tài liệu khác

- [Hướng dẫn kỹ thuật chi tiết](SOURCE/README.md)
- [Đánh giá](SOURCE/docs/EVALUATION.md) · [Thiết kế RAG](SOURCE/docs/RAG_DESIGN.md) · [Dữ liệu hành chính](SOURCE/docs/ADMINISTRATIVE_DATA.md) · [Dữ liệu du lịch](SOURCE/docs/TOURISM_DATA.md) · [Triển khai](SOURCE/docs/DEPLOYMENT.md)
- [Hồ sơ nghiên cứu và các phiên bản trước](https://github.com/amyamerkan/Graduation_Project/tree/2f5f87daf8cbb97626f4679d31654a91e52a4d3d/BAO_CAO/THESIS_2026/README.md)
