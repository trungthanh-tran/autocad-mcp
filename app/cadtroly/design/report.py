"""Tài liệu PHƯƠNG ÁN SƠ BỘ nhà ở cho thuê: một file HTML tự chứa để trình bày/thẩm định.

Gộp trong một trang: thông tin dự án, phương án bố trí, bảng diện tích, số phòng từng tầng,
hình mặt bằng + bộ bản vẽ chuẩn (nhúng base64), bảng chi phí (tin cậy A/B), các câu hỏi còn
cần xác nhận (can_hoi), căn cứ pháp lý và lưu ý. Mở bằng trình duyệt, in ra PDF được.

KHÔNG phải hồ sơ thiết kế: toàn bộ là sơ phác để nghiên cứu phương án.
"""
from __future__ import annotations

import base64
import html
from datetime import date
from pathlib import Path

from . import rates
from .dxf import render_overview_png
from .house import LUU_Y, Layout
from .sheets import build_standard_doc, render_sheet_pngs


def _tien(v) -> str:
    try:
        return f"{round(v):,}".replace(",", ".") + " đ"
    except Exception:
        return "—"


def _esc(s) -> str:
    return html.escape(str(s)) if s is not None else ""


def _img_tag(png_path: str | None, caption: str) -> str:
    if not png_path or not Path(png_path).exists():
        return ""
    data = base64.b64encode(Path(png_path).read_bytes()).decode("ascii")
    return (f'<figure><img alt="{_esc(caption)}" src="data:image/png;base64,{data}"/>'
            f"<figcaption>{_esc(caption)}</figcaption></figure>")


_CSS = """
:root{--ink:#1a2230;--mut:#5b6472;--line:#d7dce3;--bg:#fff;--warn:#b54708;--warnbg:#fff7ed;
--a:#1f7a3d;--b:#8a6d00;--head:#0f2b46;}
*{box-sizing:border-box}body{font-family:'Segoe UI',system-ui,Arial,sans-serif;color:var(--ink);
margin:0;background:#eef1f5}main{max-width:900px;margin:24px auto;background:var(--bg);padding:40px 48px;
box-shadow:0 1px 4px rgba(0,0,0,.12)}h1{font-size:22px;margin:0 0 2px}h2{font-size:16px;color:var(--head);
border-bottom:2px solid var(--line);padding-bottom:4px;margin:28px 0 12px}.sub{color:var(--mut);font-size:13px}
table{border-collapse:collapse;width:100%;font-size:13px;margin:6px 0}th,td{border:1px solid var(--line);
padding:6px 9px;text-align:left}th{background:#f3f6fa}td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
.tc{display:inline-block;min-width:18px;text-align:center;border-radius:3px;padding:0 5px;font-weight:600}
.tcA{background:#d7f0dd;color:var(--a)}.tcB{background:#fdf0c3;color:var(--b)}
.warn{background:var(--warnbg);border:1px solid #fed7aa;border-left:4px solid var(--warn);color:#7c3a06;
padding:10px 14px;border-radius:6px;font-size:13px;margin:10px 0}
figure{margin:14px 0;text-align:center}img{max-width:100%;border:1px solid var(--line);border-radius:4px}
figcaption{color:var(--mut);font-size:12px;margin-top:4px}ul.ask{font-size:13px;padding-left:18px}
ul.ask li{margin:4px 0}.foot{color:var(--mut);font-size:11px;margin-top:28px;border-top:1px solid var(--line);
padding-top:10px}.tot td{font-weight:700;background:#f3f6fa}@media print{body{background:#fff}main{box-shadow:none;
margin:0;max-width:none}}
"""


