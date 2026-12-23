"""Sơ phác mặt bằng nhà cho thuê + ước tính chi phí: bố trí, diện tích, can_hoi, DXF, tin cậy."""
import ezdxf
import pytest
from openpyxl import load_workbook

from cadtroly.design import (
    HouseSpec,
    compute_layout,
    draw_dxf,
    draw_standard_dxf,
    estimate_cost,
    export_cost,
    export_report,
    layout_questions,
    render_floor_pngs,
    render_overview_png,
    render_sheet_pngs,
)


def test_bo_tri_hanh_lang_mot_ben_lo_hep():
    spec = HouseSpec(rong_lo_m=5, sau_lo_m=20, so_tang=5, dien_tich_thang_may_m2=2.56)
    lay = compute_layout(spec)
    assert lay.kieu_bo_tri.startswith("hành lang một bên")        # lô 5 m → một dãy phòng
    assert lay.dien_tich["footprint_m2"] == 100.0
    assert lay.dien_tich["dien_tich_san_xd_m2"] == 500.0          # 100 × 5 tầng
    assert lay.dien_tich["ho_thang_may_canh_m"] == pytest.approx(1.6, abs=0.01)
    assert lay.floors[0].so_phong >= 1
    assert lay.dien_tich["tong_so_phong"] >= lay.floors[-1].so_phong


def test_bo_tri_hanh_lang_giua_lo_rong():
    spec = HouseSpec(rong_lo_m=10, sau_lo_m=18, so_tang=5, dien_tich_thang_may_m2=2.89)
    lay = compute_layout(spec)
    assert lay.kieu_bo_tri.startswith("hành lang giữa")           # lô rộng → hai dãy
    # có phòng ở cả dải trái (x=0) và dải phải
    phong = [r for fl in lay.floors for r in fl.rects if r.loai == "phong"]
    assert any(r.x == 0 for r in phong) and any(r.x > 0 for r in phong)


def test_can_hoi_khi_chua_xac_nhan():
    spec = HouseSpec(rong_lo_m=6, sau_lo_m=16, so_tang=4)          # thiếu thang máy, chưa xác nhận lùi/PCCC
    hoi = layout_questions(spec, compute_layout(spec))
    ma = {q["ma"] for q in hoi}
    assert {"khoang_lui", "thang_may", "pccc"} <= ma               # không tự quyết, hỏi đủ

    spec2 = HouseSpec(rong_lo_m=6, sau_lo_m=16, so_tang=4, dien_tich_thang_may_m2=2.56,
                      xac_nhan_khoang_lui=True, xac_nhan_pccc=True)
    assert layout_questions(spec2, compute_layout(spec2)) == []    # đã xác nhận → hết hỏi


def test_khoang_lui_qua_lon_bao_loi():
    with pytest.raises(ValueError):
        compute_layout(HouseSpec(rong_lo_m=4, sau_lo_m=10, so_tang=2, lui_trai_m=3, lui_phai_m=3))


def test_dxf_xuat_du_layer(tmp_path):
    spec = HouseSpec(rong_lo_m=8, sau_lo_m=18, so_tang=6, dien_tich_thang_may_m2=2.56,
                     so_thang_thoat_nan=2, dien_tich_phong_ky_thuat_pccc_m2=6)
    p = draw_dxf(compute_layout(spec), tmp_path / "nha.dxf")
    assert p.exists()
    doc = ezdxf.readfile(str(p))
    tens = {l.dxf.name for l in doc.layers}
    assert {"TUONG", "THANG", "THANG_MAY", "HANH_LANG", "PHONG", "WC", "PCCC"} <= tens
    assert len(list(doc.modelspace())) > 10


