# Đối chiếu thực nghiệm bổ sung của VieGo

Mục 5.14 trong báo cáo phân biệt kết quả trên kho ứng dụng, phép thử ngoài nhóm và kế hoạch chấm độc lập. Không thay đổi bộ phân loại, trọng số, tuyến xử lý câu hỏi hay dữ liệu phục vụ ứng dụng.

## Truy xuất và đối chứng

[Điểm tổng hợp](retrieval.json) và [thứ hạng từng câu](rankings.jsonl) được tạo trên 31.948 tài liệu với chỉ mục 33.218 đoạn. Dùng trường split và id để nối với [nhãn truy xuất](../research_expansion_2026-10-30/research_gold.jsonl) và [câu viết tay](../research_expansion_2026-10-30/manual_development_gold.jsonl). Bảy cấu hình được chạy trên 52 câu phát triển, 211 câu kiểm tra và 16 câu khảo sát. Đối chứng tra khóa chỉ áp dụng cho 28 câu phát triển và 92 câu kiểm tra đúng loại. Tổng cộng có 2.073 kết quả xếp hạng.

| Phạm vi | E5 | Lai có điều kiện | Tra khóa |
|---|---:|---:|---:|
| 188 câu có nhãn dương | 0,3159 | 0,6485 | — |
| 126 câu còn mã tài liệu | 0,4714 | 0,9677 | — |
| 69 câu có mã và ngày | 0,0546 | 1,0000 | 1,0000 |
| 57 câu khác còn mã tài liệu | 0,9759 | 0,9285 | — |

Chỉ số là MRR@10. Cột 188 tính 0 cho 32 câu điểm đến và 30 câu điều khoản không có mã tài liệu khớp. Cách đếm này có thể bỏ sót tài liệu tương đương đã đổi mã. Với 23 câu yêu cầu ngày không được hỗ trợ, tra khóa và phương pháp lai đều trả rỗng. Thời gian của vòng lặp dùng chung không được dùng để so tốc độ.

## Câu hỏi từ bên ngoài

