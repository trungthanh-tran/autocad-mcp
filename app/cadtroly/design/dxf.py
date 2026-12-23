"""Xuất bố trí mặt bằng (Layout) ra DXF bằng ezdxf. Đơn vị bản vẽ: mét.

Mỗi tầng vẽ thành một khung đặt cạnh nhau theo phương ngang. Tường ngoài vẽ nét đôi,
vách phòng/lõi nét đơn theo layer riêng, có nhãn + diện tích, cửa vẽ cung quét, kèm
kích thước bao và ghi chú/chú giải + dòng lưu ý sơ phác.
"""
from __future__ import annotations

from pathlib import Path

import ezdxf

from .house import Layout, LUU_Y

# (layer, màu ACI, linetype)
LAYERS = {
    "tuong_ngoai": ("TUONG", 7, "Continuous"),
    "thang": ("THANG", 3, "Continuous"),
    "thang_may": ("THANG_MAY", 5, "Continuous"),
    "hanh_lang": ("HANH_LANG", 8, "Continuous"),
    "phong": ("PHONG", 2, "Continuous"),
    "wc": ("WC", 4, "Continuous"),
    "de_xe": ("DE_XE", 8, "Continuous"),
    "pccc": ("PCCC", 1, "Continuous"),
}
L_TEXT, L_DIM, L_RANH, L_CUA = "GHICHU", 2, "RANH_DAT", "CUA"


def _ensure_layers(doc) -> None:
    for name, color, lt in list(LAYERS.values()) + [(L_TEXT, 2, "Continuous"), (L_CUA, 6, "Continuous"),
                                                     ("DIM", 8, "Continuous")]:
        if name not in doc.layers:
            doc.layers.add(name, color=color, linetype=lt)
    if "DASHED" not in doc.linetypes:
        try:
            doc.linetypes.add("DASHED", pattern="A,.5,-.25")
        except Exception:
            pass
    if L_RANH not in doc.layers:
        doc.layers.add(L_RANH, color=1,
                       linetype="DASHED" if "DASHED" in doc.linetypes else "Continuous")


def _rect(msp, x, y, w, h, layer, *, closed=True):
    msp.add_lwpolyline([(x, y), (x + w, y), (x + w, y + h), (x, y + h)],
                       close=closed, dxfattribs={"layer": layer})


_ALIGN = {"TOP_LEFT": 1, "TOP_CENTER": 2, "TOP_RIGHT": 3, "MIDDLE_LEFT": 4, "MIDDLE_CENTER": 5,
          "MIDDLE_RIGHT": 6, "BOTTOM_LEFT": 7, "BOTTOM_CENTER": 8, "BOTTOM_RIGHT": 9}


def _text(msp, s, x, y, h=0.18, layer=L_TEXT, align="MIDDLE_CENTER"):
    t = msp.add_mtext(s, dxfattribs={"layer": layer, "char_height": h})
    t.set_location((x, y), attachment_point=_ALIGN.get(align, 5))
    return t


def _dim_bao(msp, x1, y1, x2, y2, offset, text_h):
    span = round(abs(x2 - x1) + abs(y2 - y1), 2)   # bản vẽ theo mét: ghi nhãn mét, không để dimlfac tự quy đổi
    base = (x1, y1 + offset) if y1 == y2 else (x1 + offset, y1)
    try:
        dim = msp.add_linear_dim(base=base, p1=(x1, y1), p2=(x2, y2),
                                 text=f"{span:.2f}", angle=0 if y1 == y2 else 90,
                                 override={"dimtxt": text_h, "dimasz": text_h * 0.8, "dimlfac": 1.0,
                                           "dimexe": text_h * 0.5, "dimexo": text_h * 0.4,
                                           "dimgap": text_h * 0.3, "dimdec": 2},
                                 dxfattribs={"layer": "DIM"})
        dim.render()
    except Exception:
        pass


