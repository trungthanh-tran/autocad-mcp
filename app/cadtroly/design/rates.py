"""Suất đầu tư và đơn giá THAM KHẢO cho nhà ở cho thuê (nhà trọ / căn hộ mini).

QUAN TRỌNG — đây KHÔNG phải định mức hay đơn giá chính thức:
  * Các con số dưới đây là mức tham khảo thị trường để tính SƠ BỘ, giúp người dùng có
    điểm khởi đầu. Chúng thay đổi theo thời điểm, địa phương, vật liệu và nhà thầu.
  * Mọi dòng chi phí tính từ bảng này được gắn tin cậy "B" (tham khảo) và ghi rõ nguồn.
    Khi người dùng nhập đơn giá của mình, dòng đó thành "A" (theo người dùng).
  * Dự toán chính thức phải lập theo Nghị định 206/2026/NĐ-CP (quản lý chi phí đầu tư
    xây dựng) và định mức Thông tư 38/2026/TT-BXD, do đơn vị tư vấn có chứng chỉ thực hiện.

Đơn vị tiền: đồng (VND).
"""
from __future__ import annotations

# Suất đầu tư xây dựng phần nhà, đồng / m2 sàn xây dựng (gồm kết cấu + hoàn thiện + điện nước
# cơ bản, CHƯA gồm thang máy và hệ thống PCCC). Phân theo mức hoàn thiện.
SUAT_DAU_TU_DONG_M2: dict[str, int] = {
    "pho_thong": 5_500_000,    # hoàn thiện cơ bản, vật liệu phổ thông
    "trung_binh": 6_500_000,   # hoàn thiện trung bình
    "kha": 8_000_000,          # hoàn thiện khá
    "cao_cap": 11_000_000,     # hoàn thiện cao cấp
}

MUC_HOAN_THIEN_TEN = {
    "pho_thong": "Phổ thông",
    "trung_binh": "Trung bình",
    "kha": "Khá",
    "cao_cap": "Cao cấp",
}

# Thang máy tải khách loại nhỏ (gia đình / nhà trọ), trọn gói tham khảo theo số điểm dừng.
THANG_MAY_DONG = {
    "goi_co_ban": 320_000_000,        # ~3-4 điểm dừng, tải 300-450 kg
    "moi_diem_dung_them": 25_000_000,  # mỗi điểm dừng (tầng) tăng thêm
}

# Hệ thống PCCC: adder tham khảo trên m2 sàn (báo cháy, chữa cháy, thoát nạn cơ bản).
PCCC_DONG_M2 = 300_000

# Hệ số quy đổi diện tích sàn cho phần không phải tầng điển hình (THAM KHẢO).
# Dùng để ước lượng "diện tích sàn quy đổi" khi tính chi phí. Người dùng có thể sửa.
HE_SO_QUY_DOI = {
    "mong": 0.30,        # phần móng quy đổi theo footprint
    "mai_tum": 0.30,     # mái + tum thang/kỹ thuật quy đổi theo footprint
    "san_thuong": 0.50,  # sân thượng (nếu có) so với sàn kín
}

GHI_CHU_THAM_KHAO = (
    "Số liệu suất đầu tư/đơn giá là THAM KHẢO thị trường, không phải định mức chính thức. "
    "Hãy nhập đơn giá thực tế của bạn (hoặc báo giá nhà thầu) để kết quả chính xác. "
    "Dự toán chính thức lập theo NĐ 206/2026/NĐ-CP và định mức TT 38/2026/TT-BXD."
)
