"""Dựng mặt bằng HIỆN TRẠNG (as-built) của một ngôi nhà ĐÃ CÓ, từ bảng phòng + số đo.

Khác hẳn house.py (thiết kế nhà MỚI, tối ưu bố trí): ở đây nhà đã tồn tại, ta chỉ GHÉP LẠI
từ số liệu người dùng cung cấp (đo thực + ước lượng từ ảnh). Mỗi phòng là một hình chữ nhật
toạ độ (x, y, rộng, sâu) trên tầng của nó; module xếp thành Layout để tái dùng phần vẽ
DXF/PNG/mặt cắt/mặt đứng. KHÔNG tự chế kích thước: phòng chưa chắc (chac_chan=False) được đưa
vào can_hoi để người dùng xác nhận. Bản vẽ đóng dấu HIỆN TRẠNG — SƠ PHÁC, chưa đo đạc chính xác.

Luồng dùng: AI đọc ảnh từng phòng + vài mốc người dùng đo → điền toạ độ các phòng → gọi
dung_hien_trang() → vẽ. Đơn vị: mét.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .house import Floor, HouseSpec, Layout, Rect

# loại phòng hợp lệ (ánh xạ sang layer khi vẽ, xem dxf.LAYERS)
LOAI_HOP_LE = {"phong", "wc", "hanh_lang", "thang", "thang_may", "de_xe", "pccc", "tuong_ngoai"}

LUU_Y_HT = ("HIỆN TRẠNG — SƠ PHÁC dựng lại từ ảnh/số đo, CHƯA đo đạc chính xác. Kích thước, vị trí "
            "tường/cửa chỉ gần đúng; muốn chính xác phải đo hiện trường hoặc thuê đo vẽ hiện trạng. "
            "Không dùng thay hồ sơ hoàn công/kiểm định.")


@dataclass
class PhongHT:
    """Một phòng/khoang hiện trạng trên một tầng, toạ độ mét (gốc góc trước-trái tầng)."""
    ten: str
    x: float
    y: float
    rong: float               # kích thước theo phương ngang (trục x)
    sau: float                # kích thước theo phương sâu (trục y)
    loai: str = "phong"
    cua: bool = False         # có vẽ cung cửa ở cạnh trước (y nhỏ)
    chac_chan: bool = True     # False = kích thước mới ước lượng từ ảnh, cần xác nhận → can_hoi

    @property
    def dien_tich(self) -> float:
        return round(self.rong * self.sau, 2)


@dataclass
class TangHT:
    ten: str                  # "Tầng 1 (trệt)", "Tầng 2", ...
    phong: list[PhongHT] = field(default_factory=list)


@dataclass
class NhaHT:
    tang: list[TangHT]
    cao_tang_m: float = 3.3
    tuong_day_m: float = 0.2
    ten: str = "NHÀ HIỆN TRẠNG"
    ghi_chu: str = ""


def _bbox_tang(t: TangHT) -> tuple[float, float, float, float]:
    xs0 = min((p.x for p in t.phong), default=0.0)
    ys0 = min((p.y for p in t.phong), default=0.0)
    xs1 = max((p.x + p.rong for p in t.phong), default=0.0)
    ys1 = max((p.y + p.sau for p in t.phong), default=0.0)
    return xs0, ys0, xs1, ys1


def dung_hien_trang(nha: NhaHT) -> Layout:
    """Ghép bảng phòng hiện trạng thành Layout (che_do='hien_trang') để tái dùng phần vẽ."""
    if not nha.tang:
        raise ValueError("Chưa có tầng nào. Cung cấp ít nhất 1 tầng với danh sách phòng.")

    # khung bao chung (max qua các tầng) để các dim/khung thống nhất
    W = max((_bbox_tang(t)[2] for t in nha.tang), default=0.0)
    D = max((_bbox_tang(t)[3] for t in nha.tang), default=0.0)
    if W <= 0 or D <= 0:
        raise ValueError("Phòng chưa có kích thước/toạ độ hợp lệ (rộng, sâu > 0).")

    floors: list[Floor] = []
    tong_phong = 0
    tong_dt_phong = 0.0
    so_phong_t1 = 0
    so_phong_dh = 0
    for i, t in enumerate(nha.tang):
        rects: list[Rect] = []
        x0, y0, x1, y1 = _bbox_tang(t)
        # tường ngoài = bao của tầng (vẽ nét đôi theo tuong_day_m)
        rects.append(Rect(x0, y0, x1 - x0, y1 - y0, "", "tuong_ngoai"))
        dt_phong = 0.0
        n_phong = 0
        for p in t.phong:
            loai = p.loai if p.loai in LOAI_HOP_LE else "phong"
            cua = (p.x + p.rong / 2, p.y, "N") if p.cua else None
            nhan = p.ten
            if loai == "phong":
                nhan = f"{p.ten}\n{p.dien_tich:g} m²" + ("" if p.chac_chan else " (?)")
                n_phong += 1
                dt_phong += p.dien_tich
            rects.append(Rect(p.x, p.y, p.rong, p.sau, nhan, loai, cua))
        floors.append(Floor(t.ten, rects, n_phong, round(dt_phong, 2)))
        tong_phong += n_phong
        tong_dt_phong += dt_phong
        if i == 0:
            so_phong_t1 = n_phong
        elif i == 1:
            so_phong_dh = n_phong

    so_tang = len(nha.tang)
    footprint = round(W * D, 2)
    # sàn XD hiện trạng = tổng diện tích bao từng tầng (sát thực hơn footprint×số tầng)
    gfa = round(sum((_bbox_tang(t)[2] - _bbox_tang(t)[0]) * (_bbox_tang(t)[3] - _bbox_tang(t)[1])
                    for t in nha.tang), 2)
    spec = HouseSpec(rong_lo_m=round(W, 2), sau_lo_m=round(D, 2), so_tang=so_tang,
                     dien_tich_thang_may_m2=None, loai_phong="phong_tro",
                     cao_tang_m=nha.cao_tang_m, tuong_day_m=nha.tuong_day_m)
    dt = {
        "W_xay_dung_m": round(W, 2), "D_xay_dung_m": round(D, 2),
        "footprint_m2": footprint, "dien_tich_san_xd_m2": gfa,
        "so_phong_tang_1": so_phong_t1,
        "so_phong_tang_dien_hinh": so_phong_dh,
        "tong_so_phong": tong_phong,
        "dien_tich_phong_tb_m2": round(tong_dt_phong / tong_phong, 2) if tong_phong else 0.0,
        "ho_thang_may_canh_m": 0.0, "thang_bo_m": {"rong": 0.0, "sau": 0.0},
    }
    canh_bao = []
    chua_chac = [p.ten for t in nha.tang for p in t.phong if not p.chac_chan]
    if chua_chac:
        canh_bao.append(f"{len(chua_chac)} phòng kích thước mới ước lượng từ ảnh, chưa xác nhận.")
    return Layout(spec, round(W, 2), round(D, 2), 0.0, (0.0, 0.0), floors, canh_bao, dt,
                  kieu_bo_tri="hiện trạng (dựng lại từ ảnh/số đo)", che_do="hien_trang")


def cau_hoi_hien_trang(nha: NhaHT) -> list[dict]:
    """Phòng chưa chắc kích thước → câu hỏi xác nhận (không bịa số)."""
    hoi: list[dict] = []
    for ti, t in enumerate(nha.tang, 1):
        for p in t.phong:
            if not p.chac_chan:
                hoi.append({
                    "ma": f"kt_t{ti}_{_slug(p.ten)}",
                    "cau_hoi": f"[{t.ten}] Phòng '{p.ten}' đang ƯỚC LƯỢNG {p.rong:g}×{p.sau:g} m "
                               f"(≈{p.dien_tich:g} m²) từ ảnh. Đo thực và nhập dài×rộng?",
                    "tham_so": f"tang[{ti - 1}].phong['{p.ten}'].rong/sau",
                })
    return hoi


def xep_hanh_lang_giua(trai: list[dict], phai: list[dict], *, corridor: float = 1.2,
                       tuong: float = 0.2, y0: float = 0.0) -> list[PhongHT]:
    """Tiện ích: xếp 2 dãy phòng dọc hành lang giữa thành PhongHT có toạ độ.

    trai/phai: danh sách phòng theo thứ tự từ trước ra sau, mỗi phòng là dict
    {ten, rong, sau, loai?, cua?, chac_chan?} — 'rong' là bề ngang phòng (vuông góc hành lang),
    'sau' là kích thước dọc hành lang. Trả về danh sách PhongHT (gồm cả ô hành lang).
    """
    def _dong(ds):
        return max((max(p.get("rong", 0) for p in ds), 0.0), default=0.0) if ds else 0.0
    rong_trai = _dong(trai)
    rong_phai = _dong(phai)
    x_corr = rong_trai + tuong
    x_phai0 = x_corr + corridor + tuong
    out: list[PhongHT] = []
    sau_max = 0.0
    for ds, x0 in ((trai, 0.0), (phai, x_phai0)):
        y = y0
        for p in ds:
            out.append(PhongHT(p["ten"], x0, y, p.get("rong", rong_trai), p["sau"],
                               p.get("loai", "phong"), p.get("cua", True), p.get("chac_chan", True)))
            y += p["sau"] + tuong
        sau_max = max(sau_max, y - tuong - y0)
    if sau_max > 0:
        # dãy trái | tường | HÀNH LANG | tường | dãy phải
        out.append(PhongHT("HÀNH LANG", x_corr, y0, corridor, sau_max, "hanh_lang"))
    return out


def _slug(s: str) -> str:
    import re
    import unicodedata
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").replace("đ", "d").replace("Đ", "D")
    return re.sub(r"[^a-zA-Z0-9]+", "-", s).strip("-").lower() or "p"
