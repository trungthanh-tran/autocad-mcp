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

# phía ↔ (dx, dy) hướng ra ngoài thửa
_CANH = {"truoc": (0, -1), "sau": (0, 1), "trai": (-1, 0), "phai": (1, 0)}
_CANH_TEN = {"truoc": "mặt tiền", "sau": "phía sau", "trai": "bên trái", "phai": "bên phải"}


@dataclass
class SiteInfo:
    ten_lo: str                      # "LK-1"
    dien_tich_m2: float              # 186.9
    mat_tien_m: float                # bề rộng mặt tiền
    chieu_sau_m: float               # chiều sâu
    duong: dict = field(default_factory=dict)     # {"truoc": "đường nhựa", "phai": "đường bê tông"}
    lan_can: dict = field(default_factory=dict)    # {"trai": "LK-2", "sau": "LK-3"}
    ghi_chu: str = ""

    def kich_thuoc_khung(self) -> tuple[float, float, float, float]:
        """Lề (trái, phải, dưới, trên) cho đường/lô liền kề mỗi phía."""
        def m(canh, rong):
            return rong if (canh in self.duong or canh in self.lan_can) else 1.2
        return m("trai", 6.0), m("phai", 6.0), m("truoc", 6.0), m("sau", 6.0)


def _ensure_site_layers(doc):
    for name, color in [(L_RANH_THUA, 1), (L_DUONG, 8), (L_LANCAN, 9), (L_HUONG, 7)]:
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
    return site.mat_tien_m + lt + ph, site.chieu_sau_m + du + tr


def draw_site(msp, ox: float, oy: float, site: SiteInfo, th: float) -> None:
    """Vẽ sơ đồ vị trí, gốc khung ở (ox, oy)."""
    lt, ph, du, tr = site.kich_thuoc_khung()
    W, D = site.mat_tien_m, site.chieu_sau_m
    sx, sy = ox + lt, oy + du                       # góc dưới-trái của thửa chủ thể

    # đường giao thông các phía (dải có hatch nhạt)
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

    # lô liền kề các phía (hình chữ nhật nhãn)
    for canh, nhan in site.lan_can.items():
        dx, dy = _CANH.get(canh, (0, 0))
        if canh in ("trai", "phai"):
            bx = sx - lt * 0.9 if canh == "trai" else sx + W + ph * 0.1
            _rect(msp, bx, sy, lt * 0.8 if canh == "trai" else ph * 0.8, D, L_LANCAN)
            _text(msp, nhan, bx + (lt * 0.4 if canh == "trai" else ph * 0.4), sy + D / 2, h=th, layer=L_LANCAN)
        else:
            by = sy - du * 0.9 if canh == "truoc" else sy + D + tr * 0.1
            _rect(msp, sx, by, W, du * 0.8 if canh == "truoc" else tr * 0.8, L_LANCAN)
            _text(msp, nhan, sx + W / 2, by + (du * 0.4 if canh == "truoc" else tr * 0.4), h=th, layer=L_LANCAN)

    # thửa chủ thể (highlight, nét đậm)
    _rect(msp, sx, sy, W, D, L_RANH_THUA)
    _rect(msp, sx + 0.12, sy + 0.12, W - 0.24, D - 0.24, L_RANH_THUA)
    _text(msp, f"{site.ten_lo}\n{site.dien_tich_m2:g} m²\n(mặt tiền {W:g} m · sâu {D:g} m)",
          sx + W / 2, sy + D / 2, h=th * 1.3, layer=L_RANH_THUA)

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
