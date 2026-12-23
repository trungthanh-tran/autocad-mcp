"""Thiết kế lại nhà đã có (cải tạo): đo vách, chi phí A/B/C, hoàn vốn, xếp hạng, can_hoi, tool design_nha."""
import json
from pathlib import Path

import pytest

from cadtroly.design import (
    de_xuat_cai_tao,
    do_dai_vach_trong_m,
    export_cai_tao_report,
    hoan_von,
)
from cadtroly.design.asbuilt import NhaHT, TangHT, dung_hien_trang, xep_hanh_lang_giua


def _tang_dict(ten="Tầng"):
    """Một tầng hiện trạng 3 phòng + 2 phòng + thang, hành lang giữa 1.2 m (dạng dict cho tool)."""
    ps = xep_hanh_lang_giua(
        trai=[{"ten": f"P{i}", "rong": 3.5, "sau": 4.0} for i in (1, 2, 3)],
        phai=[{"ten": "P4", "rong": 3.4, "sau": 4.0}, {"ten": "P5", "rong": 3.4, "sau": 4.0},
              {"ten": "THANG", "rong": 3.4, "sau": 4.0, "loai": "thang", "cua": False}],
        corridor=1.2)
    return {"ten": ten, "phong": [{"ten": p.ten, "x": p.x, "y": p.y, "rong": p.rong, "sau": p.sau,
                                   "loai": p.loai, "cua": p.cua} for p in ps]}, ps


def _hien_trang(so_tang=3):
    tangs = [TangHT(f"Tầng {i + 1}", _tang_dict()[1]) for i in range(so_tang)]
    return dung_hien_trang(NhaHT(tang=tangs, cao_tang_m=3.3))


def test_hoan_von_cong_thuc():
    # 10 phòng × (3tr − 0.5tr) = 25tr/tháng; vốn 500tr; thi công 2 tháng → 2 + 20 = 22 tháng
    hv = hoan_von(500_000_000, 10, 3_000_000, 500_000, 2.0, 10)
    assert hv["doanh_thu_rong_thang"] == 25_000_000
    assert hv["hoan_von_thang"] == 22.0
    assert hv["loi_nhuan"] == 25_000_000 * (120 - 2) - 500_000_000
    assert hoan_von(1, 10, None, None, 1, 10)["hoan_von_thang"] is None     # không có giá thuê → không bịa


def test_do_dai_vach_trong():
    ht = _hien_trang(1)
    L = do_dai_vach_trong_m(ht)
    # vách trong 1 tầng: 2 vách dọc hành lang (12.4 m mỗi bên… trừ tường bao) + vách ngang giữa các phòng
    assert 25 < L < 50, L
    assert do_dai_vach_trong_m(_hien_trang(3)) == pytest.approx(3 * L, rel=1e-6)


def test_khong_xep_hang_khi_thieu_gia_thue():
    kq = de_xuat_cai_tao(_hien_trang())
    assert [p.ma for p in kq["phuong_an"]] == ["A", "B", "C"]
    assert kq["khuyen_nghi"] is None
    assert all(p.hoan_von_thang is None for p in kq["phuong_an"])
    ma = {h["ma"] for h in kq["can_hoi"]}
    assert {"gia_thue", "tuong_chiu_luc", "loi_thoat_hien_trang"} <= ma
    # chi phí có số và tin cậy B (đơn giá THAM KHẢO)
    a, b, c = kq["phuong_an"]
    assert 0 < a.tong_dau_tu < b.tong_dau_tu < c.tong_dau_tu
    assert {a.tin_cay, b.tin_cay, c.tin_cay} == {"B"}


