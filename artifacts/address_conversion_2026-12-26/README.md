# Đối chiếu địa danh cũ với danh mục ngày 01/07/2025

Kết quả của mục 5.14.2, Bảng 5.26. Mỗi lượt gọi hàm xử lý của API chat cục bộ với câu hỏi gốc và lịch sử rỗng. Chỉ nội dung câu hỏi được chuyển vào VieGo. Mã câu, đáp án và siêu dữ liệu được dùng để chia mẫu và chấm bên ngoài ứng dụng. Không huấn luyện lại mô hình hay thay đổi đồ thị để khớp nhãn.

| Tập | Số câu | Có phản hồi cụ thể | Khớp đích | Cần làm rõ |
|---|---:|---:|---:|---:|
| [Trước hiệu chỉnh](../review_2026-12-26/viadminshift.jsonl) | 150 | 26 | 26 | 124 lượt từ chối |
| [Cùng câu sau hiệu chỉnh](replay.jsonl) | 150 | 150 | 150 | 0 |
| [Mẫu bổ sung dùng phân tích lỗi](additional.jsonl) | 213 | 207 | 206 | 6 |
| [Mẫu giữ riêng](heldout.jsonl) | 200 | 196 | 195 | 4 |

Trong mẫu đầu, 24 câu tra tỉnh, 50 câu tra xã và 50 câu đổi địa chỉ bị từ chối trước đây đều có kết quả khớp. 26 câu đã trả lời vẫn khớp. Tập bổ sung được dùng để kiểm tra và cải thiện cách phân biệt địa danh có dấu và nhận dạng tham chiếu trong hội thoại. Không cộng hai lần chạy của 150 câu thành 300 câu khác nhau.

## Cách tra cứu

VieGo nhận dạng cấp xã, huyện và tỉnh cũ trong câu. Với địa chỉ đầy đủ, tên huyện như Krông Nô không còn bị xem là tham chiếu tới câu hỏi trước. Hệ thống tìm đơn vị cũ trên đồ thị, phân biệt các tên đồng dạng khi bỏ dấu, kiểm tra quan hệ trực thuộc và theo liên kết chuyển đổi. Khi không xác định duy nhất đích, hệ thống yêu cầu làm rõ. Khi chỉ có một liên kết một phần, hệ thống chỉ trình bày đối chiếu nếu tên và mã nhất quán giữa hai danh mục, kèm giới hạn xác minh. Trường hợp này xuất hiện 21 lần trên mẫu chạy lại, 42 lần trên mẫu bổ sung và 30 lần trên mẫu giữ riêng. Kết quả không xác minh từng số nhà hay thửa đất.

## Chọn mẫu và cách chấm

Nguồn câu hỏi và đáp án là [ViAdminShift của Phan Binh Nguyen Lam và Nguyen Thai Anh](https://github.com/LLaammTTeerr/ViAdminShift/tree/a2a50883400f7ca914c6cc3605b90092387a0bd5), [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Ba tệp chọn lọc replay, additional và heldout được chia sẻ cùng giấy phép. Nhóm giữ nguyên câu hỏi và đáp án, thay đổi thứ tự, rút gọn siêu dữ liệu, thêm phản hồi, mã nguồn dữ liệu và chỉ báo đối chiếu. Bản gốc được kiểm tra bằng SHA-256 trước khi lấy mẫu.

Giữ 150 câu cũ. Các nhóm bổ sung theo thứ tự SHA-256 của chuỗi VieGoLocalities| nối mã câu, không lặp mã xã nguồn, mã tỉnh nguồn của câu tra tỉnh hoặc câu trùng sau chuẩn hóa. Mẫu bổ sung có 13 tỉnh còn lại, 100 xã và 100 địa chỉ. Mẫu giữ riêng lấy 100 xã và 100 địa chỉ khác. Mỗi nhóm địa chỉ bổ sung có 50 địa chỉ có dấu và 50 địa chỉ không dấu. Hai xã cũ khác nhau vẫn có thể cùng nhập vào một xã mới. Mẫu giữ riêng kiểm tra địa danh khác theo cùng dạng câu, không đại diện cho toàn bộ nhu cầu người dùng.

Chỉ tính phần đích được ghi rõ ngay trước mã đơn vị trong phản hồi. Câu tra tỉnh và tra xã cần khớp tên và mã tương ứng. Câu địa chỉ cần khớp thêm tên tỉnh đích. Tên được chuẩn hóa Unicode NFC, chữ hoa thường và khoảng trắng. Trường hợp khác dấu nháy trong tên Ea H’Leo ở mẫu bổ sung và khác vị trí dấu trong Thuận Hoà ở mẫu giữ riêng đều tính 0, dù trùng mã. Kết quả 195/200 gồm 96/100 câu tra xã và 99/100 câu địa chỉ. Chưa có đánh giá độc lập của con người về toàn bộ phản hồi.

Bộ [60 câu nội bộ](internal.jsonl) được chấm bằng quy tắc hiện có, gồm 12 trường hợp cần từ chối. Kết quả 60/60 là kiểm thử hồi quy. Mốc 47/60 so với 23/60 trong báo cáo vẫn là cặp thí nghiệm ban đầu. Không quy toàn bộ thay đổi từ 47 lên 60 cho riêng chức năng này.

## Kiểm chứng

Từ thư mục gốc, kiểm tra số liệu lưu sẵn không cần nạp mô hình.

```sh
python SOURCE/scripts/verify_address_conversion.py
```

Để kiểm tra cả cách chia mẫu, thêm tùy chọn --items kèm đường dẫn đến tệp items.jsonl gốc. Muốn chạy lại, chuẩn bị môi trường, mô hình và chỉ mục theo [hướng dẫn dự án](../../README.md). Chọn một thư mục đầu ra chưa tồn tại. Chương trình lấy tệp từ bản phát hành đã ghim hoặc nhận tệp qua --items.

```sh
export PYTHONPATH="$PWD/SOURCE/src" OMP_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false VECLIB_MAXIMUM_THREADS=1
python SOURCE/scripts/evaluate_address_conversion.py --output local/address_rerun
python SOURCE/scripts/verify_address_conversion.py --folder local/address_rerun
```

Kết quả này đo dịch vụ trong môi trường dự án, không đo máy chủ công khai. Bộ phiếu chấm trong đợt trước vẫn gắn với các phản hồi gốc.
