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

# ----------------------------------------------------------------------------- CẢI TẠO
# Đơn giá CẢI TẠO nhà hiện trạng, đồng — THAM KHẢO thị trường (tin cậy "B"), KHÔNG phải định mức.
# Dùng để so sánh phương án sơ bộ; thay bằng báo giá nhà thầu để ra số đáng tin ("A").
CAI_TAO_DONG: dict[str, int] = {
    "pha_do_vach_m2": 200_000,          # phá dỡ tường/vách ngăn gạch + vận chuyển phế thải, /m² tường
    "xay_vach_m2": 550_000,             # xây tường gạch 110 + trát 2 mặt + sơn bả, /m² tường
    "wc_tron_goi": 25_000_000,          # 1 WC mới: chống thấm, ốp lát, thiết bị cơ bản, cấp thoát nước
    "dien_nuoc_m2": 300_000,            # đi lại điện nước, /m² sàn cải tạo
    "hoan_thien_m2": 250_000,           # sơn bả, sửa sàn/trần, /m² sàn cải tạo (chia lại phòng)
    "sua_nho_m2": 100_000,              # sửa chữa nhẹ, sơn lại, /m² sàn (giữ nguyên bố trí)
    "thang_ngoai_moi_tang": 35_000_000,  # thang sắt thoát hiểm ngoài nhà, /tầng phục vụ
    "pha_do_toan_bo_m2": 400_000,       # phá dỡ toàn bộ nhà + vận chuyển, /m² sàn hiện trạng
}
CAI_TAO_TEN = {
    "pha_do_vach_m2": "Phá dỡ vách ngăn cũ",
    "xay_vach_m2": "Xây vách ngăn mới",
    "wc_tron_goi": "WC mới (trọn gói)",
    "dien_nuoc_m2": "Điện nước cải tạo",
    "hoan_thien_m2": "Hoàn thiện (sơn bả, sàn, trần)",
    "sua_nho_m2": "Sửa chữa nhẹ, sơn lại",
    "thang_ngoai_moi_tang": "Thang thoát hiểm ngoài nhà",
    "pha_do_toan_bo_m2": "Phá dỡ toàn bộ nhà",
}
# Thời gian thi công (tháng) — không thu được tiền thuê trong thời gian này. THAM KHẢO.
THOI_GIAN_THI_CONG_THANG = {"A": 0.5, "B": 3.0, "C": 8.0}

GHI_CHU_CAI_TAO = (
    "Đơn giá cải tạo và thời gian thi công là THAM KHẢO thị trường, không phải định mức. "
    "Tường nào là tường chịu lực, có đục sàn/di dời thang được hay không phải do kỹ sư kết cấu "
    "khảo sát hiện trường. Xây mới cần xin phép xây dựng lại theo quy hoạch hiện hành."
)

GHI_CHU_THAM_KHAO = (
    "Số liệu suất đầu tư/đơn giá là THAM KHẢO thị trường, không phải định mức chính thức. "
    "Hãy nhập đơn giá thực tế của bạn (hoặc báo giá nhà thầu) để kết quả chính xác. "
    "Dự toán chính thức lập theo NĐ 206/2026/NĐ-CP và định mức TT 38/2026/TT-BXD."
)