def test_xep_hang_hoan_von_va_tang_them():
    kq = de_xuat_cai_tao(_hien_trang(), gia_thue_phong_thang={"A": 3_000_000, "B": 4_500_000, "C": 4_500_000})
    ds = {p.ma: p for p in kq["phuong_an"]}
    nhanh = min(kq["phuong_an"], key=lambda p: p.hoan_von_thang)
    assert kq["khuyen_nghi"] == nhanh.ma
    assert ds["A"].hoan_von_tang_them_thang is None
    for m in ("B", "C"):
        p = ds[m]
        if p.doanh_thu_thang > ds["A"].doanh_thu_thang:
            assert p.hoan_von_tang_them_thang is not None and p.hoan_von_tang_them_thang > p.thi_cong_thang
    # giá thuê riêng theo phương án → không hỏi lại 'gia_thue_theo_phuong_an'
    assert "gia_thue_theo_phuong_an" not in {h["ma"] for h in kq["can_hoi"]}


def test_don_gia_nguoi_dung_tin_cay_A():
    don_gia = {k: 1 for k in ("pha_do_vach_m2", "xay_vach_m2", "wc_tron_goi", "dien_nuoc_m2", "hoan_thien_m2",
                              "sua_nho_m2", "thang_ngoai_moi_tang", "pha_do_toan_bo_m2")}
    kq = de_xuat_cai_tao(_hien_trang(), phuong_an="AB", don_gia_cai_tao=don_gia, pccc_dong_m2=1,
                         gia_thue_phong_thang=3_000_000)
    assert [p.ma for p in kq["phuong_an"]] == ["A", "B"]
    assert all(p.tin_cay == "A" for p in kq["phuong_an"])
    assert "don_gia_cai_tao" not in {h["ma"] for h in kq["can_hoi"]}
    with pytest.raises(ValueError):
        de_xuat_cai_tao(_hien_trang(), don_gia_cai_tao={"khong_co": 1})


def test_export_cai_tao_report(tmp_path):
    ht = _hien_trang()
    kq = de_xuat_cai_tao(ht, gia_thue_phong_thang=3_500_000)
    html_path, anh = export_cai_tao_report(ht, kq, tmp_path / "cai-tao.html")
    s = Path(html_path).read_text(encoding="utf-8")
    assert "SƠ PHÁC" in s and "hoàn vốn" in s.lower()
    assert all(Path(v).exists() for v in anh.values() if v)


def _data(r):
    return r.data if getattr(r, "data", None) is not None else json.loads(r.content[0].text)


@pytest.mark.asyncio
async def test_mcp_design_nha(kho_dir, monkeypatch, tmp_path):
    monkeypatch.setenv("TOOL_PROFILE", "full")
    monkeypatch.setenv("TOOL_PACKS", "all")
    from fastmcp import Client
    from cadtroly.mcp.server import build_server
    async with Client(build_server()) as c:
        assert "design_nha" in [t.name for t in await c.list_tools()]
        r = _data(await c.call_tool("design_nha", {
            "che_do": "moi", "rong_lo_m": 6, "sau_lo_m": 16, "so_tang": 4,
            "gia_thue_phong_thang": 4_000_000, "out": str(tmp_path / "moi.html")}))
        assert Path(r["tai_lieu_html"]).exists() and r["hoan_von_thang"] > r["thi_cong_thang"]
        assert r["thi_cong_tin_cay"] == "B" and "thoi_gian_thi_cong" in {h["ma"] for h in r["can_hoi"]}
        tang = [_tang_dict(f"Tầng {i}")[0] for i in (1, 2, 3)]
        r = _data(await c.call_tool("design_nha", {
            "che_do": "cai_tao", "tang": tang, "gia_thue_phong_thang": 3_500_000,
            "out": str(tmp_path / "ct.html")}))
        assert [p["ma"] for p in r["phuong_an"]] == ["A", "B", "C"]
        assert r["khuyen_nghi"] in {"A", "B", "C"}
        assert Path(r["tai_lieu_html"]).exists() and {"HT", "B", "C"} <= set(r["ban_ve_dxf"])
        with pytest.raises(Exception):
            await c.call_tool("design_nha", {"che_do": "cai_tao", "tang": tang, "tuy_chon": {"bua": 1}})
        with pytest.raises(Exception):
            await c.call_tool("design_nha", {"che_do": "xyz"})