def _draw_floor(msp, fl, ox: float, layout: Layout, th: float, oy: float = 0.0,
                tieu_de: bool = True) -> None:
    """Vẽ một tầng vào modelspace, gốc khung ở (ox, oy)."""
    W, D = layout.W, layout.D
    for r in fl.rects:
        x, y = ox + r.x, oy + r.y
        if r.loai == "tuong_ngoai":
            _rect(msp, x, y, r.w, r.h, LAYERS["tuong_ngoai"][0])
            t = layout.spec.tuong_day_m
            _rect(msp, x + t, y + t, max(0.1, r.w - 2 * t), max(0.1, r.h - 2 * t),
                  LAYERS["tuong_ngoai"][0])
            continue
        layer = LAYERS.get(r.loai, ("PHONG", 2, ""))[0]
        _rect(msp, x, y, r.w, r.h, layer)
        if r.nhan:
            _text(msp, r.nhan, x + r.w / 2, y + r.h / 2, h=th, layer=L_TEXT)
        if r.cua:
            cx, cy, _huong = r.cua
            rad = min(0.8, r.h * 0.4)
            try:
                msp.add_arc(center=(ox + cx, oy + cy - rad), radius=rad,
                            start_angle=0, end_angle=90, dxfattribs={"layer": L_CUA})
            except Exception:
                pass
    if tieu_de:
        _text(msp, fl.ten, ox + W / 2, oy - max(1.5, D * 0.06), h=th * 1.6, layer=L_TEXT)
    _dim_bao(msp, ox, oy, ox + W, oy, -max(1.0, D * 0.04), th)              # bề rộng (ngang)
    _dim_bao(msp, ox + W, oy, ox + W, oy + D, max(1.0, W * 0.04), th)       # chiều sâu (dọc)


def _new_doc():
    doc = ezdxf.new(dxfversion="R2010", setup=True)
    try:
        doc.units = ezdxf.units.M
    except Exception:
        pass
    _ensure_layers(doc)
    return doc


def draw_dxf(layout: Layout, out: str | Path) -> Path:
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    doc = _new_doc()
    msp = doc.modelspace()

    W, D = layout.W, layout.D
    gap = max(3.0, W * 0.35)
    th = max(0.14, min(W, D) * 0.012)   # chiều cao chữ theo tỉ lệ bản vẽ

    for fi, fl in enumerate(layout.floors):
        _draw_floor(msp, fl, fi * (W + gap), layout, th)

    # chú giải + lưu ý
    legend_y = -max(3.0, D * 0.14)
    legend = ("CHÚ GIẢI: TUONG=tường ngoài · THANG=thang bộ · THANG_MAY=thang máy · "
              "HANH_LANG=hành lang thoát nạn · PHONG=phòng/căn hộ · WC=vệ sinh · "
              "DE_XE=để xe · PCCC=phòng kỹ thuật PCCC")
    _text(msp, legend, 0, legend_y, h=th, layer=L_TEXT, )
    spec = layout.spec
    tieu_de_nha = "HIỆN TRẠNG (as-built)" if layout.che_do == "hien_trang" else "NHÀ CHO THUÊ"
    info = (f"{tieu_de_nha} — {'phòng trọ khép kín' if spec.loai_phong == 'phong_tro' else 'căn hộ mini'} · "
            f"đất {spec.rong_lo_m:g}×{spec.sau_lo_m:g} m · xây {W:g}×{D:g} m · {spec.so_tang} tầng · "
            f"tổng {layout.dien_tich['tong_so_phong']} phòng · sàn XD {layout.dien_tich['dien_tich_san_xd_m2']:g} m²")
    _text(msp, info, 0, legend_y - max(1.2, D * 0.05), h=th * 1.1, layer=L_TEXT)
    luu_y = "LƯU Ý: " + LUU_Y
    if layout.canh_bao:
        luu_y += "  CẢNH BÁO: " + " | ".join(layout.canh_bao)
    t = msp.add_mtext(luu_y, dxfattribs={"layer": L_TEXT, "char_height": th})
    t.set_location((0, legend_y - max(2.4, D * 0.1)), attachment_point=4)  # 4 = middle left
    t.dxf.width = (W + gap) * max(1, len(layout.floors)) * 0.95

    doc.saveas(out)
    return out


def _slug(s: str) -> str:
    import re
    import unicodedata
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").replace("đ", "d").replace("Đ", "D")
    return re.sub(r"[^a-zA-Z0-9]+", "-", s).strip("-").lower() or "tang"


