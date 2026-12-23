"""Sơ phác mặt bằng nhà ở cho thuê (nhà trọ / căn hộ mini) và ước tính chi phí sơ bộ.

Từ các tham số đầu vào — kích thước thửa đất, số tầng, diện tích hố thang máy tối thiểu,
yêu cầu thoát nạn / PCCC — dựng BỐ TRÍ KHỐI: lõi thang bộ + thang máy + hành lang ở lõi,
các phòng/căn hộ xếp hai bên hành lang (hành lang giữa), mỗi phòng có WC riêng; tầng 1 có
chỗ để xe và phòng kỹ thuật PCCC (nếu khai báo). Xuất ra DXF (vẽ bằng ezdxf, đơn vị mét).

NGUYÊN TẮC (giống phần bóc khối lượng): KHÔNG suy diễn. Thông tin then chốt phụ thuộc quy
hoạch / quy chuẩn (khoảng lùi, yêu cầu thoát nạn & PCCC, kích thước hố thang máy) mà người
dùng chưa xác nhận thì trả về trong ``can_hoi`` — không tự quyết thay. Kết quả là SƠ PHÁC để
nghiên cứu phương án, KHÔNG phải hồ sơ thiết kế: phải do KTS/kỹ sư có chứng chỉ triển khai,
thẩm duyệt PCCC theo QCVN 06:2022/BXD và tuân thủ quy hoạch địa phương.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from . import rates

# Bề rộng phòng mặc định dọc hành lang (m) theo loại — chỉ là điểm khởi đầu, người dùng sửa được.
RONG_PHONG_MAC_DINH = {"phong_tro": 3.6, "can_ho": 5.2}
WC_RONG, WC_SAU = 1.5, 2.0           # kích thước WC trong phòng (m)
HO_THANG_MAY_KHA_THI_M2 = 2.0        # dưới mức này khó đủ cho cabin tải khách thực
BUOC_BAC = 0.17                      # chiều cao bậc thang giả định (m)
BE_RONG_BAC = 0.27                   # bề rộng mặt bậc (m)
LUU_Y = (
    "SƠ PHÁC BỐ TRÍ KHỐI để nghiên cứu phương án — KHÔNG phải hồ sơ thiết kế. "
    "Phải do KTS/kỹ sư có chứng chỉ triển khai, thẩm duyệt PCCC theo QCVN 06:2022/BXD và "
    "tuân thủ quy hoạch, chỉ giới xây dựng của địa phương."
)


@dataclass
class HouseSpec:
    rong_lo_m: float                       # bề rộng thửa đất (mặt tiền)
    sau_lo_m: float                        # chiều sâu thửa đất
    so_tang: int                           # số tầng nổi
    dien_tich_thang_may_m2: float | None = None   # diện tích hố thang máy tối thiểu
    loai_phong: str = "phong_tro"          # phong_tro | can_ho
    lui_truoc_m: float = 0.0               # khoảng lùi theo quy hoạch (mặt tiền)
    lui_sau_m: float = 0.0
    lui_trai_m: float = 0.0
    lui_phai_m: float = 0.0
    xac_nhan_khoang_lui: bool = False
    rong_hanh_lang_m: float = 1.2          # bề rộng hành lang thoát nạn
    rong_ve_thang_m: float = 1.0           # bề rộng một vế thang bộ
    so_thang_thoat_nan: int = 1            # số thang bộ thoát nạn
    dien_tich_phong_ky_thuat_pccc_m2: float = 0.0  # phòng bơm/kỹ thuật PCCC ở tầng 1
    xac_nhan_pccc: bool = False
    rong_phong_m: float = 0.0              # 0 = lấy theo loại phòng
    tuong_day_m: float = 0.2
    cao_tang_m: float = 3.3
    de_xe_tang_1: bool = True

    def rong_phong(self) -> float:
        return self.rong_phong_m or RONG_PHONG_MAC_DINH.get(self.loai_phong, 3.6)


@dataclass
class Rect:
    x: float
    y: float
    w: float
    h: float
    nhan: str = ""
    loai: str = ""   # tuong_ngoai | thang | thang_may | hanh_lang | phong | wc | de_xe | pccc
    cua: tuple | None = None   # (cx, cy, huong) điểm đặt cửa, nếu có

    @property
    def dien_tich(self) -> float:
        return round(self.w * self.h, 2)

    def to_dict(self) -> dict:
        d = {"x": round(self.x, 3), "y": round(self.y, 3), "rong": round(self.w, 3),
             "sau": round(self.h, 3), "nhan": self.nhan, "loai": self.loai, "dien_tich_m2": self.dien_tich}
        return d


@dataclass
class Floor:
    ten: str
    rects: list[Rect] = field(default_factory=list)
    so_phong: int = 0
    dien_tich_phong_m2: float = 0.0


@dataclass
class Layout:
    spec: HouseSpec
    W: float                 # bề rộng xây dựng (sau khi trừ lùi trái/phải)
    D: float                 # chiều sâu xây dựng
    ho_thang_canh_m: float   # cạnh hố thang máy (vuông quy đổi)
    thang_bo: tuple          # (rong_x, sau_y)
    floors: list[Floor] = field(default_factory=list)
    canh_bao: list[str] = field(default_factory=list)
    dien_tich: dict = field(default_factory=dict)
    kieu_bo_tri: str = ""    # "hành lang giữa" | "hành lang một bên"
    che_do: str = "thiet_ke"  # "thiet_ke" (nhà mới) | "hien_trang" (as-built, dựng lại từ ảnh/số đo)


# ----------------------------------------------------------------------------- bố trí

def _thang_bo_kich_thuoc(spec: HouseSpec) -> tuple[float, float]:
    """Kích thước hình chiếu thang bộ 2 vế, 1 chiếu nghỉ (rong_x, sau_y) theo m."""
    so_bac = max(1, math.ceil(spec.cao_tang_m / BUOC_BAC))
    bac_moi_ve = math.ceil(so_bac / 2)
    chieu_dai_ve = max(1, bac_moi_ve - 1) * BE_RONG_BAC
    chieu_nghi = max(spec.rong_ve_thang_m, 1.2)
    sau_y = round(chieu_dai_ve + chieu_nghi, 2)
    rong_x = round(2 * spec.rong_ve_thang_m + 0.1, 2)
    return rong_x, sau_y


def _xep_phong(x0: float, x1: float, y0: float, y1: float, rong_phong: float,
               ben: str, loai_phong: str) -> list[Rect]:
    """Xếp phòng trong dải [x0,x1]×[y0,y1], chia đều theo chiều y. ben='trai'|'phai' để đặt WC/cửa."""
    rects: list[Rect] = []
    sau_phong = x1 - x0      # chiều sâu phòng (phương x), từ hành lang ra tường biên
    L = y1 - y0
    if sau_phong <= 0.5 or L <= 0.5:
        return rects
    n = max(1, int(L // rong_phong))
    h = L / n
    for i in range(n):
        ry0 = y0 + i * h
        r = Rect(x0, ry0, sau_phong, h, loai="phong")
        # WC ở góc phía tường biên, xa hành lang
        wc_w = min(WC_RONG, sau_phong * 0.5)
        wc_h = min(WC_SAU, h * 0.45)
        if ben == "trai":    # hành lang ở phải (x1), tường biên ở trái (x0)
            wc = Rect(x0, ry0, wc_w, wc_h, "WC", "wc")
            r.cua = (x1, ry0 + h / 2, "trai")        # cửa mở ra hành lang bên phải
        else:                # hành lang ở trái (x0), tường biên ở phải (x1)
            wc = Rect(x1 - wc_w, ry0, wc_w, wc_h, "WC", "wc")
            r.cua = (x0, ry0 + h / 2, "phai")
        rects.append(r)
        rects.append(wc)
    return rects


def compute_layout(spec: HouseSpec, *, tat_ca_tang: bool = False) -> Layout:
    W = round(spec.rong_lo_m - spec.lui_trai_m - spec.lui_phai_m, 3)
    D = round(spec.sau_lo_m - spec.lui_truoc_m - spec.lui_sau_m, 3)
    canh_bao: list[str] = []
    if W <= 0 or D <= 0:
        raise ValueError(f"Khoảng lùi lớn hơn kích thước đất: còn W={W} m, D={D} m. Kiểm tra lại các khoảng lùi.")

    area_tm = spec.dien_tich_thang_may_m2 or 0.0
    ho_canh = round(math.sqrt(area_tm), 3) if area_tm > 0 else 0.0
    if 0 < area_tm < HO_THANG_MAY_KHA_THI_M2:
        canh_bao.append(f"Diện tích hố thang máy {area_tm} m² nhỏ hơn ~{HO_THANG_MAY_KHA_THI_M2} m², "
                        "có thể không đủ cho cabin tải khách thực tế — xem can_hoi.")

    stair_x, stair_y = _thang_bo_kich_thuoc(spec)
    core_depth = round(max(stair_y, ho_canh), 3)
    core_block_x = round(stair_x + (0.1 + ho_canh if ho_canh else 0.0), 3)
    if core_block_x > W:
        canh_bao.append(f"Bề rộng xây dựng {W} m không đủ đặt thang bộ + thang máy cạnh nhau "
                        f"(cần ~{core_block_x} m). Sơ phác đặt sát mép, cần bố trí lại.")
    if core_depth > D:
        canh_bao.append(f"Chiều sâu xây dựng {D} m nhỏ hơn chiều sâu lõi thang {core_depth} m.")

    corridor = spec.rong_hanh_lang_m
    rong_phong = spec.rong_phong()
    sau_phong_min = 3.0 if spec.loai_phong == "phong_tro" else 3.5

    # Chọn kiểu hành lang: lô đủ rộng → hành lang giữa, phòng hai bên (double-loaded);
    # lô hẹp → hành lang một bên, phòng một dãy sâu hơn (single-loaded).
    double = (W - corridor) / 2 >= sau_phong_min
    if double:
        cb_x0 = max(0.0, (W - core_block_x) / 2)
        corr_x0 = round(max(0.0, cb_x0 + (core_block_x - corridor) / 2), 3)
        corr_x1 = round(corr_x0 + corridor, 3)
        bands = [(0.0, corr_x0, "trai"), (corr_x1, W, "phai")]
    else:
        cb_x0 = 0.0
        corr_x0, corr_x1 = 0.0, round(corridor, 3)
        bands = [(corr_x1, W, "phai")]
        canh_bao.append(f"Lô hẹp (rộng xây dựng {W} m): bố trí hành lang một bên, phòng một dãy sâu "
                        f"{round(W - corridor, 2)} m. Lô rộng ≥ ~{round(corridor + 2 * sau_phong_min, 1)} m mới nên "
                        "làm hành lang giữa hai dãy phòng.")
    if (bands and min(x1 - x0 for x0, x1, _ in bands) < sau_phong_min):
        canh_bao.append(f"Chiều sâu phòng chỉ ~{round(min(x1 - x0 for x0, x1, _ in bands), 2)} m, nhỏ hơn mức tiện dụng "
                        f"~{sau_phong_min} m — cân nhắc tăng bề rộng lô hoặc giảm bề rộng hành lang.")

    # thang thoát nạn thứ 2 (nếu khai báo) đặt ở đầu mặt tiền của hành lang
    stair2 = spec.so_thang_thoat_nan >= 2
    front_reserve = stair_y if stair2 else 0.0

    def _tao_tang(ten: str, de_xe: bool, phong_ky_thuat: bool) -> Floor:
        fl = Floor(ten)
        # tường ngoài (vành xây dựng)
        fl.rects.append(Rect(0, 0, W, D, "Ranh xây dựng", "tuong_ngoai"))
        # lõi: thang bộ + thang máy ở phía sau (y lớn)
        fl.rects.append(Rect(cb_x0, D - stair_y, stair_x, stair_y, "THANG BỘ", "thang"))
        if ho_canh:
            fl.rects.append(Rect(round(cb_x0 + stair_x + 0.1, 3), D - ho_canh, ho_canh, ho_canh,
                                 f"THANG MÁY\n{area_tm:g} m²", "thang_may"))
        # chỗ để xe ở mặt tiền (tầng 1)
        parking_depth = 0.0
        if de_xe:
            parking_depth = round(min(D - core_depth - 1.0, 5.0), 3)
            if parking_depth > 0.8:
                fl.rects.append(Rect(0, 0, W, parking_depth, "ĐỂ XE", "de_xe"))
        # hành lang giữa
        y_corr0 = parking_depth + front_reserve
        y_corr1 = D - core_depth
        if y_corr1 - y_corr0 > 0.5:
            fl.rects.append(Rect(corr_x0, y_corr0, corridor, y_corr1 - y_corr0, "HÀNH LANG", "hanh_lang"))
        # thang thoát nạn 2 ở đầu mặt tiền
        if stair2:
            y2 = parking_depth
            fl.rects.append(Rect(cb_x0, y2, stair_x, stair_y, "THANG BỘ 2\n(thoát nạn)", "thang"))
        # phòng dọc hành lang (một hoặc hai dãy tuỳ kiểu bố trí)
        y_room0 = max(y_corr0, (parking_depth + stair_y) if stair2 else y_corr0)
        cells: list[Rect] = []
        for bx0, bx1, ben in bands:
            cells += _xep_phong(bx0, bx1, y_room0, y_corr1, rong_phong, ben, spec.loai_phong)
        # phòng kỹ thuật PCCC (tầng 1): chiếm trọn một phòng ở sát lõi — bỏ phòng đó khỏi danh sách cho thuê,
        # không đếm trùng, rồi vẽ đè phòng kỹ thuật lên đúng ô đó.
        if phong_ky_thuat and spec.dien_tich_phong_ky_thuat_pccc_m2 > 0:
            phong_cells = [r for r in cells if r.loai == "phong"]
            if phong_cells:
                # phòng sát lõi nhất = y lớn nhất (gần phía sau)
                chiem = max(phong_cells, key=lambda r: r.y)
                wc_cua = [r for r in cells if r.loai == "wc" and chiem.y - 0.01 <= r.y <= chiem.y + chiem.h + 0.01
                          and (chiem.x - 0.01 <= r.x <= chiem.x + chiem.w + 0.01)]
                for r in [chiem, *wc_cua]:
                    if r in cells:
                        cells.remove(r)
                # vẽ phòng kỹ thuật đúng diện tích yêu cầu, neo ở góc sát lõi của khoang (phần còn lại là sàn kỹ thuật)
                side = math.sqrt(spec.dien_tich_phong_ky_thuat_pccc_m2)
                pw = round(min(side, chiem.w), 3)
                ph = round(min(side, chiem.h), 3)
                cells.append(Rect(chiem.x, round(chiem.y + chiem.h - ph, 3), pw, ph,
                                  f"PHÒNG KT\nPCCC\n{spec.dien_tich_phong_ky_thuat_pccc_m2:g} m²", "pccc"))
        phong = [r for r in cells if r.loai == "phong"]
        for i, r in enumerate(phong, 1):
            dt = r.dien_tich
            r.nhan = ("P" if spec.loai_phong == "phong_tro" else "CH") + f"{i:02d}\n{dt:g} m²"
        fl.rects.extend(cells)
        fl.so_phong = len(phong)
        fl.dien_tich_phong_m2 = round(sum(r.dien_tich for r in phong), 2)
        return fl

    tang1 = _tao_tang("TẦNG 1 (TRỆT)", de_xe=spec.de_xe_tang_1, phong_ky_thuat=True)
    tang_dh = _tao_tang(f"TẦNG ĐIỂN HÌNH (2–{spec.so_tang})", de_xe=False, phong_ky_thuat=False) \
        if spec.so_tang >= 2 else tang1
    if tat_ca_tang:
        # vẽ riêng từng tầng: tầng 1 là trệt, các tầng trên dùng bố trí điển hình, đổi nhãn theo số tầng
        floors = [tang1] + [_tao_tang(f"TẦNG {k}", de_xe=False, phong_ky_thuat=False)
                            for k in range(2, spec.so_tang + 1)]
    else:
        floors = [tang1] + ([tang_dh] if spec.so_tang >= 2 else [])

    footprint = round(W * D, 2)
    gfa = round(footprint * spec.so_tang, 2)
    so_phong_dh = tang_dh.so_phong
    so_phong_t1 = tang1.so_phong
    tong_phong = so_phong_t1 + so_phong_dh * max(0, spec.so_tang - 1)
    dt = {
        "W_xay_dung_m": W, "D_xay_dung_m": D,
        "footprint_m2": footprint,
        "dien_tich_san_xd_m2": gfa,
        "so_phong_tang_1": so_phong_t1,
        "so_phong_tang_dien_hinh": so_phong_dh,
        "tong_so_phong": tong_phong,
        "dien_tich_phong_tb_m2": round(tang_dh.dien_tich_phong_m2 / so_phong_dh, 2) if so_phong_dh else 0.0,
        "ho_thang_may_canh_m": ho_canh,
        "thang_bo_m": {"rong": stair_x, "sau": stair_y},
    }
    return Layout(spec, W, D, ho_canh, (stair_x, stair_y), floors, canh_bao, dt,
                  kieu_bo_tri="hành lang giữa (hai dãy phòng)" if double else "hành lang một bên (một dãy phòng)")


def layout_questions(spec: HouseSpec, layout: Layout) -> list[dict]:
    hoi: list[dict] = []
    if not spec.xac_nhan_khoang_lui:
        hoi.append({"ma": "khoang_lui",
                    "cau_hoi": f"Khoảng lùi đang dùng: trước {spec.lui_truoc_m} m, sau {spec.lui_sau_m} m, "
                               f"trái {spec.lui_trai_m} m, phải {spec.lui_phai_m} m (mặc định 0 = xây sát ranh). "
                               "Khoảng lùi và chỉ giới xây dựng phụ thuộc quy hoạch địa phương. Xác nhận hoặc nhập lại?",
                    "tham_so": "lui_truoc_m, lui_sau_m, lui_trai_m, lui_phai_m, xac_nhan_khoang_lui=true"})
    if not spec.dien_tich_thang_may_m2:
        hoi.append({"ma": "thang_may",
                    "cau_hoi": "Chưa có diện tích hố thang máy tối thiểu. Nhập diện tích hố thang (m²), "
                               "ví dụ ~2.56 m² (1.6×1.6) cho thang tải 350–450 kg?",
                    "tham_so": "dien_tich_thang_may_m2"})
    elif spec.dien_tich_thang_may_m2 < HO_THANG_MAY_KHA_THI_M2:
        hoi.append({"ma": "thang_may_nho",
                    "cau_hoi": f"Diện tích hố thang {spec.dien_tich_thang_may_m2} m² có thể không đủ cho cabin thực. "
                               "Xác nhận kích thước này theo catalogue hãng thang máy, hay nhập lại?",
                    "tham_so": "dien_tich_thang_may_m2"})
    if not spec.xac_nhan_pccc:
        hoi.append({"ma": "pccc",
                    "cau_hoi": f"Đang dùng {spec.so_thang_thoat_nan} thang thoát nạn, hành lang {spec.rong_hanh_lang_m} m, "
                               f"vế thang {spec.rong_ve_thang_m} m. Số lối thoát nạn, bề rộng và yêu cầu PCCC phải kiểm "
                               "theo QCVN 06:2022/BXD với chiều cao/diện tích công trình. Xác nhận các thông số này?",
                    "tham_so": "so_thang_thoat_nan, rong_hanh_lang_m, rong_ve_thang_m, "
                               "dien_tich_phong_ky_thuat_pccc_m2, xac_nhan_pccc=true"})
    return hoi


# ----------------------------------------------------------------------------- chi phí

@dataclass
class CostRow:
    hang_muc: str
    khoi_luong: float | None
    don_vi: str
    don_gia: float | None
    thanh_tien: float | None
    tin_cay: str          # A = theo người dùng; B = suất/đơn giá tham khảo
    nguon: str
    ghi_chu: str = ""


def estimate_cost(
    layout: Layout, *,
    muc_hoan_thien: str = "trung_binh",
    suat_dau_tu_dong_m2: float | None = None,
    co_thang_may: bool | None = None,
    don_gia_thang_may_dong: float | None = None,
    tinh_pccc: bool = True,
    pccc_dong_m2: float | None = None,
    he_so_mong: float | None = None,
    he_so_mai: float | None = None,
    chi_phi_khac: dict | None = None,
) -> dict:
    """Ước tính chi phí xây dựng SƠ BỘ theo phương pháp suất đầu tư (đồng/m² sàn).

    Dòng dùng số liệu bảng tham khảo → tin cậy "B"; dòng dùng số người dùng nhập → "A".
    """
    spec = layout.spec
    footprint = layout.dien_tich["footprint_m2"]
    gfa = layout.dien_tich["dien_tich_san_xd_m2"]
    rows: list[CostRow] = []

    # suất đầu tư phần nhà
    if suat_dau_tu_dong_m2 is not None:
        suat, tc_s, src_s = suat_dau_tu_dong_m2, "A", "đơn giá người dùng nhập"
    else:
        suat = rates.SUAT_DAU_TU_DONG_M2.get(muc_hoan_thien)
        if suat is None:
            raise ValueError(f"Mức hoàn thiện '{muc_hoan_thien}' không có. Chọn: "
                             + ", ".join(rates.SUAT_DAU_TU_DONG_M2))
        tc_s, src_s = "B", f"suất đầu tư THAM KHẢO mức '{rates.MUC_HOAN_THIEN_TEN[muc_hoan_thien]}'"

    # diện tích sàn quy đổi: sàn kín + móng + mái/tum (hệ số)
    hs_mong = rates.HE_SO_QUY_DOI["mong"] if he_so_mong is None else he_so_mong
    hs_mai = rates.HE_SO_QUY_DOI["mai_tum"] if he_so_mai is None else he_so_mai
    tc_hs = "A" if (he_so_mong is not None and he_so_mai is not None) else "B"
    dt_mong = round(footprint * hs_mong, 2)
    dt_mai = round(footprint * hs_mai, 2)
    dt_quy_doi = round(gfa + dt_mong + dt_mai, 2)

    rows.append(CostRow("Sàn xây dựng (kín)", gfa, "m²", None, None, "A",
                        f"footprint {footprint} m² × {spec.so_tang} tầng"))
    rows.append(CostRow(f"Quy đổi móng (hệ số {hs_mong:g})", dt_mong, "m²", None, None, tc_hs,
                        "THAM KHẢO" if tc_hs == "B" else "hệ số người dùng"))
    rows.append(CostRow(f"Quy đổi mái/tum (hệ số {hs_mai:g})", dt_mai, "m²", None, None, tc_hs,
                        "THAM KHẢO" if tc_hs == "B" else "hệ số người dùng"))
    cp_nha = round(dt_quy_doi * suat)
    rows.append(CostRow("Xây dựng phần nhà", dt_quy_doi, "m²", suat, cp_nha, tc_s, src_s,
                        "diện tích sàn quy đổi × suất đầu tư"))

    # thang máy
    has_lift = (layout.ho_thang_canh_m > 0) if co_thang_may is None else co_thang_may
    if has_lift:
        if don_gia_thang_may_dong is not None:
            dg, tc_tm, src_tm = don_gia_thang_may_dong, "A", "trọn gói người dùng nhập"
        else:
            dg = rates.THANG_MAY_DONG["goi_co_ban"] + \
                 rates.THANG_MAY_DONG["moi_diem_dung_them"] * max(0, spec.so_tang - 4)
            tc_tm, src_tm = "B", f"trọn gói THAM KHẢO, {spec.so_tang} điểm dừng"
        rows.append(CostRow("Thang máy (trọn gói)", 1, "bộ", dg, round(dg), tc_tm, src_tm))

    # PCCC
    if tinh_pccc:
        if pccc_dong_m2 is not None:
            dgp, tc_p, src_p = pccc_dong_m2, "A", "đơn giá người dùng nhập"
        else:
            dgp, tc_p, src_p = rates.PCCC_DONG_M2, "B", "adder PCCC THAM KHẢO trên m² sàn"
        cp_pccc = round(gfa * dgp)
        rows.append(CostRow("Hệ thống PCCC", gfa, "m²", dgp, cp_pccc, tc_p, src_p))

    # chi phí khác do người dùng thêm (ví dụ: sân, hạ tầng, nội thất)
    for ten, tt in (chi_phi_khac or {}).items():
        rows.append(CostRow(str(ten), None, "", None, round(float(tt)), "A", "người dùng nhập"))

    tong = sum(r.thanh_tien or 0 for r in rows)
    can_hoi = cost_questions(suat_dau_tu_dong_m2, don_gia_thang_may_dong, pccc_dong_m2, has_lift, tinh_pccc)
    return {
        "rows": rows,
        "tong_cong_dong": round(tong),
        "suat_binh_quan_dong_m2": round(tong / gfa) if gfa else None,
        "dien_tich_san_m2": gfa,
        "dien_tich_quy_doi_m2": dt_quy_doi,
        "can_hoi": can_hoi,
        "ghi_chu_tham_khao": rates.GHI_CHU_THAM_KHAO,
    }


def cost_questions(suat, dg_tm, dg_pccc, has_lift, tinh_pccc) -> list[dict]:
    hoi: list[dict] = []
    if suat is None:
        hoi.append({"ma": "suat_dau_tu",
                    "cau_hoi": "Đang dùng suất đầu tư THAM KHẢO. Nhập đơn giá xây dựng thực tế (đồng/m² sàn) "
                               "hoặc báo giá nhà thầu để kết quả đúng với thị trường và thời điểm của bạn?",
                    "tham_so": "suat_dau_tu_dong_m2"})
    if has_lift and dg_tm is None:
        hoi.append({"ma": "thang_may_gia",
                    "cau_hoi": "Giá thang máy đang là trọn gói THAM KHẢO. Nhập báo giá thang máy thực tế (đồng)?",
                    "tham_so": "don_gia_thang_may_dong"})
    if tinh_pccc and dg_pccc is None:
        hoi.append({"ma": "pccc_gia",
                    "cau_hoi": "Chi phí PCCC đang là adder THAM KHẢO trên m² sàn. Nhập đơn giá/khái toán PCCC thực tế?",
                    "tham_so": "pccc_dong_m2"})
    return hoi
