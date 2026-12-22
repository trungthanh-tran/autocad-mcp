"""Sơ đồ vị trí (hình vẽ bối cảnh) của thửa đất trong khu phân lô.

Vẽ SƠ ĐỒ MINH HOẠ: thửa chủ thể (highlight) + các đường tiếp giáp + lô liền kề các phía +
mũi tên hướng + kích thước mặt tiền/chiều sâu. KHÔNG phải trích lục đo đạc — ranh, kích thước
chính xác lấy theo sổ đỏ / trích lục bản đồ địa chính. Dùng chung đơn vị mét với các bản vẽ khác.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .dxf import _rect, _text

L_RANH_THUA = "RANH-THUA"
L_DUONG = "DUONG-GT"
L_LANCAN = "LO-LANCAN"
L_HUONG = "HUONG-BAC"
L_NHAXAY = "NHA-XAY"
L_SAN = "SAN-LUI"
L_THANG_NG = "THANG-NGOAI"

# phía ↔ (dx, dy) hướng ra ngoài thửa
_CANH = {"truoc": (0, -1), "sau": (0, 1), "trai": (-1, 0), "phai": (1, 0)}
_CANH_TEN = {"truoc": "mặt tiền", "sau": "phía sau", "trai": "bên trái", "phai": "bên phải"}


@dataclass
class SiteInfo:
    ten_lo: str                      # "LK-1"
    dien_tich_m2: float              # 186.9
    mat_tien_m: float                # bề rộng mặt tiền (bao)
    chieu_sau_m: float               # chiều sâu (bao)
    duong: dict = field(default_factory=dict)     # {"truoc": "đường nhựa", "phai": "đường bê tông"}
    lan_can: dict = field(default_factory=dict)    # {"trai": "LK-2", "sau": "LK-3"}
    ghi_chu: str = ""
    # Đỉnh đa giác thửa THEO SỔ ĐỎ/TRÍCH LỤC, mét, gốc góc trước-trái, mặt tiền ở dưới (y nhỏ),
    # đi ngược chiều kim đồng hồ. Có thì vẽ đúng hình; bỏ trống = chữ nhật mat_tien×chieu_sau.
    dinh: list = field(default_factory=list)
    xay_rong: float = 0.0            # footprint nhà (chữ nhật nội tiếp) rộng × sâu — >0 thì vẽ kèm
    xay_sau: float = 0.0
    thang_ngoai: str = ""            # thang thoát hiểm NGOÀI nhà: "truoc"/"sau"/"trai"/"phai" (sơ phác vị trí)

    def polygon(self) -> list[tuple[float, float]]:
        """Đỉnh đa giác đã dời về gốc (0,0) ở góc nhỏ nhất. Mặc định chữ nhật."""
        if self.dinh and len(self.dinh) >= 3:
            xs = [p[0] for p in self.dinh]
            ys = [p[1] for p in self.dinh]
            mnx, mny = min(xs), min(ys)
            return [(x - mnx, y - mny) for x, y in self.dinh]
        W, D = self.mat_tien_m, self.chieu_sau_m
        return [(0.0, 0.0), (W, 0.0), (W, D), (0.0, D)]

    def bbox(self) -> tuple[float, float]:
        pts = self.polygon()
        return max(p[0] for p in pts), max(p[1] for p in pts)

    def kich_thuoc_khung(self) -> tuple[float, float, float, float]:
        """Lề (trái, phải, dưới, trên) cho đường/lô liền kề mỗi phía."""
        def m(canh, rong):
            return rong if (canh in self.duong or canh in self.lan_can) else 1.2
        return m("trai", 6.0), m("phai", 6.0), m("truoc", 6.0), m("sau", 6.0)


def _ensure_site_layers(doc):
    for name, color in [(L_RANH_THUA, 1), (L_DUONG, 8), (L_LANCAN, 9), (L_HUONG, 7),
                        (L_NHAXAY, 3), (L_SAN, 8), (L_THANG_NG, 6)]:
        if name not in doc.layers:
            doc.layers.add(name, color=color)


def _mui_ten_bac(msp, x, y, size, th):
    """Mũi tên chỉ hướng Bắc (lên trên) + chữ B."""
    try:
        msp.add_lwpolyline([(x, y), (x - size * 0.3, y - size * 0.9), (x, y - size * 0.6),
                            (x + size * 0.3, y - size * 0.9)], close=True, dxfattribs={"layer": L_HUONG})
    except Exception:
        pass
    _text(msp, "B", x, y + size * 0.35, h=th * 1.2, layer=L_HUONG)


def site_extent(site: SiteInfo) -> tuple[float, float]:
    lt, ph, du, tr = site.kich_thuoc_khung()
    W, D = site.bbox()
    return W + lt + ph, D + du + tr


def _centroid(pts):
    n = len(pts)
    return sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n


def draw_site(msp, ox: float, oy: float, site: SiteInfo, th: float) -> None:
    """Vẽ sơ đồ vị trí, gốc khung ở (ox, oy). Vẽ đúng hình đa giác thửa nếu có."""
    import math

    lt, ph, du, tr = site.kich_thuoc_khung()
    W, D = site.bbox()                              # kích thước bao
    sx, sy = ox + lt, oy + du                       # góc dưới-trái của bao thửa

    # đường giao thông các phía (dải, theo khung bao)
    for canh, ten in site.duong.items():
        if canh == "truoc":
            _rect(msp, sx - 0.5, sy - du, W + 1.0, du * 0.8, L_DUONG)
            _text(msp, ten, sx + W / 2, sy - du * 0.45, h=th, layer=L_DUONG)
        elif canh == "sau":
            _rect(msp, sx - 0.5, sy + D + tr * 0.2, W + 1.0, tr * 0.8, L_DUONG)
            _text(msp, ten, sx + W / 2, sy + D + tr * 0.6, h=th, layer=L_DUONG)
        elif canh == "phai":
            _rect(msp, sx + W + ph * 0.2, sy - 0.5, ph * 0.8, D + 1.0, L_DUONG)
            _text(msp, ten, sx + W + ph * 0.6, sy + D / 2, h=th, layer=L_DUONG, align="MIDDLE_CENTER")
        elif canh == "trai":
            _rect(msp, sx - lt, sy - 0.5, lt * 0.8, D + 1.0, L_DUONG)
            _text(msp, ten, sx - lt * 0.6, sy + D / 2, h=th, layer=L_DUONG, align="MIDDLE_CENTER")

    # lô liền kề các phía (hình chữ nhật nhãn, theo khung bao)
    for canh, nhan in site.lan_can.items():
        if canh in ("trai", "phai"):
            bx = sx - lt * 0.9 if canh == "trai" else sx + W + ph * 0.1
            _rect(msp, bx, sy, lt * 0.8 if canh == "trai" else ph * 0.8, D, L_LANCAN)
            _text(msp, nhan, bx + (lt * 0.4 if canh == "trai" else ph * 0.4), sy + D / 2, h=th, layer=L_LANCAN)
        else:
            by = sy - du * 0.9 if canh == "truoc" else sy + D + tr * 0.1
            _rect(msp, sx, by, W, du * 0.8 if canh == "truoc" else tr * 0.8, L_LANCAN)
            _text(msp, nhan, sx + W / 2, by + (du * 0.4 if canh == "truoc" else tr * 0.4), h=th, layer=L_LANCAN)

    # thửa chủ thể (ĐÚNG HÌNH ĐA GIÁC, highlight nét đậm kép)
    pts = [(sx + x, sy + y) for x, y in site.polygon()]
    cx, cy = _centroid(pts)
    for scale in (1.0, 0.985):                      # viền kép cho đậm
        poly = [(cx + (x - cx) * scale, cy + (y - cy) * scale) for x, y in pts]
        try:
            msp.add_lwpolyline(poly, close=True, dxfattribs={"layer": L_RANH_THUA})
        except Exception:
            pass
    # nhãn chiều dài từng cạnh (đặt phía ngoài, lệch khỏi tâm)
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        L = math.hypot(x2 - x1, y2 - y1)
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        vx, vy = mx - cx, my - cy
        d = math.hypot(vx, vy) or 1.0
        ex, ey = mx + vx / d * th * 1.4, my + vy / d * th * 1.4
        _text(msp, f"{L:.2f}", ex, ey, h=th * 0.85, layer=L_RANH_THUA, align="MIDDLE_CENTER")
    _text(msp, f"{site.ten_lo} · {site.dien_tich_m2:g} m² · mặt tiền ~{site.mat_tien_m:g} m",
          cx, sy + D - max(0.7, D * 0.035), h=th * 1.05, layer=L_RANH_THUA, align="MIDDLE_CENTER")

    # footprint nhà (chữ nhật NỘI TIẾP, dồn về sau) + phần vát trước = sân/khoảng lùi
    if site.xay_rong > 0 and site.xay_sau > 0:
        local = site.polygon()
        ccy = _centroid(local)[1]
        # đỉnh "vát" phía trước = y lớn nhất trong nửa trước (y < tâm); chữ nhật đủ rộng phải nằm trên mức này
        front_peak = max([y for _x, y in local if y < ccy] or [0.0])
        bw = min(site.xay_rong, W)
        inscribable = max(1.0, D - front_peak)       # chiều sâu nội tiếp đủ bề rộng (ôm cạnh ngắn)
        bd = min(site.xay_sau, inscribable)
        bx = sx + (W - bw) / 2                       # căn giữa bề rộng
        by = sy + (D - bd)                           # dồn sát mặt sau
        _rect(msp, bx, by, bw, bd, L_NHAXAY)
        _rect(msp, bx + 0.1, by + 0.1, bw - 0.2, bd - 0.2, L_NHAXAY)
        _text(msp, f"NHÀ XÂY\n{bw:g}×{bd:g} m", bx + bw / 2, by + bd / 2,
              h=th * 1.1, layer=L_NHAXAY, align="MIDDLE_CENTER")
        if by - sy > th:                             # có dải vát phía trước
            san_x = sx + W * 0.62 if site.thang_ngoai == "truoc" else sx + W / 2
            _text(msp, "SÂN / lùi (vát)", san_x, sy + (by - sy) * 0.6,
                  h=th * 0.85, layer=L_SAN, align="MIDDLE_CENTER")

        # thang thoát hiểm NGOÀI nhà (đua ra sân/khoảng lùi phía khai báo) — sơ phác vị trí
        if site.thang_ngoai in _CANH:
            sw, sd = 2.2, 2.4                        # bề rộng × chiều sâu thang (sơ phác)
            if site.thang_ngoai == "truoc":
                tx, ty = bx, max(sy + 0.1, by - sd)  # góc trước-trái nhà, đua xuống sân vát
                tw, tdp = sw, by - ty
            elif site.thang_ngoai == "sau":
                tx, ty = bx, by + bd
                tw, tdp = sw, min(sd, sy + D - (by + bd))
            elif site.thang_ngoai == "phai":
                tx, ty = bx + bw, by + bd - sw
                tw, tdp = min(sd, sx + W - (bx + bw)), sw
            else:                                    # trai
                tx, ty = bx - min(sd, bx - sx), by + bd - sw
                tw, tdp = min(sd, bx - sx), sw
            if tw > 0.3 and tdp > 0.3:
                _rect(msp, tx, ty, tw, tdp, L_THANG_NG)
                for k in range(1, 5):                # vạch bậc thang
                    yy = ty + tdp * k / 5
                    try:
                        msp.add_line((tx, yy), (tx + tw, yy), dxfattribs={"layer": L_THANG_NG})
                    except Exception:
                        pass
                _text(msp, "THANG THOÁT HIỂM\nngoài nhà (sơ phác)", tx + tw / 2, ty - th * 1.6,
                      h=th * 0.85, layer=L_THANG_NG, align="MIDDLE_CENTER")

    # mũi tên hướng Bắc (góc trên-phải khung)
    _mui_ten_bac(msp, sx + W + ph + th * 2, sy + D + tr - th * 2, max(1.2, D * 0.08), th)
    _text(msp, "SƠ ĐỒ VỊ TRÍ (minh hoạ, theo sổ đỏ/trích lục)",
          sx + W / 2, sy - du - max(1.3, D * 0.05), h=th * 1.4, layer=L_RANH_THUA)


def site_view(site: SiteInfo):
    """Trả về (tên, w_m, h_m, hàm vẽ) để chèn vào bộ bản vẽ chuẩn."""
    w, h = site_extent(site)
    return (f"SƠ ĐỒ VỊ TRÍ {site.ten_lo}", w, h, lambda msp, ox, oy, th: draw_site(msp, ox, oy, site, th))


def render_site_png(site: SiteInfo, out) -> str | None:
    """Render riêng sơ đồ vị trí thành PNG. None nếu không render được."""
    from pathlib import Path
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from ezdxf.addons.drawing import Frontend, RenderContext
        from ezdxf.addons.drawing.matplotlib import MatplotlibBackend

        from .dxf import _new_doc
    except Exception:
        return None
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    w, h = site_extent(site)
    doc = _new_doc()
    _ensure_site_layers(doc)
    msp = doc.modelspace()
    th = max(0.14, min(w, h) * 0.02)
    draw_site(msp, 0.0, 0.0, site, th)
    try:
        fig = plt.figure(figsize=(max(5, w * 0.5), max(5, h * 0.5)))
        ax = fig.add_axes([0.02, 0.02, 0.96, 0.96])
        ax.set_facecolor("white")
        fig.patch.set_facecolor("white")
        Frontend(RenderContext(doc), MatplotlibBackend(ax)).draw_layout(msp, finalize=True)
        fig.savefig(str(out), dpi=160, facecolor="white", bbox_inches="tight")
        plt.close(fig)
        return str(out)
    except Exception:
        try:
            plt.close("all")
        except Exception:
            pass
        return None
