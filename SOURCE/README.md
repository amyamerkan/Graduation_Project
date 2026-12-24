# VieGo — Hướng dẫn kỹ thuật

Xem [README gốc](../README.md) để cài đặt trên Windows, macOS hoặc Linux và [báo cáo Word năm 2026](../BAO_CAO/Đồ%20Án.docx) để tra cứu lý thuyết, thiết kế, triển khai và thực nghiệm. [Hồ sơ THESIS_2026](https://github.com/amyamerkan/Graduation_Project/tree/2f5f87daf8cbb97626f4679d31654a91e52a4d3d/BAO_CAO/THESIS_2026/README.md) lưu tài liệu nghiên cứu của các giai đoạn trước.

- [Kiến trúc](../BAO_CAO/Diagrams/so_do_kien_truc_he_thong_viego.png) gồm giao diện HTML/CSS/JavaScript với bản đồ SVG, FastAPI và các tài nguyên truy xuất, lựa chọn mệnh đề.
- [Quy trình dữ liệu](../BAO_CAO/Diagrams/so_do_pipeline_du_lieu_viego.png) tách nhánh RDFLib với [21 mẫu SPARQL](queries/) khỏi nhánh E5, FAISS và SQLite. Bộ định tuyến có thể sử dụng từng nhánh hoặc kết hợp cả hai.
- [API](src/vn_assistant/api.py) tiếp nhận câu hỏi và lịch sử. [Bộ tạo phản hồi](src/vn_assistant/generation.py) dùng quy tắc hoặc Qwen3-0.6B để chọn mệnh đề. [Bộ xác minh](src/vn_assistant/cross_check.py) kiểm tra mệnh đề trước khi hiển thị nguồn.

## Bộ tài liệu dự án

Các tài liệu dưới đây được lập ở nhiều thời điểm. Khi kiểm tra cấu hình đang dùng, đối chiếu với [Settings](src/vn_assistant/config.py) và [cấu hình chỉ mục](../artifacts/faiss/index_config.json).

| File | Nội dung |
|---|---|
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | Frontend, Backend, AI, lưu trữ và luồng hỏi đáp |
| [DATABASE.md](docs/DATABASE.md) | Schema JSONL/SQLite, quan hệ KG, FAISS và Neo4j tùy chọn |
| [API.md](docs/API.md) | Endpoint, request, response, trạng thái nghiệp vụ và HTTP errors |
| [DEPLOYMENT.md](docs/DEPLOYMENT.md) | Server/cloud VM, cấu hình, systemd, reverse proxy và rollback |
| [DATA_SOURCES.md](docs/DATA_SOURCES.md) | URL nguồn, xuất xứ, giới hạn tin cậy và thời điểm thu thập |
| [DATA_PIPELINE.md](docs/DATA_PIPELINE.md) | Thu thập, làm sạch, snapshot, chunking, embedding và build artifacts |
| [RAG_DESIGN.md](docs/RAG_DESIGN.md) | Router, retrieval, lựa chọn minh chứng, prompt và cross-check |
| [ADMINISTRATIVE_DATA.md](docs/ADMINISTRATIVE_DATA.md) | Mã đơn vị, địa giới cũ–mới, chuyển một phần và truy vấn thời gian |
| [TOURISM_DATA.md](docs/TOURISM_DATA.md) | Hồ sơ điểm đến, địa chỉ, alias, văn hóa và lịch sử |
| [EVALUATION.md](docs/EVALUATION.md) | Bộ câu hỏi, chỉ số, kết quả đã xác nhận và phạm vi báo cáo cũ |

## Chạy trên macOS và Linux

Cấu trúc thư mục sử dụng:

```text
Graduation_Project/
├── SOURCE/
├── .venv/
├── data/
├── artifacts/
└── models/Qwen3-0.6B/
```

Tạo môi trường bằng `python3 -m venv .venv` tại thư mục gốc nếu chưa có, sau đó chạy trong `SOURCE`. Chỉ tải mô hình và khôi phục chỉ mục khi cần cài mới.

```bash
../.venv/bin/python -m pip install -e '.[dev,data]'
../.venv/bin/python scripts/download_runtime_models.py --models all
../.venv/bin/python scripts/rebuild_index_from_metadata.py --device cpu
bash scripts/run_assistant.sh
```

Mô hình mặc định là Qwen3-0.6B trên Transformers/PyTorch, tự chọn MPS khi có. Settings tự tìm dữ liệu và artifacts trong thư mục `Graduation_Project`. Khi cần đổi cấu hình, sao chép `.env.example` thành `.env` và chỉnh giá trị.

Giao diện: [http://127.0.0.1:8001/](http://127.0.0.1:8001/). Swagger: [http://127.0.0.1:8001/docs](http://127.0.0.1:8001/docs). Giao diện tự chuẩn bị mô hình khi cần; lần nạp đầu chậm hơn các lượt sau.

```bash
curl -X POST http://127.0.0.1:8001/v1/system/warmup
curl -X POST http://127.0.0.1:8001/v1/chat \
  -H 'Content-Type: application/json' \
  -d '{"question":"Đơn vị có mã hành chính 00070 là gì?","top_k":3,"history":[]}'
```

## API

| Endpoint | Chức năng |
|---|---|
| `GET /health` | Tệp dữ liệu hiện có và trạng thái dịch vụ đã nạp |
| `GET /` | Giao diện đàm thoại VieGo |
| `POST /v1/classify` | Phân loại route/domain, tạo kế hoạch và ràng buộc |
| `POST /v1/query` | Bước 1–2: truy xuất có bộ lọc, minh chứng, thời gian |
| `POST /v1/rag/search` | Tìm top-k văn bản theo miền |
| `GET /v1/llm/status` | Trạng thái thực tế của mô hình |
| `POST /v1/llm/warmup` | Nạp mô hình local hoặc kiểm tra dịch vụ vLLM |
| `POST /v1/system/warmup` | Chuẩn bị KG, E5, retriever và LLM |
| `POST /v1/answer` | Câu trả lời, nguồn minh chứng và kết quả cross-check |
| `POST /v1/chat` | Hỏi đáp có lịch sử và giải quyết một số câu hỏi nối tiếp |

Các phép tra mã, đếm và liệt kê được hỗ trợ có thể chọn mệnh đề trực tiếp từ KG. Khi cần LLM, `/v1/answer` cho phép chọn tối đa ba mã mệnh đề đã chuẩn bị từ minh chứng. Backend xác nhận lại mệnh đề, loại nội dung không đạt và định dạng câu trả lời. Đây là chế độ phát sinh có kiểm soát; chưa xác minh được diễn giải ngữ nghĩa tự do hoặc tính đúng đắn tuyệt đối của nguồn.

## Dữ liệu dùng cho phiên bản hiện tại

Tập đang dùng có 31.948 tài liệu: 28.139 bản ghi danh mục/chuyển đổi hành chính, 37 trang thuộc tính văn bản chính thức, 3.321 dòng đối chiếu Cục Thống kê và 451 hồ sơ điểm du lịch; đợt bổ sung mới thêm 251 điểm đến và 3.321 dòng tham chiếu hành chính chính thức. Chỉ mục hiện có 33.218 vector 768 chiều, gồm 31.497 đoạn hành chính và 1.721 đoạn du lịch. Điểm du lịch vẫn bao gồm địa điểm lịch sử, bảo tàng và công trình phục vụ tham quan. Nhánh hỏi đáp di sản phi vật thể đã được bỏ.

- `Graduation_Project/data/structured_records.jsonl`: đầu vào KG có cấu trúc, ba snapshot riêng.
- `Graduation_Project/data/rag_dataset_final.jsonl`: văn bản dùng để mã hóa E5 và tìm kiếm FAISS.
- `Graduation_Project/data/router_training.csv`: 3.402 câu huấn luyện, hai miền và ba hướng truy xuất.
- [Danh mục đối chiếu 30/06/2025](../data/raw/2026-12-22-nso/). Kiểm thử cần tệp CSV trong thư mục này.
- [Kho lịch sử trước khi dọn](https://github.com/amyamerkan/Graduation_Project/tree/2f5f87daf8cbb97626f4679d31654a91e52a4d3d/) giữ HTML thô, dữ liệu tháng 10, bản thử D0/D1, tệp lưu trữ và báo cáo cũ. Để chạy lại các thí nghiệm lịch sử, dùng một thư mục riêng tại commit `2f5f87d` và dựng lại chỉ mục theo hướng dẫn của phiên bản đó.

Danh mục gốc từ `vietnam-provinces==2026.9.0`. Đợt bổ sung đã đối chiếu đủ 34 tỉnh/3.321 đơn vị cấp xã hiện tại với bảng Cục Thống kê, đối chiếu riêng 34 tỉnh năm 2025 và cập nhật 29 tên/cách ghi khác nhau ở snapshot hiện tại. Ba snapshot vẫn được giữ riêng; chưa có xác minh toàn văn mọi văn bản hoặc timeline liên tục. Bảng chuyển đổi giữ riêng trường hợp chuyển một phần địa bàn. Địa chỉ du lịch được giữ theo nguồn và có thể còn địa danh cũ.

Đợt cập nhật ngày 25/10/2026 đã huấn luyện lại TF-IDF/Logistic Regression của router, xây lại KG và FAISS; đoạn văn mới/đã sửa được mã hóa E5, đoạn không đổi tái sử dụng vector cùng cấu hình. Trọng số E5 và Qwen vẫn pretrained, không fine-tune hai mô hình này. Kết quả của đợt đó được lưu riêng trong hồ sơ lịch sử.

## Thu thập và xây lại

Đây là các lệnh cho từng giai đoạn nghiên cứu. Khi cài đặt bản bàn giao, dùng hướng dẫn ở README gốc để dựng chỉ mục từ SQLite. Chạy các thử nghiệm thu thập trong bản sao riêng để tránh ghi đè dữ liệu đã hiệu chỉnh.

Chạy từ `Graduation_Project/SOURCE`:

```bash
../.venv/bin/python -m pip install -e '.[dev,data]'
../.venv/bin/python scripts/collect_domain_data.py
../.venv/bin/python scripts/collect_official_administration.py
../.venv/bin/python scripts/train_domain_models.py
/usr/bin/caffeinate -i ../.venv/bin/python scripts/build_vectors.py --dataset ../data/rag_dataset_final.jsonl --output ../artifacts/faiss --device mps --batch-size 32
```

Thu thập dùng cache HTTP và giãn lượt truy cập. Hai lệnh thu thập chỉ ghi dữ liệu thô; bước `prepare_domain_corpus.py` đã được chạy một lần để lọc và chuyển tập đang dùng. Script này không cho ghi đè nhật ký chuyển đổi đã hoàn tất. Để cập nhật lần tiếp theo cần kiểm tra dữ liệu thô và chuẩn bị phiên bản tập dữ liệu mới trước khi xây lại.

Chỉ chạy một lượt build FAISS với cùng cấu hình. Tiến độ ở `Graduation_Project/artifacts/faiss/build_progress.json`; checkpoint ở `vn.index.build/` cho phép tiếp tục khi dừng giữa chừng. Đợi build hoàn tất rồi khởi động lại API để nạp chỉ mục mới. Kết quả đánh giá router là tập phát triển tự xây, không đại diện độ chính xác thực tế trên toàn bộ người dùng.

## Kiểm thử

Ngày 22/12/2026, bản cục bộ đạt 638/638 ca pytest chạy được trên máy (6 ca khác cần gói `vietnam_provinces`), 17/17 ca KG, 26/26 ca định tuyến, 65/65 ca HTTP, 23/23 câu hồi quy bổ sung và 28/28 bước Chrome. Hai tập lệnh đối chiếu với đồ thị đạt 559/559 ca cấp tỉnh và 391/391 ca cấp xã khi tắt LLM và FAISS. Chi tiết nằm trong [bảng kết quả và giới hạn phép đo](../README.md#kiểm-thử). Kiểm tra `retrieval_mode` trong `GET /health` sau khi nạp để phân biệt `full_faiss` với chế độ lọc ứng viên `lexical_candidates_faiss`.

Chạy trong `SOURCE` từ cửa sổ thứ hai. Hai lệnh cuối cần máy chủ đang hoạt động và bước kiểm tra giao diện dùng Chrome đã cài.

```bash
../.venv/bin/python -m pytest -q
../.venv/bin/python -m vn_assistant.cli eval-kg
../.venv/bin/python -m vn_assistant.cli eval-router
../.venv/bin/python scripts/verify_system.py
../.venv/bin/python scripts/verify_ui.py --channel chrome
```

Kiểm thử đầy đủ cần server ở cổng 8001 với KG, E5 và Qwen. Giao diện có thể kiểm tra riêng khi chỉ có KG bằng `python scripts/verify_ui.py --channel chrome`. Kiểm tra UI có mô phỏng lỗi mạng và phản hồi sai định dạng. Báo cáo ghi rõ thời gian, phạm vi, chế độ truy xuất và các tình huống đạt/trượt tại `Graduation_Project/artifacts/system_tests/`.

Bộ khóa đồng bộ tải/sử dụng E5 và Qwen giảm lỗi tranh chấp MPS. Chi tiết dấu vết SIGSEGV và cách sửa nằm trong mục 10.6 của file giải thích. Khi thử khởi tạo đồng thời, dùng `scripts/verify_concurrent_startup.py` với một server mới khởi động.

Adapter LLaMA-2 và vLLM có chung hợp đồng sinh câu; việc chạy thật trên môi trường phù hợp vẫn cần kiểm chứng riêng. Chế độ hiện tại dùng Qwen nhỏ trên Mac theo lựa chọn kiểm thử.
