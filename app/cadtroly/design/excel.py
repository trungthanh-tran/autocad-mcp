"""Xuất bảng chi phí xây dựng nhà cho thuê ra Excel, có truy vết tin cậy A/B.

Sheet: "Chi phi" (bảng chi phí từng hạng mục), "Thong so" (diện tích, bố trí), "Kiem soat"
(căn cứ pháp lý + ghi chú tham khảo + chú giải tin cậy). Màu: A = số người dùng nhập (xanh),
B = suất/đơn giá tham khảo của tool (vàng).
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .house import LUU_Y, Layout

FILL = {"A": "C6EFCE", "B": "FFEB9C"}
TIEN = "#,##0"
CAN_CU = ("Nghị định 206/2026/NĐ-CP (quản lý chi phí đầu tư xây dựng, hiệu lực 01/7/2026); "
          "định mức Thông tư 38/2026/TT-BXD. Dự toán chính thức do đơn vị tư vấn có chứng chỉ lập.")


def _autosize(ws, maxw=70):
    for col in ws.columns:
        w = max((len(str(c.value)) if c.value is not None else 0) for c in col)
        ws.column_dimensions[get_column_letter(col[0].column)].width = min(max(10, w + 2), maxw)


def export_cost(layout: Layout, res: dict, out: str | Path) -> Path:
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    spec = layout.spec
    wb = Workbook()
    bold = Font(bold=True)

    # --- Chi phi ---
    ws = wb.active
    ws.title = "Chi phi"
    ws.append(["BẢNG CHI PHÍ XÂY DỰNG SƠ BỘ — NHÀ CHO THUÊ"])
    ws["A1"].font = Font(bold=True, size=13)
    ws.append(["Loại", "Phòng trọ khép kín" if spec.loai_phong == "phong_tro" else "Căn hộ mini",
               "Lập lúc", datetime.now().strftime("%d/%m/%Y %H:%M")])
    ws.append(["Đất", f"{spec.rong_lo_m:g}×{spec.sau_lo_m:g} m", "Số tầng", spec.so_tang])
    ws.append([])
    hdr = ["STT", "Hạng mục", "Khối lượng", "ĐV", "Đơn giá (đồng)", "Thành tiền (đồng)", "Tin cậy", "Nguồn", "Ghi chú"]
    ws.append(hdr)
    for c in ws[ws.max_row]:
        c.font = bold
    for i, r in enumerate(res["rows"], 1):
        ws.append([i, r.hang_muc, r.khoi_luong, r.don_vi, r.don_gia, r.thanh_tien, r.tin_cay, r.nguon, r.ghi_chu])
        row = ws.max_row
        for col in (5, 6):
            ws.cell(row=row, column=col).number_format = TIEN
        cell = ws.cell(row=row, column=7)
        cell.fill = PatternFill("solid", fgColor=FILL.get(r.tin_cay, "FFFFFF"))
        cell.alignment = Alignment(horizontal="center")
    ws.append([])
    trow = ws.max_row + 1
    ws.append(["", "TỔNG CỘNG", "", "", "", res["tong_cong_dong"]])
    for c in ws[trow]:
        c.font = bold
    ws.cell(row=trow, column=6).number_format = TIEN
    ws.append(["", "Suất bình quân (đồng/m² sàn)", "", "", "", res["suat_binh_quan_dong_m2"]])
    ws.cell(row=ws.max_row, column=6).number_format = TIEN
    ws.append([])
    ws.append(["A = đơn giá/hệ số người dùng nhập", "B = suất đầu tư/đơn giá THAM KHẢO của tool, cần xác nhận"])
    ws.append([res["ghi_chu_tham_khao"]])
    _autosize(ws)

    # --- Thong so ---
    wt = wb.create_sheet("Thong so")
    wt.append(["THÔNG SỐ BỐ TRÍ"])
    wt["A1"].font = bold
    dt = layout.dien_tich
    nhan = {
        "W_xay_dung_m": "Bề rộng xây dựng (m)", "D_xay_dung_m": "Chiều sâu xây dựng (m)",
        "footprint_m2": "Diện tích xây dựng 1 sàn (m²)", "dien_tich_san_xd_m2": "Tổng diện tích sàn XD (m²)",
        "so_phong_tang_1": "Số phòng tầng 1", "so_phong_tang_dien_hinh": "Số phòng tầng điển hình",
        "tong_so_phong": "Tổng số phòng", "dien_tich_phong_tb_m2": "Diện tích phòng trung bình (m²)",
        "ho_thang_may_canh_m": "Cạnh hố thang máy (m)",
    }
    wt.append(["Kiểu bố trí", layout.kieu_bo_tri])
    wt.append(["Diện tích sàn quy đổi (m²)", res["dien_tich_quy_doi_m2"]])
    for k, ten in nhan.items():
        wt.append([ten, dt.get(k)])
    wt.append([])
    wt.append(["Tầng", "Số phòng", "Diện tích phòng (m²)"])
    for c in wt[wt.max_row]:
        c.font = bold
    for fl in layout.floors:
        wt.append([fl.ten, fl.so_phong, fl.dien_tich_phong_m2])
    _autosize(wt)

    # --- Kiem soat ---
    wk = wb.create_sheet("Kiem soat")
    wk.append(["KIỂM SOÁT & CĂN CỨ"])
    wk["A1"].font = bold
    wk.append(["Căn cứ", CAN_CU])
    wk.append(["Lưu ý", LUU_Y])
    if layout.canh_bao:
        wk.append(["Cảnh báo bố trí", " | ".join(layout.canh_bao)])
    if res["can_hoi"]:
        wk.append([])
        wk.append(["Còn cần người dùng xác nhận (can_hoi):"])
        for q in res["can_hoi"]:
            wk.append([q.get("ma"), q.get("cau_hoi")])
    for row in wk.iter_rows():
        row[0].font = bold
    _autosize(wk, maxw=100)

    wb.save(out)
    return out