[150 phản hồi](viadminshift.jsonl) sử dụng câu hỏi và đáp án của Phan Binh Nguyen Lam và Nguyen Thai Anh, [ViAdminShift](https://github.com/LLaammTTeerr/ViAdminShift/tree/a2a50883400f7ca914c6cc3605b90092387a0bd5), [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Tệp mẫu được chia sẻ cùng giấy phép. Nhóm chọn và sắp xếp lại bản ghi, giữ nguyên câu hỏi và đáp án, rút gọn siêu dữ liệu rồi thêm phản hồi, trạng thái và kết quả so khớp của VieGo. Các trường chính là question, answer (đáp án tham khảo), response (phản hồi trước phần liệt kê nguồn) và status.

Chọn 50 câu dạng short cho mỗi nhóm T6_reverse và T5_ward_successor với hậu tố __reform, cùng 50 câu T4_address có dấu. Sắp theo SHA-256 của chuỗi VieGo26| nối mã câu. Loại câu trùng sau chuẩn hóa với 263 + 16 + 60 câu nội bộ và mã xã cũ đã chọn. Không đưa nhãn hay lịch sử vào yêu cầu. Các bên có thể dùng chung nguồn hành chính, nên không thể coi đây là tập kiến thức hoàn toàn mới.

VieGo trả lời 26/50 câu tỉnh, 0/50 câu cấp xã và 0/50 câu đổi địa chỉ. Trường destination_match so tên và mã tỉnh ở cuối phản hồi với nhãn của T6. Tất cả 26 phản hồi có nội dung khớp phần này. Trường exact so cả chuỗi, mention chỉ kiểm tra có nhắc đáp án. Các phép đo tự động không xác nhận mọi chi tiết hoặc chất lượng trích dẫn. Mẫu cân bằng theo dạng, do bên ngoài tạo theo khuôn. Không suy rộng thành tỷ lệ chính xác trên người dùng thực.

## Địa chỉ du lịch

[Bảng đối chiếu](tourism_addresses.jsonl) giữ 451 mã hồ sơ cùng URL nguồn gốc. [Danh sách nguồn bổ sung](../../SOURCE/evaluation/tourism_address_sources.json) lưu 11 địa chỉ mới. Nguồn trực tiếp có thể chỉ xác nhận đơn vị cấp xã. Không xem vị trí trụ sở là địa chỉ của toàn bộ khu du lịch. Đối chiếu cặp tên xã và tỉnh trên danh mục ngày 24/10/2026.

| Trạng thái | Số hồ sơ | Cách sử dụng |
|---|---:|---|
| direct_source | 12 | Có nguồn trực tiếp, gồm 1 hồ sơ cũ và 11 hồ sơ bổ sung |
| inferred_needs_review | 88 | Địa chỉ ứng viên suy từ bảng chuyển đổi, cần đối chiếu |
| missing_current | 293 | Thiếu địa chỉ theo đơn vị mới |
| unverified_no_legacy_flag | 58 | Không thấy dấu hiệu địa chỉ cũ, chưa xác minh |

Bảng bổ sung được giữ riêng để tái lập phép đo. Nếu áp dụng vào ứng dụng, cần tạo lại các tệp phụ thuộc, lập lại chỉ mục và đo lại trên phiên bản mới.

## Kiểm tra và tái lập từ thư mục gốc

Chạy kiểm chứng dữ liệu đã lưu hoặc tạo phiếu bằng Python 3, không cần tải mô hình.

```sh
python SOURCE/scripts/verify_review.py
python SOURCE/scripts/independent_review.py --prepare local/phieu
```

Để chạy lại thực nghiệm, dùng môi trường dự án, tải mô hình và khôi phục chỉ mục theo [hướng dẫn](../../README.md). Lệnh thứ hai và thứ ba dưới đây ghi lại kết quả truy xuất và địa chỉ trong thư mục này. Lệnh cuối tải bản dữ liệu công khai đã ghim và ghi phản hồi ra tệp mới. Có thể thêm --items kèm đường dẫn items.jsonl đã tải đúng phiên bản.

```sh
export PYTHONPATH="$PWD/SOURCE/src" OMP_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false VECLIB_MAXIMUM_THREADS=1
python SOURCE/scripts/evaluate_corrected_corpus.py
python SOURCE/scripts/build_address_review.py
python SOURCE/scripts/evaluate_viadminshift.py --output local/viadminshift_new.jsonl
```

## Phần phải có người tham gia

1. Gửi riêng Phieu_A.html và Phieu_B.html cho hai người khác nhau. Mỗi người chấm 146 phản hồi đã đảo thứ tự, ẩn tên cấu hình. Bao gồm hai phương án trên 60 câu nội bộ và 26 phản hồi có nội dung ở tập ngoài nhóm. 124 lượt từ chối bên ngoài đã được đếm riêng. Lưu hai phiếu gốc trước khi thảo luận.
2. Tính kết quả theo từng cấu hình, từng tiêu chí đúng và đủ. Mã chấm nhị phân 0 và 1. Hệ số kappa không xác định khi xác suất đồng thuận ngẫu nhiên bằng 1. Giữ các trường hợp bất đồng để xem lại, không thay bằng điểm thống nhất trước khi tính đồng thuận.

```sh
python SOURCE/scripts/independent_review.py --compare local/VieGo_A_146.json local/VieGo_B_146.json > local/dong_thuan.json
```

3. Để đánh giá câu hỏi tự nhiên, gửi [phiếu thu câu hỏi](../../SOURCE/evaluation/natural_questions.html) cho người chưa xem mẫu. Mục tiêu đề xuất là 100–200 câu khác nhau. Loại thông tin cá nhân, loại trùng, xác định đáp án và nguồn độc lập trước khi chạy. Không dùng tập này để tinh chỉnh. Chưa có kết quả người chấm hoặc câu tự nhiên trong các con số của báo cáo.