def test_chi_phi_tham_khao_la_B_nguoi_dung_la_A():
    lay = compute_layout(HouseSpec(rong_lo_m=6, sau_lo_m=16, so_tang=4, dien_tich_thang_may_m2=2.56))
    # dùng bảng tham khảo
    res = estimate_cost(lay, muc_hoan_thien="trung_binh")
    nha = next(r for r in res["rows"] if r.hang_muc == "Xây dựng phần nhà")
    assert nha.tin_cay == "B" and nha.thanh_tien > 0
    assert any(q["ma"] == "suat_dau_tu" for q in res["can_hoi"])    # còn hỏi đơn giá thực tế
    assert res["tong_cong_dong"] > 0

    # người dùng nhập đơn giá → A, hết hỏi suất đầu tư
    res2 = estimate_cost(lay, suat_dau_tu_dong_m2=7_000_000, don_gia_thang_may_dong=350_000_000,
                         pccc_dong_m2=250_000)
    nha2 = next(r for r in res2["rows"] if r.hang_muc == "Xây dựng phần nhà")
    assert nha2.tin_cay == "A"
    assert res2["can_hoi"] == []
    # tổng = diện tích quy đổi × 7tr + thang máy + pccc
    assert res2["tong_cong_dong"] == round(res2["dien_tich_quy_doi_m2"] * 7_000_000
                                           + 350_000_000 + res2["dien_tich_san_m2"] * 250_000)


def test_chi_phi_muc_hoan_thien_sai():
    lay = compute_layout(HouseSpec(rong_lo_m=6, sau_lo_m=16, so_tang=3, dien_tich_thang_may_m2=2.56))
    with pytest.raises(ValueError):
        estimate_cost(lay, muc_hoan_thien="sieu_cap")


def test_ve_tat_ca_tang():
    spec = HouseSpec(rong_lo_m=6, sau_lo_m=16, so_tang=5, dien_tich_thang_may_m2=2.56)
    lay = compute_layout(spec, tat_ca_tang=True)
    assert len(lay.floors) == 5                                   # mỗi tầng một khung
    assert lay.floors[0].ten.startswith("TẦNG 1")
    assert lay.floors[4].ten == "TẦNG 5"
    assert lay.dien_tich["dien_tich_san_xd_m2"] == lay.dien_tich["footprint_m2"] * 5
    # mặc định chỉ 2 khung (tầng 1 + điển hình)
    assert len(compute_layout(spec).floors) == 2


def test_render_png_tung_tang(tmp_path):
    spec = HouseSpec(rong_lo_m=6, sau_lo_m=16, so_tang=3, dien_tich_thang_may_m2=2.56)
    lay = compute_layout(spec, tat_ca_tang=True)
    pngs = render_floor_pngs(lay, tmp_path / "nha")
    assert len(pngs) == 3                                         # một PNG mỗi tầng
    for p in pngs:
        from pathlib import Path
        f = Path(p)
        assert f.exists() and f.suffix == ".png" and f.stat().st_size > 0


def test_anh_tong_hop(tmp_path):
    lay = compute_layout(HouseSpec(rong_lo_m=6, sau_lo_m=16, so_tang=4, dien_tich_thang_may_m2=2.56),
                         tat_ca_tang=True)
    from pathlib import Path
    p = render_overview_png(lay, tmp_path / "tong-hop.png")
    assert p and Path(p).exists() and Path(p).stat().st_size > 0


def test_ban_ve_chuan_a3(tmp_path):
    spec = HouseSpec(rong_lo_m=6, sau_lo_m=16, so_tang=4, dien_tich_thang_may_m2=2.56,
                     dien_tich_phong_ky_thuat_pccc_m2=6)
    lay = compute_layout(spec, tat_ca_tang=True)
    path, info = draw_standard_dxf(lay, tmp_path / "chuan.dxf", scale=100)
    from pathlib import Path
    assert Path(path).exists()
    assert info["ty_le"] == "1:100" and info["kho_giay"] == "A3"
    # 4 tầng + mặt cắt + mặt đứng = 6 bản vẽ
    assert info["so_ban_ve"] == len(lay.floors) + 2
    doc = ezdxf.readfile(path)
    tens = {l.dxf.name for l in doc.layers}
    assert {"KHUNG-TEN", "KT-MATCAT", "KT-MATDUNG", "COT-DO"} <= tens   # có khung tên, mặt cắt, mặt đứng
    # khung tên ghi rõ sơ phác chưa thẩm định
    txt = " ".join(e.text if e.dxftype() == "MTEXT" else "" for e in doc.modelspace())
    assert "CHƯA THẨM ĐỊNH" in txt and "A3" in txt
    png = render_sheet_pngs(lay, tmp_path / "chuan.png", scale=100)
    assert png and Path(png).exists()


def test_ty_le_tu_chon_vua_a3():
    from cadtroly.design.sheets import pick_scale
    assert pick_scale(6, 16) == 100            # lô nhỏ → 1:100
    assert pick_scale(40, 60) >= 200           # lô lớn → tỉ lệ nhỏ hơn để vừa khổ


