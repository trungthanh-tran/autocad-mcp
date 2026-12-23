"""THIẾT KẾ LẠI (cải tạo) nhà hiện trạng — so sánh phương án theo THỜI GIAN HOÀN VỐN.

Đầu vào: Layout hiện trạng (asbuilt.dung_hien_trang). Sinh tối đa 3 phương án trên cùng ngôi nhà:

  A  Giữ nguyên bố trí + bổ sung bắt buộc: thang thoát hiểm ngoài nhà (nếu chưa đủ 2 lối thoát),
     PCCC, sửa chữa nhẹ. Chi phí thấp, số phòng giữ nguyên.
  B  Chia lại phòng trong khung cũ: giữ tường bao, sàn, lõi thang; bố trí mới = compute_layout trên
     đúng khung nhà. Tính phá vách cũ / xây vách mới theo CHIỀU DÀI VÁCH ĐO TRÊN MẶT BẰNG, WC, điện
     nước, hoàn thiện, thang ngoài, PCCC.
  C  Phá dỡ, xây mới trên cùng thửa: phá dỡ toàn bộ + chi phí xây mới (estimate_cost) + thang ngoài.

Chỉ số (khi có giá thuê — KHÔNG đoán giá thuê):
  doanh thu ròng/tháng  R = số phòng × (giá thuê − chi phí vận hành/phòng)
  hoàn vốn (tháng, tính từ khởi công) = tháng thi công + tổng đầu tư / R
  hoàn vốn phần đầu tư THÊM so với A = t_X + (I_X − I_A + R_A·(t_X − t_A)) / (R_X − R_A)
  lợi nhuận sau N năm = R × (12N − tháng thi công) − tổng đầu tư
Xếp hạng theo hoàn vốn (nhanh nhất trước); nếu phương án lãi nhiều nhất sau N năm khác, ghi rõ.

Mọi đơn giá từ bảng tham khảo → tin cậy "B" + can_hoi xin giá thực; tường chịu lực, vị trí thang,
xin phép xây lại → can_hoi. Toàn bộ là SƠ PHÁC để so sánh phương án, không phải dự toán.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import rates
from .house import CostRow, HouseSpec, Layout, compute_layout, estimate_cost

TEN_PHUONG_AN = {
    "A": "Giữ nguyên + bổ sung bắt buộc",
    "B": "Chia lại phòng trong khung cũ",
    "C": "Phá dỡ, xây mới",
}


@dataclass
class PhuongAn:
    ma: str
    ten: str
    mo_ta: str
    layout: Layout
    rows: list[CostRow]
    so_phong: int
    thi_cong_thang: float
    gia_dinh: list[str] = field(default_factory=list)
    tong_dau_tu: int = 0
    doanh_thu_thang: int | None = None
    hoan_von_thang: float | None = None
    hoan_von_tang_them_thang: float | None = None   # so với A
    loi_nhuan: int | None = None
    gia_thue_phong_thang: float | None = None

    @property
    def tin_cay(self) -> str:
        return "A" if all(r.tin_cay == "A" for r in self.rows if r.thanh_tien) else "B"

    def to_dict(self) -> dict:
        return {
            "ma": self.ma, "ten": self.ten, "mo_ta": self.mo_ta,
            "so_phong": self.so_phong, "thi_cong_thang": self.thi_cong_thang,
            "tong_dau_tu_dong": self.tong_dau_tu, "tin_cay": self.tin_cay,
            "gia_thue_phong_thang": self.gia_thue_phong_thang,
            "doanh_thu_rong_thang_dong": self.doanh_thu_thang,
            "hoan_von_thang": self.hoan_von_thang,
            "hoan_von_phan_dau_tu_them_so_voi_A_thang": self.hoan_von_tang_them_thang,
            "loi_nhuan_sau_N_nam_dong": self.loi_nhuan,
            "gia_dinh": self.gia_dinh,
            "chi_phi": [{"hang_muc": r.hang_muc, "khoi_luong": r.khoi_luong, "don_vi": r.don_vi,
                         "don_gia": r.don_gia, "thanh_tien": r.thanh_tien, "tin_cay": r.tin_cay,
                         "nguon": r.nguon, "ghi_chu": r.ghi_chu} for r in self.rows],
            "dien_tich": self.layout.dien_tich,
        }


# ----------------------------------------------------------------------------- đo trên mặt bằng

def _gop(iv: list[tuple[float, float]]) -> float:
    """Tổng chiều dài các đoạn trên cùng một đường, gộp phần chồng lấn."""
    iv = sorted((min(a, b), max(a, b)) for a, b in iv)
    tong, (cs, ce) = 0.0, iv[0]
    for s, e in iv[1:]:
        if s <= ce + 1e-6:
            ce = max(ce, e)
        else:
            tong += ce - cs
            cs, ce = s, e
    return tong + ce - cs


def _cum(d: dict[float, list], tol: float) -> list[list]:
    """Gộp các đường song song cách nhau ≤ tol (hai mép một bức tường) thành một."""
    out: list[tuple[float, list]] = []
    for k in sorted(d):
        if out and k - out[-1][0] <= tol:
            out[-1] = (out[-1][0], out[-1][1] + d[k])
        else:
            out.append((k, list(d[k])))
    return [(k, iv) for k, iv in out]


def do_dai_vach_trong_m(layout: Layout) -> float:
    """Tổng chiều dài vách ngăn TRONG nhà (m, mọi tầng), đo từ cạnh các phòng trên mặt bằng.

    Gộp cạnh trùng/chồng nhau và hai mép của cùng một bức tường (cách nhau ≤ bề dày tường);
    bỏ các cạnh nằm trên tường bao. Là ƯỚC TÍNH theo bản vẽ sơ phác.
    """
    tol = layout.spec.tuong_day_m + 0.02
    tong = 0.0
    for fl in layout.floors:
        ngoai = next((r for r in fl.rects if r.loai == "tuong_ngoai"), None)
        H: dict[float, list] = {}
        V: dict[float, list] = {}
        for r in fl.rects:
            if r.loai == "tuong_ngoai":
                continue
            x0, y0, x1, y1 = r.x, r.y, r.x + r.w, r.y + r.h
            for y in (y0, y1):
                H.setdefault(round(y, 3), []).append((x0, x1))
            for x in (x0, x1):
                V.setdefault(round(x, 3), []).append((y0, y1))
        bien_h = (ngoai.y, ngoai.y + ngoai.h) if ngoai else ()
        bien_v = (ngoai.x, ngoai.x + ngoai.w) if ngoai else ()
        for k, iv in _cum(H, tol):
            if not any(abs(k - b) <= tol for b in bien_h):
                tong += _gop(iv)
        for k, iv in _cum(V, tol):
            if not any(abs(k - b) <= tol for b in bien_v):
                tong += _gop(iv)
    return round(tong, 2)


def _dem(layout: Layout, loai: str, *, moi_tang_max: bool = False) -> int:
    so = [sum(1 for r in fl.rects if r.loai == loai) for fl in layout.floors]
    return (max(so) if so else 0) if moi_tang_max else sum(so)


def _dien_tich_thang_may(layout: Layout) -> float | None:
    for fl in layout.floors:
        for r in fl.rects:
            if r.loai == "thang_may":
                return round(r.w * r.h, 2)
    return None


# ----------------------------------------------------------------------------- chi phí

def _gia(key: str, don_gia: dict | None) -> tuple[float, str, str]:
    if don_gia and key in don_gia and don_gia[key] is not None:
        return float(don_gia[key]), "A", "đơn giá người dùng nhập"
    return float(rates.CAI_TAO_DONG[key]), "B", "đơn giá cải tạo THAM KHẢO"


def _dong(key: str, kl: float, dv: str, don_gia: dict | None, ghi_chu: str = "") -> CostRow:
    dg, tc, src = _gia(key, don_gia)
    return CostRow(rates.CAI_TAO_TEN[key], round(kl, 2), dv, dg, round(kl * dg), tc, src, ghi_chu)


def _pccc(gfa: float, pccc_dong_m2: float | None, ghi_chu: str) -> CostRow:
    if pccc_dong_m2 is not None:
        dg, tc, src = pccc_dong_m2, "A", "đơn giá người dùng nhập"
    else:
        dg, tc, src = rates.PCCC_DONG_M2, "B", "adder PCCC THAM KHẢO trên m² sàn"
    return CostRow("Hệ thống PCCC", round(gfa, 2), "m²", dg, round(gfa * dg), tc, src, ghi_chu)


def _thang_ngoai(so_tang: int, don_gia: dict | None) -> CostRow | None:
    n = max(0, so_tang - 1)
    if n == 0:
        return None
    return _dong("thang_ngoai_moi_tang", n, "tầng", don_gia,
                 "lối thoát nạn thứ 2 bám ngoài nhà, phục vụ các tầng trên tầng 1 (vị trí sơ phác)")


# ----------------------------------------------------------------------------- chỉ số

def hoan_von(dau_tu: float, so_phong: int, gia_thue_phong_thang: float | None,
             chi_phi_van_hanh_phong_thang: float | None, thi_cong_thang: float,
             so_nam: int) -> dict:
    """Doanh thu ròng/tháng, hoàn vốn (tháng, từ khởi công), lợi nhuận sau N năm. None nếu thiếu giá thuê."""
    if gia_thue_phong_thang is None:
        return {"doanh_thu_rong_thang": None, "hoan_von_thang": None, "loi_nhuan": None}
    r = so_phong * (float(gia_thue_phong_thang) - float(chi_phi_van_hanh_phong_thang or 0))
    return {
        "doanh_thu_rong_thang": round(r),
        "hoan_von_thang": round(thi_cong_thang + dau_tu / r, 1) if r > 0 else None,
        "loi_nhuan": round(r * max(0.0, 12 * so_nam - thi_cong_thang) - dau_tu),
    }


# ----------------------------------------------------------------------------- phương án

def _phuong_an_a(ht: Layout, don_gia, pccc_dong_m2, co_2_loi_thoat: bool, t: float) -> PhuongAn:
    gfa = ht.dien_tich["dien_tich_san_xd_m2"]
    rows: list[CostRow] = []
    gd = ["Giữ nguyên toàn bộ bố trí phòng hiện trạng."]
    if not co_2_loi_thoat:
        r = _thang_ngoai(ht.spec.so_tang, don_gia)
        if r:
            rows.append(r)
        gd.append("Hiện trạng chưa đủ 2 lối thoát nạn → bổ sung thang thoát hiểm ngoài nhà.")
    rows.append(_pccc(gfa, pccc_dong_m2, "bổ sung/hoàn thiện theo hiện trạng (chưa khảo sát thiết bị có sẵn)"))
    rows.append(_dong("sua_nho_m2", gfa, "m²", don_gia, "sơn lại, sửa chữa nhẹ toàn bộ sàn"))
    return PhuongAn("A", TEN_PHUONG_AN["A"],
                    "Không đập phá; chỉ làm phần bắt buộc để vận hành an toàn (PCCC, lối thoát) và sửa nhẹ.",
                    ht, rows, ht.dien_tich["tong_so_phong"], t, gd)


def _phuong_an_b(ht: Layout, don_gia, pccc_dong_m2, so_wc_giu_lai, t: float, *,
                 loai_phong, rong_hanh_lang_m, de_xe_tang_1) -> PhuongAn:
    spec = HouseSpec(rong_lo_m=ht.W, sau_lo_m=ht.D, so_tang=ht.spec.so_tang,
                     dien_tich_thang_may_m2=_dien_tich_thang_may(ht), loai_phong=loai_phong,
                     xac_nhan_khoang_lui=True, xac_nhan_pccc=True, rong_hanh_lang_m=rong_hanh_lang_m,
                     tuong_day_m=ht.spec.tuong_day_m, cao_tang_m=ht.spec.cao_tang_m, de_xe_tang_1=de_xe_tang_1)
    lay = compute_layout(spec, tat_ca_tang=True)
    h = ht.spec.cao_tang_m
    l_cu = do_dai_vach_trong_m(ht)
    l_moi = do_dai_vach_trong_m(lay)
    wc_moi = _dem(lay, "wc")
    giu = min(int(so_wc_giu_lai or 0), wc_moi)
    gfa = lay.dien_tich["dien_tich_san_xd_m2"]
    rows = [
        _dong("pha_do_vach_m2", l_cu * h, "m²", don_gia,
              f"vách trong hiện trạng ≈ {l_cu:g} m dài × cao tầng {h:g} m (đo trên mặt bằng)"),
        _dong("xay_vach_m2", l_moi * h, "m²", don_gia,
              f"vách trong phương án mới ≈ {l_moi:g} m dài × cao tầng {h:g} m (đo trên mặt bằng)"),
    ]
    if wc_moi - giu > 0:
        rows.append(_dong("wc_tron_goi", wc_moi - giu, "bộ", don_gia,
                          f"{wc_moi} WC theo phương án mới, giữ lại {giu} WC hiện có"))
    rows.append(_dong("dien_nuoc_m2", gfa, "m²", don_gia))
    rows.append(_dong("hoan_thien_m2", gfa, "m²", don_gia))
    if _dem(lay, "thang", moi_tang_max=True) < 2:
        r = _thang_ngoai(spec.so_tang, don_gia)
        if r:
            rows.append(r)
    rows.append(_pccc(gfa, pccc_dong_m2, "hệ thống PCCC theo bố trí mới"))
    gd = [
        "Giữ tường bao, sàn, cột; TOÀN BỘ vách trong coi là vách ngăn KHÔNG chịu lực (chờ kỹ sư xác nhận).",
        f"Lõi thang đặt theo bố trí mới ({lay.kieu_bo_tri}); nếu khác vị trí thang hiện trạng → đụng kết cấu sàn.",
        f"Giữ lại {giu} WC hiện có (mặc định 0 = làm mới toàn bộ, an toàn về chi phí).",
        "Tầng 1 " + ("dành chỗ để xe" if de_xe_tang_1 else "bố trí phòng, không để xe") + " (giữ công năng như hiện trạng).",
    ]
    if _dien_tich_thang_may(ht):
        gd.append("Giữ thang máy hiện có, không tính chi phí thang máy mới.")
    return PhuongAn("B", TEN_PHUONG_AN["B"],
                    "Giữ khung nhà, đập–dựng lại vách ngăn để bố trí lại phòng tối ưu hơn.",
                    lay, rows, lay.dien_tich["tong_so_phong"], t, gd)


def _phuong_an_c(ht: Layout, don_gia, pccc_dong_m2, t: float, *, loai_phong, rong_hanh_lang_m,
                 de_xe_tang_1, so_tang_moi, rong_lo_m, sau_lo_m, dien_tich_thang_may_m2,
                 suat_dau_tu_dong_m2, muc_hoan_thien, don_gia_thang_may_dong) -> tuple[PhuongAn, list]:
    spec = HouseSpec(rong_lo_m=rong_lo_m or ht.W, sau_lo_m=sau_lo_m or ht.D,
                     so_tang=int(so_tang_moi or ht.spec.so_tang),
                     dien_tich_thang_may_m2=dien_tich_thang_may_m2, loai_phong=loai_phong,
                     xac_nhan_khoang_lui=True, xac_nhan_pccc=True, rong_hanh_lang_m=rong_hanh_lang_m,
                     tuong_day_m=ht.spec.tuong_day_m, cao_tang_m=ht.spec.cao_tang_m, de_xe_tang_1=de_xe_tang_1)
    lay = compute_layout(spec, tat_ca_tang=True)
    cost = estimate_cost(lay, muc_hoan_thien=muc_hoan_thien, suat_dau_tu_dong_m2=suat_dau_tu_dong_m2,
                         don_gia_thang_may_dong=don_gia_thang_may_dong, pccc_dong_m2=pccc_dong_m2)
    gfa_cu = ht.dien_tich["dien_tich_san_xd_m2"]
    rows = [_dong("pha_do_toan_bo_m2", gfa_cu, "m²", don_gia, f"sàn hiện trạng {gfa_cu:g} m²")]
    rows += [r for r in cost["rows"] if r.thanh_tien]
    r = _thang_ngoai(spec.so_tang, don_gia)
    if r and _dem(lay, "thang", moi_tang_max=True) < 2:
        rows.append(r)
    gd = [
        f"Xây mới {spec.so_tang} tầng trên thửa {spec.rong_lo_m:g}×{spec.sau_lo_m:g} m "
        "(cần xin phép xây dựng lại; số tầng theo quy hoạch hiện hành).",
        "Chi phí xây mới theo suất đầu tư (cùng cách tính nhánh 'thiết kế mới').",
        "Tầng 1 " + ("dành chỗ để xe" if de_xe_tang_1 else "bố trí phòng, không để xe") + " (giữ công năng như hiện trạng).",
    ]
    if not dien_tich_thang_may_m2:
        gd.append("Không có thang máy (chưa khai diện tích hố thang).")
    return (PhuongAn("C", TEN_PHUONG_AN["C"],
                     "Phá dỡ toàn bộ, xây lại theo bố trí tối ưu như nhà mới.",
                     lay, rows, lay.dien_tich["tong_so_phong"], t, gd), cost["can_hoi"])


def _gia_thue(gt, ma: str) -> float | None:
    """Giá thuê áp cho phương án: một số chung, hoặc dict theo phương án {'A':..,'B':..,'C':..}."""
    if isinstance(gt, dict):
        v = gt.get(ma, gt.get(ma.lower()))
        return float(v) if v is not None else None
    return float(gt) if gt is not None else None


def _co_de_xe_tang_1(ht: Layout) -> bool:
    return bool(ht.floors) and any(r.loai == "de_xe" for r in ht.floors[0].rects)


def de_xuat_cai_tao(
    hien_trang: Layout, *,
    gia_thue_phong_thang: float | dict | None = None,
    chi_phi_van_hanh_phong_thang: float | None = None,
    so_nam_so_sanh: int = 10,
    phuong_an: str = "ABC",
    don_gia_cai_tao: dict | None = None,
    thoi_gian_thi_cong_thang: dict | None = None,
    pccc_dong_m2: float | None = None,
    so_wc_giu_lai: int | None = None,
    xac_nhan_tuong_ngan: bool = False,
    hien_trang_co_2_loi_thoat: bool | None = None,
    loai_phong: str = "phong_tro",
    rong_hanh_lang_m: float = 1.2,
    de_xe_tang_1: bool | None = None,
    so_tang_moi: int | None = None,
    rong_lo_m: float | None = None,
    sau_lo_m: float | None = None,
    dien_tich_thang_may_m2: float | None = None,
    suat_dau_tu_dong_m2: float | None = None,
    muc_hoan_thien: str = "trung_binh",
    don_gia_thang_may_dong: float | None = None,
) -> dict:
    """Sinh + so sánh phương án cải tạo, xếp theo hoàn vốn. Xem docstring module."""
    chon = [m for m in "ABC" if m in (phuong_an or "ABC").upper()]
    if not chon:
        raise ValueError("phuong_an phải chứa ít nhất một trong A, B, C.")
    if so_nam_so_sanh <= 0:
        raise ValueError("so_nam_so_sanh phải > 0.")
    tg = dict(rates.THOI_GIAN_THI_CONG_THANG)
    tg.update({k.upper(): float(v) for k, v in (thoi_gian_thi_cong_thang or {}).items()})
    sai_khoa = sorted(set(don_gia_cai_tao or {}) - set(rates.CAI_TAO_DONG))
    if sai_khoa:
        raise ValueError(f"Khoá đơn giá cải tạo không có: {sai_khoa}. Dùng: {sorted(rates.CAI_TAO_DONG)}")

    so_thang_ht = _dem(hien_trang, "thang", moi_tang_max=True)
    co_2 = hien_trang_co_2_loi_thoat if hien_trang_co_2_loi_thoat is not None else so_thang_ht >= 2
    if de_xe_tang_1 is None:                      # giữ công năng tầng 1 như hiện trạng
        de_xe_tang_1 = _co_de_xe_tang_1(hien_trang)

    ds: list[PhuongAn] = []
    bo_qua: dict[str, str] = {}
    hoi_c: list[dict] = []
    if "A" in chon:
        ds.append(_phuong_an_a(hien_trang, don_gia_cai_tao, pccc_dong_m2, co_2, tg["A"]))
    if "B" in chon:
        try:
            ds.append(_phuong_an_b(hien_trang, don_gia_cai_tao, pccc_dong_m2, so_wc_giu_lai, tg["B"],
                                   loai_phong=loai_phong, rong_hanh_lang_m=rong_hanh_lang_m,
                                   de_xe_tang_1=de_xe_tang_1))
        except ValueError as exc:
            bo_qua["B"] = f"Không bố trí lại được trong khung hiện có: {exc}"
    if "C" in chon:
        try:
            pa_c, hoi_c = _phuong_an_c(
                hien_trang, don_gia_cai_tao, pccc_dong_m2, tg["C"], loai_phong=loai_phong,
                rong_hanh_lang_m=rong_hanh_lang_m, de_xe_tang_1=de_xe_tang_1, so_tang_moi=so_tang_moi,
                rong_lo_m=rong_lo_m, sau_lo_m=sau_lo_m, dien_tich_thang_may_m2=dien_tich_thang_may_m2,
                suat_dau_tu_dong_m2=suat_dau_tu_dong_m2, muc_hoan_thien=muc_hoan_thien,
                don_gia_thang_may_dong=don_gia_thang_may_dong)
            ds.append(pa_c)
        except ValueError as exc:
            bo_qua["C"] = f"Không lập được phương án xây mới: {exc}"

    for pa in ds:
        pa.tong_dau_tu = round(sum(r.thanh_tien or 0 for r in pa.rows))
        hv = hoan_von(pa.tong_dau_tu, pa.so_phong, _gia_thue(gia_thue_phong_thang, pa.ma),
                      chi_phi_van_hanh_phong_thang, pa.thi_cong_thang, so_nam_so_sanh)
        pa.gia_thue_phong_thang = _gia_thue(gia_thue_phong_thang, pa.ma)
        pa.doanh_thu_thang, pa.hoan_von_thang, pa.loi_nhuan = (
            hv["doanh_thu_rong_thang"], hv["hoan_von_thang"], hv["loi_nhuan"])
    a = next((p for p in ds if p.ma == "A"), None)
    if a and a.doanh_thu_thang is not None:
        for pa in ds:
            if pa.ma != "A" and pa.doanh_thu_thang is not None and pa.doanh_thu_thang > a.doanh_thu_thang:
                tang = (pa.tong_dau_tu - a.tong_dau_tu
                        + a.doanh_thu_thang * (pa.thi_cong_thang - a.thi_cong_thang))
                pa.hoan_von_tang_them_thang = round(
                    pa.thi_cong_thang + max(0.0, tang) / (pa.doanh_thu_thang - a.doanh_thu_thang), 1)

    # khuyến nghị theo hoàn vốn (người dùng chọn tiêu chí này)
    khuyen_nghi, ly_do = None, ""
    co_hv = [p for p in ds if p.hoan_von_thang is not None]
    if co_hv:
        tot = min(co_hv, key=lambda p: p.hoan_von_thang)
        khuyen_nghi = tot.ma
        ly_do = (f"Phương án {tot.ma} ({tot.ten}) hoàn vốn nhanh nhất: ~{tot.hoan_von_thang:g} tháng "
                 f"tính từ khởi công.")
        lai = max(co_hv, key=lambda p: p.loi_nhuan or 0)
        if lai.ma != tot.ma:
            ly_do += (f" Lưu ý: sau {so_nam_so_sanh} năm, phương án {lai.ma} ({lai.ten}) lãi nhiều hơn "
                      f"({lai.loi_nhuan:,} đ so với {tot.loi_nhuan:,} đ) — hoàn vốn nhanh nhất chưa chắc "
                      "là lãi nhiều nhất.".replace(",", "."))
    else:
        ly_do = "Chưa có giá thuê/phòng nên chưa tính hoàn vốn và chưa xếp hạng — xem can_hoi."
    thieu_gt = [p.ma for p in ds if p.gia_thue_phong_thang is None]
    if co_hv and thieu_gt:
        ly_do += f" Phương án {', '.join(thieu_gt)} chưa có giá thuê nên chưa được xếp hạng."

    hoi = _cau_hoi(ds, gia_thue_phong_thang, don_gia_cai_tao, thoi_gian_thi_cong_thang, pccc_dong_m2,
                   so_wc_giu_lai, xac_nhan_tuong_ngan, hien_trang_co_2_loi_thoat, co_2, so_tang_moi, hoi_c)
    return {
        "phuong_an": ds,
        "bo_qua": bo_qua,
        "khuyen_nghi": khuyen_nghi,
        "ly_do": ly_do,
        "so_nam_so_sanh": so_nam_so_sanh,
        "can_hoi": hoi,
        "ghi_chu": rates.GHI_CHU_CAI_TAO + " " + rates.GHI_CHU_THAM_KHAO,
    }


def _cau_hoi(ds, gia_thue, don_gia, thoi_gian, pccc, so_wc_giu_lai, xn_tuong, co_2_khai, co_2,
             so_tang_moi, hoi_c) -> list[dict]:
    ma_co = {p.ma for p in ds}
    hoi: list[dict] = []
    thieu = [p.ma for p in ds if p.gia_thue_phong_thang is None]
    if thieu:
        hoi.append({"ma": "gia_thue",
                    "cau_hoi": f"Giá thuê 1 phòng/tháng (đồng) cho phương án {', '.join(thieu)} là bao nhiêu? Cần để tính "
                               "hoàn vốn và xếp hạng. Nhập một số chung, hoặc theo phương án {'A':..,'B':..,'C':..}; "
                               "có thể thêm chi phí vận hành/phòng/tháng (điện nước chung, quản lý).",
                    "tham_so": "gia_thue_phong_thang, chi_phi_van_hanh_phong_thang"})
    elif not isinstance(gia_thue, dict) and ma_co & {"B", "C"}:
        hoi.append({"ma": "gia_thue_theo_phuong_an",
                    "cau_hoi": "Đang dùng CÙNG một giá thuê cho mọi phương án. Phòng phương án B/C có WC riêng và diện tích "
                               "khác hiện trạng nên thường thuê được giá khác — nhập giá thuê riêng từng phương án?",
                    "tham_so": "gia_thue_phong_thang={'A':..,'B':..,'C':..}"})
    dung_b = sorted({k for p in ds for r in p.rows if r.tin_cay == "B"
                     for k, ten in rates.CAI_TAO_TEN.items() if ten == r.hang_muc})
    if dung_b:
        ds_gia = "; ".join(f"{k}={rates.CAI_TAO_DONG[k]:,}".replace(",", ".") for k in dung_b)
        hoi.append({"ma": "don_gia_cai_tao",
                    "cau_hoi": f"Đơn giá cải tạo đang là THAM KHẢO ({ds_gia}). Nhập báo giá thực của nhà thầu?",
                    "tham_so": "don_gia_cai_tao={...}"})
    if not thoi_gian:
        tg = ", ".join(f"{p.ma}: {p.thi_cong_thang:g} tháng" for p in ds)
        hoi.append({"ma": "thoi_gian_thi_cong",
                    "cau_hoi": f"Thời gian thi công (không thu được tiền thuê) đang là THAM KHẢO ({tg}). Xác nhận hoặc sửa?",
                    "tham_so": "thoi_gian_thi_cong_thang={'A':..,'B':..,'C':..}"})
    if pccc is None:
        hoi.append({"ma": "pccc_gia",
                    "cau_hoi": "Chi phí PCCC đang là adder THAM KHẢO trên m² sàn. Nhập đơn giá/khái toán PCCC thực tế?",
                    "tham_so": "pccc_dong_m2"})
    if "A" in ma_co and co_2_khai is None:
        hoi.append({"ma": "loi_thoat_hien_trang",
                    "cau_hoi": ("Bản vẽ hiện trạng " + ("có" if co_2 else "chưa có") + " đủ 2 thang/lối thoát nạn. "
                                "Thực tế nhà đang có mấy lối thoát nạn (kể cả thang ngoài, ban công thoát nạn)?"),
                    "tham_so": "hien_trang_co_2_loi_thoat"})
    if "B" in ma_co:
        if not xn_tuong:
            hoi.append({"ma": "tuong_chiu_luc",
                        "cau_hoi": "Phương án B giả định MỌI vách trong là vách ngăn không chịu lực. Đã có kỹ sư kết cấu "
                                   "xác nhận chưa? Tường nào chịu lực thì không được phá.",
                        "tham_so": "xac_nhan_tuong_ngan=true"})
        hoi.append({"ma": "vi_tri_thang",
                    "cau_hoi": "Phương án B đặt lõi thang theo bố trí mới. Thang hiện trạng nằm ở đâu? Nếu phải di dời thang "
                               "là đụng kết cấu sàn, chi phí và rủi ro tăng mạnh.",
                    "tham_so": "(mô tả vị trí thang hiện trạng)"})
        if so_wc_giu_lai is None:
            hoi.append({"ma": "wc_giu_lai",
                        "cau_hoi": "Giữ lại được bao nhiêu WC hiện có (đúng vị trí ống thoát) cho phương án B? Đang tính làm mới toàn bộ.",
                        "tham_so": "so_wc_giu_lai"})
    if "C" in ma_co:
        if so_tang_moi is None:
            hoi.append({"ma": "so_tang_xay_moi",
                        "cau_hoi": "Phương án C đang xây lại bằng số tầng hiện trạng. Quy hoạch cho phép xây mới tối đa bao nhiêu tầng?",
                        "tham_so": "so_tang_moi"})
        hoi += [h for h in hoi_c if h["ma"] != "pccc_gia"]
    return hoi
