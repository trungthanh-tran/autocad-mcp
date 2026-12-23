"""Thiết kế sơ phác nhà ở cho thuê: bố trí mặt bằng + xuất DXF + ước tính chi phí sơ bộ."""
from __future__ import annotations

from .dxf import draw_dxf, render_floor_pngs, render_overview_png
from .excel import export_cost
from .report import build_report_html, export_report
from .sheets import draw_standard_dxf, render_sheet_pngs
from .house import (
    CostRow,
    Floor,
    HouseSpec,
    Layout,
    Rect,
    compute_layout,
    cost_questions,
    estimate_cost,
    layout_questions,
)
from .asbuilt import (
    LUU_Y_HT,
    NhaHT,
    PhongHT,
    TangHT,
    cau_hoi_hien_trang,
    dung_hien_trang,
    xep_hanh_lang_giua,
)
from .renovation import PhuongAn, de_xuat_cai_tao, do_dai_vach_trong_m, hoan_von
from .report import build_cai_tao_html, export_cai_tao_report

__all__ = [
    "HouseSpec", "Layout", "Floor", "Rect", "CostRow",
    "compute_layout", "layout_questions", "estimate_cost", "cost_questions",
    "draw_dxf", "render_floor_pngs", "render_overview_png", "export_cost",
    "draw_standard_dxf", "render_sheet_pngs", "export_report", "build_report_html",
    "NhaHT", "TangHT", "PhongHT", "dung_hien_trang", "cau_hoi_hien_trang",
    "xep_hanh_lang_giua", "LUU_Y_HT",
    "PhuongAn", "de_xuat_cai_tao", "do_dai_vach_trong_m", "hoan_von",
    "build_cai_tao_html", "export_cai_tao_report",
]