def build_report_html(layout: Layout, cost: dict, *, overview_png=None, sheet_png=None,
                      can_hoi_layout=None, site=None, site_png=None) -> str:
    spec = layout.spec
    dt = layout.dien_tich
    loai = "Phòng trọ khép kín" if spec.loai_phong == "phong_tro" else "Căn hộ mini"
    rows = []

    def tr(k, v):
        rows.append(f"<tr><th>{_esc(k)}</th><td>{v}</td></tr>")

    tr("Loại hình", _esc(loai))
    tr("Thửa đất", f"{spec.rong_lo_m:g} × {spec.sau_lo_m:g} m "
                   f"(= {spec.rong_lo_m * spec.sau_lo_m:g} m²)")
    tr("Khoảng lùi (trước/sau/trái/phải)",
       f"{spec.lui_truoc_m:g} / {spec.lui_sau_m:g} / {spec.lui_trai_m:g} / {spec.lui_phai_m:g} m")
    tr("Diện tích xây dựng", f"{dt['W_xay_dung_m']:g} × {dt['D_xay_dung_m']:g} m = {dt['footprint_m2']:g} m²/sàn")
    tr("Số tầng · chiều cao tầng", f"{spec.so_tang} tầng · {spec.cao_tang_m:g} m")
    tr("Thang máy", f"hố {spec.dien_tich_thang_may_m2:g} m²" if spec.dien_tich_thang_may_m2 else "không")
    tr("Thoát nạn / PCCC", f"{spec.so_thang_thoat_nan} thang thoát nạn · hành lang {spec.rong_hanh_lang_m:g} m · "
                           f"vế thang {spec.rong_ve_thang_m:g} m"
       + (f" · phòng KT PCCC {spec.dien_tich_phong_ky_thuat_pccc_m2:g} m²"
          if spec.dien_tich_phong_ky_thuat_pccc_m2 else ""))
    if site is not None:
        from .site import _CANH_TEN
        giap = ", ".join(f"{_CANH_TEN.get(k, k)} giáp {v}"
                         for k, v in {**site.duong, **site.lan_can}.items())
        tr("Vị trí / lô đất", _esc(f"{site.ten_lo} · {site.dien_tich_m2:g} m² · mặt tiền "
                                   f"{site.mat_tien_m:g} m × sâu {site.chieu_sau_m:g} m" + (f" · {giap}" if giap else "")))
    tr("Phương án bố trí", _esc(layout.kieu_bo_tri))
    info_tbl = "<table>" + "".join(rows) + "</table>"

    # diện tích
    dt_tbl = ("<table><tr><th>Chỉ tiêu</th><th class='num'>Giá trị</th></tr>"
              f"<tr><td>Diện tích xây dựng 1 sàn</td><td class='num'>{dt['footprint_m2']:g} m²</td></tr>"
              f"<tr><td>Tổng diện tích sàn xây dựng</td><td class='num'>{dt['dien_tich_san_xd_m2']:g} m²</td></tr>"
              f"<tr><td>Số phòng tầng 1</td><td class='num'>{dt['so_phong_tang_1']}</td></tr>"
              f"<tr><td>Số phòng tầng điển hình</td><td class='num'>{dt['so_phong_tang_dien_hinh']}</td></tr>"
              f"<tr class='tot'><td>Tổng số phòng cho thuê</td><td class='num'>{dt['tong_so_phong']}</td></tr>"
              f"<tr><td>Diện tích phòng trung bình</td><td class='num'>{dt['dien_tich_phong_tb_m2']:g} m²</td></tr>"
              "</table>")

    # phòng từng tầng
    frows = "".join(f"<tr><td>{_esc(fl.ten)}</td><td class='num'>{fl.so_phong}</td>"
                    f"<td class='num'>{fl.dien_tich_phong_m2:g} m²</td></tr>" for fl in layout.floors)
    floor_tbl = ("<table><tr><th>Tầng</th><th class='num'>Số phòng</th>"
                 f"<th class='num'>DT phòng</th></tr>{frows}</table>")

    # cảnh báo
    warn = "".join(f"<div class='warn'>⚠ {_esc(w)}</div>" for w in layout.canh_bao)

    # chi phí
    crows = ""
    for r in cost["rows"]:
        kl = f"{r.khoi_luong:g} {r.don_vi}" if r.khoi_luong is not None else ""
        crows += (f"<tr><td>{_esc(r.hang_muc)}</td><td class='num'>{kl}</td>"
                  f"<td class='num'>{_tien(r.don_gia) if r.don_gia else ''}</td>"
                  f"<td class='num'>{_tien(r.thanh_tien) if r.thanh_tien is not None else ''}</td>"
                  f"<td><span class='tc tc{r.tin_cay}'>{r.tin_cay}</span></td>"
                  f"<td>{_esc(r.nguon)}</td></tr>")
    cost_tbl = ("<table><tr><th>Hạng mục</th><th class='num'>Khối lượng</th><th class='num'>Đơn giá</th>"
                "<th class='num'>Thành tiền</th><th>TC</th><th>Nguồn</th></tr>" + crows
                + f"<tr class='tot'><td>TỔNG CỘNG</td><td></td><td></td>"
                  f"<td class='num'>{_tien(cost['tong_cong_dong'])}</td><td></td>"
                  f"<td>≈ {_tien(cost['suat_binh_quan_dong_m2'])}/m² sàn</td></tr></table>")

    # hình
    figs = (_img_tag(site_png, f"Sơ đồ vị trí {site.ten_lo if site else ''} (minh hoạ, theo sổ đỏ/trích lục)")
            + _img_tag(overview_png, "Mặt bằng các tầng (sơ phác)")
            + _img_tag(sheet_png, "Bộ bản vẽ chuẩn A3: vị trí · mặt bằng · mặt cắt · mặt đứng"))

    # can_hoi
    asks = (can_hoi_layout or []) + cost.get("can_hoi", [])
    ask_html = ""
    if asks:
        items = "".join(f"<li><b>{_esc(q.get('ma'))}:</b> {_esc(q.get('cau_hoi'))}</li>" for q in asks)
        ask_html = ("<h2>Thông tin cần xác nhận trước khi chốt phương án</h2>"
                    f"<div class='warn'>Không suy diễn: các mục dưới đây tool chưa tự quyết, cần người dùng/KTS xác nhận."
                    f"</div><ul class='ask'>{items}</ul>")

    return f"""<!doctype html><html lang="vi"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Phương án sơ bộ — Nhà ở cho thuê</title><style>{_CSS}</style></head><body><main>
<h1>PHƯƠNG ÁN SƠ BỘ — NHÀ Ở CHO THUÊ</h1>
<div class="sub">{_esc(loai)} · đất {spec.rong_lo_m:g}×{spec.sau_lo_m:g} m · {spec.so_tang} tầng · lập ngày {date.today():%d/%m/%Y}</div>
<div class="warn">{_esc(LUU_Y)}</div>
<h2>1. Thông tin dự án</h2>{info_tbl}
<h2>2. Vị trí khu đất & phương án bố trí</h2>{warn}{figs}
<h2>3. Diện tích</h2>{dt_tbl}
<h2>4. Số phòng theo tầng</h2>{floor_tbl}
<h2>5. Khái toán chi phí xây dựng (sơ bộ)</h2>
<div class="sub">TC = độ tin cậy: <span class="tc tcA">A</span> đơn giá người dùng nhập ·
<span class="tc tcB">B</span> suất đầu tư/đơn giá THAM KHẢO, cần xác nhận.</div>
{cost_tbl}
<div class="warn">{_esc(cost.get('ghi_chu_tham_khao', rates.GHI_CHU_THAM_KHAO))}</div>
{ask_html}
<h2>6. Căn cứ & lưu ý</h2>
<ul class="ask">
<li>Chi phí lập theo phương pháp suất đầu tư; dự toán chính thức theo Nghị định 206/2026/NĐ-CP và định mức
Thông tư 38/2026/TT-BXD, do đơn vị tư vấn có chứng chỉ thực hiện.</li>
<li>Thoát nạn, bề rộng hành lang/thang, số lối thoát và trang bị PCCC phải thẩm duyệt theo QCVN 06:2022/BXD.</li>
<li>Khoảng lùi, mật độ, chiều cao, chỉ giới xây dựng theo quy hoạch và giấy phép của địa phương.</li>
</ul>
<div class="foot">Tài liệu sơ phác do cadtroly lập tự động từ tham số đầu vào — KHÔNG phải hồ sơ thiết kế hay dự
toán được phê duyệt. Cần KTS/kỹ sư có chứng chỉ triển khai và thẩm định.</div>
</main></body></html>"""