def test_tai_lieu_phuong_an_html(tmp_path):
    spec = HouseSpec(rong_lo_m=6, sau_lo_m=16, so_tang=4, dien_tich_thang_may_m2=2.56,
                     dien_tich_phong_ky_thuat_pccc_m2=6, xac_nhan_khoang_lui=True, xac_nhan_pccc=True)
    lay = compute_layout(spec, tat_ca_tang=True)
    res = estimate_cost(lay, suat_dau_tu_dong_m2=7_000_000, don_gia_thang_may_dong=350_000_000,
                        pccc_dong_m2=250_000)
    p, anh = export_report(lay, res, tmp_path / "phuong-an.html", scale=100,
                           can_hoi_layout=layout_questions(spec, lay))
    from pathlib import Path
    assert Path(p).exists()
    t = Path(p).read_text(encoding="utf-8")
    assert "PHƯƠNG ÁN SƠ BỘ" in t and "TỔNG CỘNG" in t
    assert "QCVN 06:2022" in t                      # lưu ý pháp lý
    assert "data:image/png;base64" in t             # ảnh nhúng, file tự chứa
    assert anh["anh_mat_bang"] and anh["anh_ban_ve_chuan"]


def test_so_do_vi_tri_lk1(tmp_path):
    from pathlib import Path

    from cadtroly.design.sheets import build_standard_doc
    from cadtroly.design.site import SiteInfo, render_site_png, site_extent
    mt, sau = 9.88, round(186.9 / 9.88, 2)
    site = SiteInfo("LK-1", 186.9, mt, sau, duong={"truoc": "đường nhựa", "phai": "đường bê tông"},
                    lan_can={"trai": "LK-2", "sau": "LK-3"})
    w, h = site_extent(site)
    assert w > mt and h > sau                                   # có chừa lề cho đường/lô liền kề
    p = render_site_png(site, tmp_path / "vitri.png")
    assert p and Path(p).exists()
    # sơ đồ vị trí là bản vẽ đầu trong bộ chuẩn khi có site
    lay = compute_layout(HouseSpec(mt, sau, 4, 2.56), tat_ca_tang=True)
    _doc, info = build_standard_doc(lay, scale=100, site=site)
    assert info["so_ban_ve"] == len(lay.floors) + 3            # +vị trí +mặt cắt +mặt đứng
    doc, _i = build_standard_doc(lay, scale=100, site=site)
    tens = {l.dxf.name for l in doc.layers}
    assert {"RANH-THUA", "DUONG-GT", "LO-LANCAN", "HUONG-BAC"} <= tens


def test_tai_lieu_co_so_do_vi_tri(tmp_path):
    from pathlib import Path

    from cadtroly.design import export_report
    from cadtroly.design.site import SiteInfo
    spec = HouseSpec(9.88, 18.92, 5, 2.56, xac_nhan_khoang_lui=True, xac_nhan_pccc=True)
    lay = compute_layout(spec, tat_ca_tang=True)
    res = estimate_cost(lay, suat_dau_tu_dong_m2=7_000_000)
    site = SiteInfo("LK-1", 186.9, 9.88, 18.92, duong={"truoc": "đường nhựa"}, lan_can={"trai": "LK-2"})
    p, anh = export_report(lay, res, tmp_path / "pa.html", scale=100, site=site)
    t = Path(p).read_text(encoding="utf-8")
    assert "Sơ đồ vị trí" in t and "LK-1" in t and anh["anh_vi_tri"]


def test_thua_da_giac_hinh_thang_va_footprint(tmp_path):
    """Thửa khai báo bằng đỉnh (hình thang) → vẽ đúng hình, footprint nội tiếp ôm cạnh ngắn."""
    from pathlib import Path

    from cadtroly.design.site import SiteInfo, render_site_png
    # LK-1: mặt tiền vát, trái (LK-2) sâu 21.18, phải (đường bê tông) 17.55
    dinh = [(0, 0), (9.88, 3.63), (9.88, 21.18), (0, 21.18)]
    lay = compute_layout(HouseSpec(9.88, 17.55, 5, 2.56), tat_ca_tang=True)
    site = SiteInfo("LK-1", 186.9, 9.88, 21.18, duong={"phai": "đường bê tông"},
                    dinh=dinh, xay_rong=lay.W, xay_sau=lay.D)
    pts = site.polygon()
    assert pts[0] == (0.0, 0.0) and max(y for _x, y in pts) == 21.18   # đúng đỉnh, không bị ép chữ nhật
    assert site.bbox() == (9.88, 21.18)
    p = render_site_png(site, tmp_path / "thang.png")
    assert p and Path(p).exists()


