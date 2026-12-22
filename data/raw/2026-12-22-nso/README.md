# Danh mục cấp xã ngày 30/06/2025 của Cục Thống kê

- Nguồn: dịch vụ tra cứu công khai `https://danhmuchanhchinh.nso.gov.vn/DMDVHC.asmx`, hàm `DanhMucPhuongXa`, tham số `DenNgay=30/06/2025`, các tham số khác để trống. Lấy ngày 22/12/2026.
- `danh_muc_xa_2025-06-30.csv` có 9.843 dòng, giữ nguyên mã và tên của nguồn, chỉ đổi từ XML sang CSV.

Hai điểm cần biết khi dùng:

1. Danh mục này thiếu toàn bộ tỉnh Bắc Giang (mã 24 đã được cấp lại cho Bắc Ninh sau sắp xếp). Điều 5 Nghị quyết 1191/NQ-UBTVQH15 ngày 28/09/2024 ghi tỉnh Bắc Giang có 192 đơn vị cấp xã, gồm 143 xã, 35 phường và 14 thị trấn. Cộng lại được 9.843 + 192 = 10.035, đúng bằng tổng số trong Tờ trình 2174 ngày 08/05/2025 của Bộ Nội vụ.
2. Cột `type` ghi sai loại ở ba dòng: 15061 Thị trấn Ngọc Lặc, 27046 Phường 5 và 27076 Phường 15 (quận Phú Nhuận) đều bị ghi là "Xã". VieGo lấy loại theo tên đơn vị.

Kết quả theo tên đơn vị tại 30/06/2025: 7.692 xã, 1.726 phường, 617 thị trấn. Tờ trình 2174 ghi 7.694 xã và 1.724 phường vì còn tính Tân Hòa và Tân Hải (Phú Mỹ, Bà Rịa - Vũng Tàu) là xã. Hai nơi này thành phường từ 01/03/2025 theo Nghị quyết 1365/NQ-UBTVQH15.