def export_report(layout: Layout, cost: dict, out: str | Path, *, scale: int | None = None,
                  can_hoi_layout=None, site=None) -> tuple[str, dict]:
    """Dựng tài liệu phương án HTML (nhúng ảnh). Trả về (đường dẫn, info)."""
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    stem = out.with_suffix("")
    site_png = None
    if site is not None:
        from .site import render_site_png
        site_png = render_site_png(site, stem.with_name(stem.name + "-vi-tri.png"))
    ov = render_overview_png(layout, stem.with_name(stem.name + "-mat-bang.png"))
    sh = render_sheet_pngs(layout, stem.with_name(stem.name + "-ban-ve-chuan.png"), scale=scale, site=site)
    html_text = build_report_html(layout, cost, overview_png=ov, sheet_png=sh, can_hoi_layout=can_hoi_layout,
                                  site=site, site_png=site_png)
    out.write_text(html_text, encoding="utf-8")
    info = build_standard_doc(layout, scale, site)[1]
    return str(out), {"anh_vi_tri": site_png, "anh_mat_bang": ov, "anh_ban_ve_chuan": sh, "ty_le": info.get("ty_le")}


# ----------------------------------------------------------------------------- thiết kế lại (cải tạo)

def _thang(v) -> str:
    return f"{v:g} tháng".replace(".", ",") if v is not None else "—"