def render_floor_pngs(layout: Layout, out_stem: str | Path, dpi: int = 150) -> list[str]:
    """Render mỗi tầng thành một file PNG (dùng matplotlib backend của ezdxf).

    out_stem: tiền tố đường dẫn, ví dụ .../nha-cho-thue → .../nha-cho-thue-tang-1-tret.png.
    Trả về danh sách đường dẫn PNG. Lỗi render (thiếu matplotlib…) → trả danh sách rỗng, không chặn luồng.
    """
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from ezdxf.addons.drawing import Frontend, RenderContext
        from ezdxf.addons.drawing.matplotlib import MatplotlibBackend
    except Exception:
        return []

    stem = Path(out_stem)
    stem.parent.mkdir(parents=True, exist_ok=True)
    W, D = layout.W, layout.D
    th = max(0.14, min(W, D) * 0.012)
    paths: list[str] = []
    for i, fl in enumerate(layout.floors, 1):
        doc = _new_doc()
        msp = doc.modelspace()
        _draw_floor(msp, fl, 0.0, layout, th)
        try:
            fig = plt.figure(figsize=(max(4, W * 0.5), max(5, D * 0.5)))
            ax = fig.add_axes([0.02, 0.02, 0.96, 0.96])
            ax.set_facecolor("white")
            fig.patch.set_facecolor("white")
            Frontend(RenderContext(doc), MatplotlibBackend(ax)).draw_layout(msp, finalize=True)
            p = stem.with_name(f"{stem.name}-{i:02d}-{_slug(fl.ten)}.png")
            fig.savefig(str(p), dpi=dpi, facecolor="white")
            plt.close(fig)
            paths.append(str(p))
        except Exception:
            try:
                plt.close("all")
            except Exception:
                pass
    return paths


def render_overview_png(layout: Layout, out: str | Path, dpi: int = 150) -> str | None:
    """Ghép tất cả tầng vào MỘT ảnh tổng (lưới, mỗi tầng một ô), kèm tiêu đề chung.

    Trả về đường dẫn PNG, hoặc None nếu không render được (thiếu matplotlib…).
    """
    try:
        import math

        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from ezdxf.addons.drawing import Frontend, RenderContext
        from ezdxf.addons.drawing.matplotlib import MatplotlibBackend
    except Exception:
        return None

    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    W, D = layout.W, layout.D
    th = max(0.14, min(W, D) * 0.012)
    n = len(layout.floors)
    cols = min(n, 4)
    rows = math.ceil(n / cols)
    cell_w = max(3.2, W * 0.5)
    cell_h = max(4.2, D * 0.5)
    try:
        fig, axes = plt.subplots(rows, cols, figsize=(cols * cell_w, rows * cell_h + 1.4), squeeze=False)
        fig.patch.set_facecolor("white")
        for idx in range(rows * cols):
            ax = axes[idx // cols][idx % cols]
            ax.set_facecolor("white")
            ax.axis("off")
            if idx >= n:
                continue
            fl = layout.floors[idx]
            doc = _new_doc()
            msp = doc.modelspace()
            _draw_floor(msp, fl, 0.0, layout, th, tieu_de=False)   # tiêu đề do subplot vẽ, tránh trùng
            Frontend(RenderContext(doc), MatplotlibBackend(ax)).draw_layout(msp, finalize=True)
            ax.set_aspect("equal")
            ax.set_title(fl.ten, fontsize=10, pad=4)
        spec = layout.spec
        loai = "phòng trọ khép kín" if spec.loai_phong == "phong_tro" else "căn hộ mini"
        hienic = "HIỆN TRẠNG (as-built)" if layout.che_do == "hien_trang" else "NHÀ CHO THUÊ"
        dong2 = ("HIỆN TRẠNG — SƠ PHÁC, chưa đo đạc chính xác; kích thước cần kiểm tra lại"
                 if layout.che_do == "hien_trang"
                 else "SƠ PHÁC — không phải hồ sơ thiết kế; thẩm duyệt PCCC theo QCVN 06:2022/BXD")
        fig.suptitle(
            f"{hienic} ({loai}) — đất {spec.rong_lo_m:g}×{spec.sau_lo_m:g} m · {spec.so_tang} tầng · "
            f"{layout.dien_tich['tong_so_phong']} phòng · sàn XD {layout.dien_tich['dien_tich_san_xd_m2']:g} m²\n"
            + dong2,
            fontsize=10, y=0.99,
        )
        fig.tight_layout(rect=[0, 0, 1, 0.93])
        fig.savefig(str(out), dpi=dpi, facecolor="white", bbox_inches="tight")
        plt.close(fig)
        return str(out)
    except Exception:
        try:
            plt.close("all")
        except Exception:
            pass
        return None
