"""Bộ bản vẽ CHUẨN (sơ phác) để người có chuyên môn thẩm định.

Gộp trong một DXF (đơn vị mét), mỗi bản vẽ nằm trong một khung A3 có khung tên + tỉ lệ:
  - Mặt bằng từng tầng (1..N)
  - Mặt cắt A-A (cắt dọc theo chiều sâu, thể hiện chiều cao tầng × số tầng, thang, cao độ)
  - Mặt đứng trục mặt tiền (chiều cao tầng × số tầng, cửa/cửa sổ, cao độ, parapet)

Tỉ lệ chọn theo chuẩn (1:50…1:300) sao cho hình vừa khổ A3. Toàn bộ là SƠ PHÁC — chưa thẩm
định, chưa thẩm duyệt PCCC; khung tên ghi rõ điều này để tránh nhầm với hồ sơ thiết kế.
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

from .dxf import _dim_bao, _draw_floor, _ensure_layers, _new_doc, _rect, _slug, _text
from .house import LUU_Y, Layout

# A3 ngang (mm giấy)
A3_W, A3_H = 420.0, 297.0
MARGIN = 10.0
TB_H = 36.0            # chiều cao khung tên (dải đáy)
SCALES = [50, 100, 150, 200, 250, 300, 400, 500]
PARAPET = 0.9         # chiều cao tường mái/parapet (m)

# layer riêng cho mặt cắt / mặt đứng / khung
L_SAN = "KC-SAN"       # sàn/dầm (mặt cắt)
L_MD = "KT-MATDUNG"
L_MC = "KT-MATCAT"
L_COTDO = "COT-DO"     # ký hiệu cao độ
L_KHUNG = "KHUNG-TEN"
L_CUA = "KT-CUA"
L_TEXT = "GHICHU"


def _ensure(doc):
    _ensure_layers(doc)
    extra = [(L_SAN, 6), (L_MD, 7), (L_MC, 7), (L_COTDO, 4), (L_KHUNG, 7), (L_CUA, 6)]
    for name, color in extra:
        if name not in doc.layers:
            doc.layers.add(name, color=color)


def pick_scale(w_m: float, h_m: float, draw_w=372.0, draw_h=235.0) -> int:
    for S in SCALES:
        if w_m * 1000 / S <= draw_w and h_m * 1000 / S <= draw_h:
            return S
    return SCALES[-1]


def _line(msp, x1, y1, x2, y2, layer, lw=None):
    a = {"layer": layer}
    e = msp.add_line((x1, y1), (x2, y2), dxfattribs=a)
    return e


def _cao_do(msp, x, y, text, th, sang_trai=False):
    """Ký hiệu cao độ: tam giác nhỏ + chữ."""
    s = th * 1.4
    try:
        msp.add_lwpolyline([(x, y), (x + (-s if sang_trai else s), y + s),
                            (x + (-s if sang_trai else s), y + s * 0.5)], close=True,
                           dxfattribs={"layer": L_COTDO})
    except Exception:
        pass
    _text(msp, text, x + (-s * 3.2 if sang_trai else s * 3.2), y + s, h=th, layer=L_COTDO,
          align="MIDDLE_CENTER")


# ------------------------------------------------------------------ mặt đứng / mặt cắt

def _mat_dung(msp, ox, oy, layout: Layout, th):
    """Mặt đứng trục mặt tiền: rộng W × cao (so_tang × cao_tang + parapet)."""
    spec = layout.spec
    W, cao, n = layout.W, spec.cao_tang_m, spec.so_tang
    roof = cao * n
    H = roof + PARAPET
    # bao ngoài + đường đất
    _rect(msp, ox, oy, W, H, L_MD)
    _line(msp, ox - 0.6, oy, ox + W + 0.6, oy, L_MD)
    # đường sàn từng tầng
    for k in range(1, n):
        _line(msp, ox, oy + k * cao, ox + W, oy + k * cao, L_SAN)
    _line(msp, ox, oy + roof, ox + W, oy + roof, L_SAN)   # mái
    # tầng trệt: cửa cuốn để xe + cửa đi
    gw = min(W * 0.55, 3.2)
    _rect(msp, ox + 0.3, oy + 0.0, gw, min(2.4, cao - 0.4), L_CUA)
    _text(msp, "CỬA\nĐỂ XE", ox + 0.3 + gw / 2, oy + min(2.4, cao - 0.4) / 2, h=th * 0.9, layer=L_TEXT)
    dw = 0.9
    if ox + 0.3 + gw + 0.3 + dw < ox + W:
        _rect(msp, ox + 0.3 + gw + 0.3, oy, dw, min(2.2, cao - 0.4), L_CUA)
    # cửa sổ các tầng trên
    nwin = max(2, int(W // 2.5))
    ww = min(1.4, W / (nwin + 1))
    for i in range(1, n):
        base = oy + i * cao
        gap = (W - nwin * ww) / (nwin + 1)
        for j in range(nwin):
            x = ox + gap + j * (ww + gap)
            _rect(msp, x, base + 1.0, ww, 1.4, L_CUA)
    # parapet
    _line(msp, ox, oy + H, ox + W, oy + H, L_MD)
    # cao độ bên trái + kích thước bên phải
    for i in range(n + 1):
        y = oy + i * cao
        lbl = "±0.000" if i == 0 else f"+{i * cao:.3f}"
        _cao_do(msp, ox - 0.2, y, lbl, th, sang_trai=True)
        if i < n:
            _dim_bao(msp, ox + W, y, ox + W, y + cao, max(0.8, W * 0.06), th)
    _dim_bao(msp, ox + W, oy, ox + W, oy + roof, max(2.2, W * 0.14), th)   # tổng cao
    _text(msp, "MẶT ĐỨNG TRỤC MẶT TIỀN", ox + W / 2, oy - max(1.5, H * 0.05), h=th * 1.6, layer=L_TEXT)


def _mat_cat(msp, ox, oy, layout: Layout, th):
    """Mặt cắt A-A cắt dọc theo chiều sâu D: rộng D × cao (so_tang × cao_tang + parapet)."""
    spec = layout.spec
    D, cao, n = layout.D, spec.cao_tang_m, spec.so_tang
    roof = cao * n
    H = roof + PARAPET
    stair_run = layout.thang_bo[1]
    # tường biên trái (mặt tiền) / phải (sau)
    _line(msp, ox, oy, ox, oy + H, L_MC)
    _line(msp, ox + D, oy, ox + D, oy + H, L_MC)
    _line(msp, ox - 0.6, oy, ox + D + 0.6, oy, L_MC)       # nền
    # bản sàn từng tầng (nét đậm trên layer sàn)
    for i in range(n + 1):
        y = oy + i * cao
        _line(msp, ox, y, ox + D, y, L_SAN)
    _line(msp, ox, oy + H, ox + D, oy + H, L_MC)            # parapet
    # thang bộ zigzag ở phần sau mỗi tầng
    x0 = ox + D - stair_run
    for i in range(n):
        y0 = oy + i * cao
        _line(msp, x0, y0, ox + D, y0 + cao, L_MC)
    _text(msp, "THANG", x0 + stair_run / 2, oy + cao * 0.5, h=th * 0.9, layer=L_TEXT)
    # nhãn tầng + cao độ + kích thước
    for i in range(n + 1):
        y = oy + i * cao
        lbl = "±0.000" if i == 0 else f"+{i * cao:.3f}"
        _cao_do(msp, ox - 0.2, y, lbl, th, sang_trai=True)
        if i < n:
            _text(msp, f"TẦNG {i + 1}", ox + 0.6, y + cao / 2, h=th, layer=L_TEXT, align="MIDDLE_LEFT")
            _dim_bao(msp, ox + D, y, ox + D, y + cao, max(0.8, D * 0.05), th)
    _dim_bao(msp, ox + D, oy, ox + D, oy + roof, max(2.2, D * 0.11), th)
    _dim_bao(msp, ox, oy, ox + D, oy, -max(1.0, D * 0.04), th)         # bề sâu
    _text(msp, "MẶT CẮT A–A", ox + D / 2, oy - max(1.5, H * 0.05), h=th * 1.6, layer=L_TEXT)


# ------------------------------------------------------------------ khung A3 + khung tên

def _khung_ten(msp, sx, sy, f, S, ten_bv, ty_le_txt, so_hieu, tong_so, layout: Layout, th):
    """Vẽ khung A3 (viền + lề) và khung tên ở dải đáy. f = mét-mô-hình / mm-giấy = S/1000."""
    W3, H3 = A3_W * f, A3_H * f
    # viền ngoài + viền trong
    _rect(msp, sx, sy, W3, H3, L_KHUNG)
    _rect(msp, sx + MARGIN * f, sy + MARGIN * f, W3 - 2 * MARGIN * f, H3 - 2 * MARGIN * f, L_KHUNG)
    # khung tên: hộp góc phải-dưới
    tb_w, tb_h = 185 * f, TB_H * f
    bx0 = sx + (A3_W - MARGIN) * f - tb_w
    by0 = sy + MARGIN * f
    _rect(msp, bx0, by0, tb_w, tb_h, L_KHUNG)
    _line(msp, bx0, by0 + tb_h * 0.5, bx0 + tb_w, by0 + tb_h * 0.5, L_KHUNG)
    _line(msp, bx0 + tb_w * 0.62, by0, bx0 + tb_w * 0.62, by0 + tb_h, L_KHUNG)
    ht = 2.6 * f       # chữ ~2.6mm giấy
    spec = layout.spec
    loai = "Phòng trọ khép kín" if spec.loai_phong == "phong_tro" else "Căn hộ mini"
    _text(msp, "CÔNG TRÌNH: NHÀ Ở CHO THUÊ", bx0 + tb_w * 0.31, by0 + tb_h * 0.75, h=ht, layer=L_KHUNG)
    _text(msp, f"{loai} · đất {spec.rong_lo_m:g}×{spec.sau_lo_m:g} m · {spec.so_tang} tầng",
          bx0 + tb_w * 0.31, by0 + tb_h * 0.25, h=ht * 0.85, layer=L_KHUNG)
    _text(msp, ten_bv, bx0 + tb_w * 0.81, by0 + tb_h * 0.72, h=ht, layer=L_KHUNG)
    _text(msp, f"TL {ty_le_txt}   A3", bx0 + tb_w * 0.81, by0 + tb_h * 0.5 - ht * 0.1, h=ht * 0.9, layer=L_KHUNG)
    _text(msp, f"{date.today():%d/%m/%Y}  ·  BV {so_hieu}/{tong_so}",
          bx0 + tb_w * 0.81, by0 + tb_h * 0.25, h=ht * 0.8, layer=L_KHUNG)
    # dải lưu ý sơ phác phía trên khung tên
    _text(msp, "SƠ PHÁC — CHƯA THẨM ĐỊNH · chưa thẩm duyệt PCCC (QCVN 06:2022/BXD) · kiểm tra quy hoạch/chỉ giới",
          sx + MARGIN * f + 1 * f, by0 + tb_h + 3 * f, h=2.2 * f, layer=L_TEXT, align="MIDDLE_LEFT")


def _dat_vao_khung(draw_fn, msp, sx, sy, f, w_m, h_m, th):
    """Tính gốc để canh giữa hình (w_m×h_m) trong vùng vẽ của khung A3 rồi gọi draw_fn(ox, oy)."""
    rx0 = sx + MARGIN * f + 6 * f
    rx1 = sx + (A3_W - MARGIN) * f - 6 * f
    ry0 = sy + (MARGIN + TB_H) * f + 8 * f
    ry1 = sy + (A3_H - MARGIN) * f - 10 * f
    ox = rx0 + max(0.0, ((rx1 - rx0) - w_m) / 2)
    oy = ry0 + max(0.0, ((ry1 - ry0) - h_m) / 2)
    draw_fn(ox, oy)


def _build_views(layout: Layout, site=None) -> list[tuple]:
    """Danh sách bản vẽ: (tên, w_m, h_m, hàm vẽ(msp, ox, oy, th))."""
    spec = layout.spec
    W, D = layout.W, layout.D
    H = spec.cao_tang_m * spec.so_tang + PARAPET
    views: list[tuple] = []
    if site is not None:
        from .site import site_view
        views.append(site_view(site))
    for fl in layout.floors:
        views.append((f"MẶT BẰNG {fl.ten}", W, D,
                      (lambda f=fl: (lambda msp, ox, oy, th: _draw_floor(msp, f, ox, layout, th, oy)))()))
    views.append(("MẶT CẮT A–A", D, H, lambda msp, ox, oy, th: _mat_cat(msp, ox, oy, layout, th)))
    views.append(("MẶT ĐỨNG", W, H, lambda msp, ox, oy, th: _mat_dung(msp, ox, oy, layout, th)))
    return views


def build_standard_doc(layout: Layout, scale: int | None = None, site=None):
    """Dựng DXF bộ bản vẽ chuẩn. Trả về (doc, info)."""
    views = _build_views(layout, site)
    max_w = max(v[1] for v in views)
    max_h = max(v[2] for v in views)
    S = scale or pick_scale(max_w, max_h)
    f = S / 1000.0
    ty_le_txt = f"1:{S}"
    th = max(0.12, min(layout.W, layout.D) * 0.012)

    doc = _new_doc()
    _ensure(doc)
    if site is not None:
        from .site import _ensure_site_layers
        _ensure_site_layers(doc)
    msp = doc.modelspace()
    W3, H3 = A3_W * f, A3_H * f
    gap = W3 * 0.08
    cols = 2 if len(views) <= 6 else 3
    tong = len(views)
    for i, (ten, w_m, h_m, draw) in enumerate(views):
        c, r = i % cols, i // cols
        sx = c * (W3 + gap)
        sy = -r * (H3 + gap)
        _khung_ten(msp, sx, sy, f, S, ten, ty_le_txt, i + 1, tong, layout, th)
        _dat_vao_khung(lambda ox, oy, draw=draw: draw(msp, ox, oy, th), msp, sx, sy, f, w_m, h_m, th)
    info = {"ty_le": ty_le_txt, "scale": S, "so_ban_ve": tong, "kho_giay": "A3"}
    return doc, info


def draw_standard_dxf(layout: Layout, out: str | Path, scale: int | None = None, site=None) -> tuple[str, dict]:
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    doc, info = build_standard_doc(layout, scale, site)
    doc.saveas(out)
    return str(out), info


def render_sheet_pngs(layout: Layout, out: str | Path, scale: int | None = None, dpi: int = 160,
                      site=None) -> str | None:
    """Render toàn bộ bộ bản vẽ chuẩn thành một ảnh PNG để xem nhanh. None nếu không render được."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from ezdxf.addons.drawing import Frontend, RenderContext
        from ezdxf.addons.drawing.matplotlib import MatplotlibBackend
    except Exception:
        return None
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    doc, _ = build_standard_doc(layout, scale, site)
    msp = doc.modelspace()
    try:
        fig = plt.figure(figsize=(16, 12))
        ax = fig.add_axes([0, 0, 1, 1])
        ax.set_facecolor("white")
        fig.patch.set_facecolor("white")
        Frontend(RenderContext(doc), MatplotlibBackend(ax)).draw_layout(msp, finalize=True)
        fig.savefig(str(out), dpi=dpi, facecolor="white")
        plt.close(fig)
        return str(out)
    except Exception:
        try:
            plt.close("all")
        except Exception:
            pass
        return None