def _cost_rows_html(rows) -> str:
    body = "".join(
        f"<tr><td>{_esc(r.hang_muc)}</td>"
        f"<td class='num'>{'' if r.khoi_luong is None else f'{r.khoi_luong:g}'} {_esc(r.don_vi)}</td>"
        f"<td class='num'>{_tien(r.don_gia) if r.don_gia else ''}</td>"
        f"<td class='num'>{_tien(r.thanh_tien) if r.thanh_tien else ''}</td>"
        f"<td><span class='tc tc{r.tin_cay}'>{r.tin_cay}</span></td>"
        f"<td>{_esc(r.nguon)}{' — ' + _esc(r.ghi_chu) if r.ghi_chu else ''}</td></tr>"
        for r in rows if r.thanh_tien)
    tong = sum(r.thanh_tien or 0 for r in rows)
    return ("<table><tr><th>Hạng mục</th><th class='num'>Khối lượng</th><th class='num'>Đơn giá</th>"
            "<th class='num'>Thành tiền</th><th>TC</th><th>Nguồn / ghi chú</th></tr>" + body +
            f"<tr class='tot'><td colspan='3'>Tổng đầu tư</td><td class='num'>{_tien(tong)}</td>"
            "<td></td><td></td></tr></table>")


def _dong_so_sanh(p, kn) -> str:
    la_kn = p.ma == kn
    cls = " class='tot'" if la_kn else ""
    sao = " ★ khuyến nghị" if la_kn else ""
    dt = _tien(p.doanh_thu_thang) if p.doanh_thu_thang is not None else "—"
    them = _thang(p.hoan_von_tang_them_thang) if p.ma != "A" else ""
    ln = _tien(p.loi_nhuan) if p.loi_nhuan is not None else "—"
    return (f"<tr{cls}><td><b>{p.ma}</b> — {_esc(p.ten)}{sao}</td>"
            f"<td class='num'>{p.so_phong}</td><td class='num'>{_thang(p.thi_cong_thang)}</td>"
            f"<td class='num'>{_tien(p.tong_dau_tu)}</td><td class='num'>{dt}</td>"
            f"<td class='num'>{_thang(p.hoan_von_thang)}</td><td class='num'>{them}</td>"
            f"<td class='num'>{ln}</td><td><span class='tc tc{p.tin_cay}'>{p.tin_cay}</span></td></tr>")