def test_thang_thoat_hiem_ngoai_nha(tmp_path):
    """Khai báo thang_ngoai → vẽ được sơ đồ có layer thang ngoài, không chặn luồng."""
    from pathlib import Path

    import ezdxf as _ez

    from cadtroly.design.site import SiteInfo, _ensure_site_layers, draw_site, render_site_png
    dinh = [(0, 0), (9.88, 3.63), (9.88, 21.18), (0, 21.18)]
    lay = compute_layout(HouseSpec(9.88, 17.55, 5, 2.56), tat_ca_tang=True)
    site = SiteInfo("LK-1", 186.9, 9.88, 21.18, duong={"truoc": "đường nhựa"},
                    dinh=dinh, xay_rong=lay.W, xay_sau=lay.D, thang_ngoai="truoc")
    doc = _ez.new(setup=True)
    _ensure_site_layers(doc)
    draw_site(doc.modelspace(), 0.0, 0.0, site, 0.3)
    assert "THANG-NGOAI" in {l.dxf.name for l in doc.layers}
    p = render_site_png(site, tmp_path / "ngoai.png")
    assert p and Path(p).exists()


def test_asbuilt_dung_hien_trang(tmp_path):
    """Dựng hiện trạng từ bảng phòng: che_do='hien_trang', đếm phòng đúng, phòng ?→can_hoi, xuất DXF."""
    from pathlib import Path

    from cadtroly.design import draw_dxf
    from cadtroly.design.asbuilt import (
        NhaHT,
        TangHT,
        cau_hoi_hien_trang,
        dung_hien_trang,
        xep_hanh_lang_giua,
    )
    t1 = xep_hanh_lang_giua(
        trai=[{"ten": "ĐỂ XE", "rong": 3.5, "sau": 6.0, "loai": "de_xe", "cua": False}],
        phai=[{"ten": "P101", "rong": 3.0, "sau": 4.0}], corridor=1.2)
    t2 = xep_hanh_lang_giua(
        trai=[{"ten": "P201", "rong": 3.5, "sau": 4.0}],
        phai=[{"ten": "P202", "rong": 3.0, "sau": 4.0, "chac_chan": False}], corridor=1.2)
    nha = NhaHT(tang=[TangHT("Tầng 1 (trệt)", t1), TangHT("Tầng 2", t2)], cao_tang_m=3.3)
    lay = dung_hien_trang(nha)
    assert lay.che_do == "hien_trang"
    assert lay.dien_tich["tong_so_phong"] == 3            # P101 + P201 + P202 (ĐỂ XE không tính)
    assert lay.canh_bao and "chưa xác nhận" in lay.canh_bao[0]
    hoi = cau_hoi_hien_trang(nha)
    assert len(hoi) == 1 and "P202" in hoi[0]["cau_hoi"]   # chỉ phòng chac_chan=False
    out = draw_dxf(lay, tmp_path / "ht.dxf")
    assert Path(out).exists()


def test_export_cost_excel(tmp_path):
    lay = compute_layout(HouseSpec(rong_lo_m=6, sau_lo_m=16, so_tang=4, dien_tich_thang_may_m2=2.56))
    res = estimate_cost(lay, suat_dau_tu_dong_m2=7_000_000, don_gia_thang_may_dong=350_000_000,
                        pccc_dong_m2=250_000)
    p = export_cost(lay, res, tmp_path / "chi-phi.xlsx")
    assert p.exists()
    wb = load_workbook(p)
    assert wb.sheetnames == ["Chi phi", "Thong so", "Kiem soat"]
    vals = [v for row in wb["Chi phi"].iter_rows(values_only=True) for v in row]
    assert "TỔNG CỘNG" in vals and res["tong_cong_dong"] in vals
    # căn cứ pháp lý có trong sheet kiểm soát
    assert any("38/2026" in str(v) for row in wb["Kiem soat"].iter_rows(values_only=True) for v in row if v)