def build_cai_tao_html(hien_trang: Layout, kq: dict, *, anh: dict) -> str:
    """Tài liệu so sánh phương án thiết kế lại (HTML tự chứa)."""
    from .asbuilt import LUU_Y_HT
    dt = hien_trang.dien_tich
    n = kq["so_nam_so_sanh"]
    kn = kq.get("khuyen_nghi")
    so_sanh = "".join(_dong_so_sanh(p, kn) for p in kq["phuong_an"])
    chi_tiet = "".join(
        f"<h2>Phương án {p.ma} — {_esc(p.ten)}</h2><p>{_esc(p.mo_ta)}</p>"
        f"<div class='sub'>Số phòng: <b>{p.so_phong}</b> · sàn {p.layout.dien_tich['dien_tich_san_xd_m2']:g} m² · "
        f"bố trí: {_esc(p.layout.kieu_bo_tri)}</div>"
        "<ul class='ask'>" + "".join(f"<li>{_esc(g)}</li>" for g in p.gia_dinh) + "</ul>"
        + _cost_rows_html(p.rows) + _img_tag(anh.get(p.ma), f"Mặt bằng phương án {p.ma}")
        for p in kq["phuong_an"])
    bo_qua = "".join(f"<div class='warn'>Phương án {k}: {_esc(v)}</div>" for k, v in kq.get("bo_qua", {}).items())
    ask = "".join(f"<li>{_esc(h['cau_hoi'])} <i>({_esc(h['tham_so'])})</i></li>" for h in kq["can_hoi"])
    ask_html = (f"<h2>Còn cần bạn xác nhận</h2><ul class='ask'>{ask}</ul>") if ask else ""
    kn_html = f"<div class='warn'><b>Khuyến nghị:</b> {_esc(kq['ly_do'])}</div>" if kq.get("ly_do") else ""
    return f"""<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8">
<title>Phương án thiết kế lại — so sánh hoàn vốn</title><style>{_CSS}</style></head><body><main>
<h1>PHƯƠNG ÁN THIẾT KẾ LẠI (CẢI TẠO) NHÀ CHO THUÊ</h1>
<div class="sub">So sánh theo thời gian hoàn vốn · lập ngày {date.today():%d/%m/%Y} · SƠ PHÁC để chọn phương án,
không phải dự toán</div>
<h2>1. Hiện trạng</h2>
<table><tr><td>Khung nhà</td><td class='num'>{dt['W_xay_dung_m']:g} × {dt['D_xay_dung_m']:g} m</td></tr>
<tr><td>Số tầng</td><td class='num'>{hien_trang.spec.so_tang}</td></tr>
<tr><td>Tổng sàn</td><td class='num'>{dt['dien_tich_san_xd_m2']:g} m²</td></tr>
<tr><td>Số phòng cho thuê</td><td class='num'>{dt['tong_so_phong']}</td></tr></table>
{_img_tag(anh.get('HT'), 'Mặt bằng hiện trạng (dựng lại từ ảnh/số đo)')}
<div class="warn">{_esc(LUU_Y_HT)}</div>
<h2>2. So sánh phương án</h2>
<div class="sub">Hoàn vốn tính từ lúc khởi công = tháng thi công + tổng đầu tư ÷ doanh thu ròng/tháng.
"Phần thêm so với A" = thời gian để khoản chi vượt A (kể cả tiền thuê mất thêm khi thi công lâu hơn) thu hồi bằng
doanh thu tăng thêm. Lợi nhuận sau {n} năm = doanh thu ròng × (12×{n} − tháng thi công) − đầu tư.</div>
<table><tr><th>Phương án</th><th class='num'>Số phòng</th><th class='num'>Thi công</th><th class='num'>Tổng đầu tư</th>
<th class='num'>Doanh thu ròng/tháng</th><th class='num'>Hoàn vốn</th><th class='num'>Hoàn vốn phần thêm so với A</th>
<th class='num'>Lợi nhuận {n} năm</th><th>TC</th></tr>{so_sanh}</table>
{kn_html}{bo_qua}
{chi_tiet}
{ask_html}
<h2>Căn cứ & lưu ý</h2>
<ul class="ask"><li>{_esc(kq['ghi_chu'])}</li>
<li>Thoát nạn, PCCC thẩm duyệt theo QCVN 06:2022/BXD; cải tạo/xây lại theo giấy phép và quy hoạch địa phương.</li>
<li>{_esc(LUU_Y)}</li></ul>
<div class="foot">Tài liệu sơ phác do cadtroly lập tự động — KHÔNG phải hồ sơ thiết kế, khảo sát kết cấu hay dự toán
được phê duyệt.</div>
</main></body></html>"""


def export_cai_tao_report(hien_trang: Layout, kq: dict, out: str | Path) -> tuple[str, dict]:
    """Xuất tài liệu so sánh + ảnh mặt bằng từng phương án. Trả về (đường dẫn HTML, ảnh)."""
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    stem = out.with_suffix("")
    anh: dict[str, str | None] = {"HT": render_overview_png(hien_trang, stem.with_name(stem.name + "-hien-trang.png"))}
    for p in kq["phuong_an"]:
        anh[p.ma] = anh["HT"] if p.layout is hien_trang else render_overview_png(
            p.layout, stem.with_name(stem.name + f"-phuong-an-{p.ma}.png"))
    out.write_text(build_cai_tao_html(hien_trang, kq, anh=anh), encoding="utf-8")
    return str(out), anh
