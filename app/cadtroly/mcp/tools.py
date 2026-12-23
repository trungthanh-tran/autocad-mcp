"""Tool riêng của cadtroly, đăng ký lên server.py (fork U-C4N) qua register(mcp).

  drawing_read / drawing_entities      đọc bản vẽ thành số liệu (reader riêng, ezdxf)
  takeoff_propose/decide/compute/export/run   luồng A bóc khối lượng ra Excel có truy vết
  takeoff_earthwork / takeoff_rebar    cầu đường: đào đắp từ trắc ngang, thống kê thép từ ghi chú
  design_house_plan / design_house_cost  nhà cho thuê: sơ phác mặt bằng ra DXF + ước tính chi phí sơ bộ
  design_asbuilt_plan                  dựng mặt bằng hiện trạng nhà đã có từ ảnh + số đo
  design_nha(che_do='moi'|'cai_tao')   thiết kế mới / thiết kế lại (so phương án A/B/C theo hoàn vốn)
  approval_execute                     chạy thao tác phá huỷ đã được người dùng đồng ý (approval.py)
  check_rulesets / check_run           luồng D kiểm tra theo bộ quy tắc
  knowledge_*                          kho tri thức, skill
Các tool AutoCAD (drawing_open, entity_*, layer_*, system_run_lisp, view_screenshot, transaction_*…)
là của upstream trong server.py, dùng chung lifespan: ctx.lifespan_context có backend + cfg + kho + state.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Annotated

from fastmcp import Context, FastMCP
from fastmcp.exceptions import ToolError

from ..check.engine import check_drawing, load_ruleset, summarize
from ..design import (
    LUU_Y_HT,
    NhaHT,
    PhongHT,
    TangHT,
    cau_hoi_hien_trang,
    compute_layout,
    draw_dxf,
    draw_standard_dxf,
    de_xuat_cai_tao,
    dung_hien_trang,
    estimate_cost,
    export_cai_tao_report,
    export_cost,
    export_report,
    hoan_von,
    layout_questions,
    render_floor_pngs,
    render_overview_png,
    render_sheet_pngs,
)
from ..design.house import LUU_Y as LUU_Y_DESIGN, HouseSpec
from ..design.rates import THOI_GIAN_THI_CONG_THANG
from ..takeoff.calc import compute, stats, takeoff_questions
from ..takeoff.civil import earthwork, rebar, rebar_by_diameter, rebar_questions
from ..takeoff.excel import export_earthwork, export_excel, export_rebar
from ..takeoff.mapper import apply_decision, propose_mapping

log = logging.getLogger("cadtroly")

# Gửi kèm mọi kết quả có câu hỏi: tool không tự quyết chỗ không rõ, LLM cũng không được tự trả lời thay người dùng.
_ASK = ("Còn câu hỏi trong can_hoi. Hỏi người dùng đúng nội dung từng câu, chờ trả lời, rồi gọi lại tool với tham số "
        "tương ứng. Không tự chọn đáp án, không suy từ bản vẽ khác hay kinh nghiệm.")

CADTROLY_TOOL_NAMES = frozenset({
    "drawing_read", "drawing_entities",
    "takeoff_propose", "takeoff_decide", "takeoff_compute", "takeoff_export", "takeoff_run",
    "takeoff_earthwork", "takeoff_rebar",
    "design_house_plan", "design_house_cost", "design_house_report", "design_asbuilt_plan", "design_nha",
    "check_rulesets", "check_run",
    "knowledge_industries", "knowledge_standards", "knowledge_standard_add", "knowledge_standard_delete",
    "knowledge_status", "knowledge_rules_export", "knowledge_rules_import", "knowledge_skills", "knowledge_skill_toggle", "knowledge_skill_add",
    "kho_industries", "kho_standards", "kho_standard_add", "kho_standard_delete",
    "kho_status", "kho_rules_export", "kho_rules_import", "kho_skills", "kho_skill_toggle", "kho_skill_add",
    "approval_execute",
})


def _ctx(ctx: Context) -> dict:
    lc = ctx.lifespan_context if ctx is not None else None
    if not lc or "kho" not in lc:
        raise ToolError("Server chưa sẵn sàng (lifespan).")
    return lc


def _hien_trang(tang, cao_tang_m: float, tuong_day_m: float, ten_nha: str):
    """Bảng phòng (schema design_asbuilt_plan) → (NhaHT, Layout hiện trạng)."""
    try:
        tangs = [TangHT(t.get("ten", f"Tầng {i + 1}"),
                        [PhongHT(p["ten"], float(p["x"]), float(p["y"]), float(p["rong"]), float(p["sau"]),
                                 p.get("loai", "phong"), bool(p.get("cua", False)),
                                 bool(p.get("chac_chan", True))) for p in t.get("phong", [])])
                 for i, t in enumerate(tang or [])]
        nha = NhaHT(tang=tangs, cao_tang_m=cao_tang_m, tuong_day_m=tuong_day_m, ten=ten_nha)
        return nha, dung_hien_trang(nha)
    except (KeyError, ValueError, TypeError, AttributeError) as exc:
        raise ToolError(f"Bảng phòng chưa hợp lệ: {exc}") from exc


# Tham số HouseSpec nhận qua tuy_chon ở chế độ 'moi' (ngoài các tham số chính của design_nha).
_TUY_CHON_MOI = frozenset({
    "lui_truoc_m", "lui_sau_m", "lui_trai_m", "lui_phai_m", "xac_nhan_khoang_lui",
    "rong_hanh_lang_m", "rong_ve_thang_m", "so_thang_thoat_nan",
    "dien_tich_phong_ky_thuat_pccc_m2", "xac_nhan_pccc", "rong_phong_m",
    "tuong_day_m", "cao_tang_m", "de_xe_tang_1",
})
# Tham số de_xuat_cai_tao nhận qua tuy_chon ở chế độ 'cai_tao'.
_TUY_CHON_CAI_TAO = frozenset({
    "so_wc_giu_lai", "xac_nhan_tuong_ngan", "hien_trang_co_2_loi_thoat",
    "rong_hanh_lang_m", "de_xe_tang_1",
})


def register(mcp: FastMCP) -> None:
    """Đăng ký tool cadtroly lên server (server.py của fork gọi hàm này)."""
    # ------------------------------------------------------------------ đọc
    @mcp.tool(tags={"read"}, annotations={"readOnlyHint": True})
    async def drawing_read(path: Annotated[str, "Đường dẫn DXF (DWG cần ODA converter)"],
                           ctx: Context = None) -> dict:
        """Đọc bản vẽ thành số liệu: layer, block, số đối tượng, đơn vị. Không gửi gì đi."""
        st = _ctx(ctx)["state"]
        d = st.drawing(path)
        return d.summary() | {"layers_list": d.layers, "blocks_list": d.block_defs}

    @mcp.tool(tags={"read"}, annotations={"readOnlyHint": True})
    async def drawing_entities(path: str, layer: str | None = None, block: str | None = None,
                               kind: str | None = None, limit: int = 100, ctx: Context = None) -> dict:
        """Liệt kê đối tượng theo layer/block/loại kèm handle, toạ độ, chiều dài, diện tích, text."""
        d = _ctx(ctx)["state"].drawing(path)
        out = []
        for e in d.entities:
            if layer and e.layer != layer:
                continue
            if block and e.block_name != block:
                continue
            if kind and e.dxftype != kind:
                continue
            out.append({"handle": e.handle, "type": e.dxftype, "layer": e.layer, "block": e.block_name,
                        "point": e.point, "length": e.length, "area": e.area, "text": e.text,
                        "attribs": e.attribs or None, "accuracy": e.accuracy})
            if len(out) >= limit:
                break
        return {"count": len(out), "entities": out}

    # --------------------------------------------------------------- takeoff
    @mcp.tool(tags={"takeoff"})
    async def takeoff_propose(path: str, ctx: Context = None) -> dict:
        """Bước 2 luồng A: gom theo layer/block, đề xuất công tác với tin cậy A/B/C. B/C cần kỹ sư quyết."""
        lc = _ctx(ctx)
        st, kho = lc["state"], lc["kho"]
        d = st.drawing(path)
        groups = propose_mapping(d, kho.rules)
        st.groups[st.key(path)] = groups
        kho.log("takeoff", "propose", path=path, stats=stats(groups))
        return {"stats": stats(groups), "groups": [g.to_dict() for g in groups],
                "huong_dan": "Gọi takeoff_decide cho từng nhóm B/C với cong_tac/don_vi/cach_tinh. "
                             "cach_tinh: count|length|area|volume_by_height|area_by_height|skip"}

    @mcp.tool(tags={"takeoff"})
    async def takeoff_decide(path: str, kind: Annotated[str, "layer | block"], name: str, cong_tac: str,
                             don_vi: str, cach_tinh: str, tham_so: dict | None = None,
                             save_rule: Annotated[bool, "Lưu thành quy tắc đơn vị để lần sau tự áp"] = True,
                             ma_dinh_muc: Annotated[str, "Mã hiệu định mức TT 38/2026/TT-BXD, ví dụ do kỹ sư "
                                                         "đọc từ bảng định mức; không tự bịa"] = "",
                             ctx: Context = None) -> dict:
        """Kỹ sư xác nhận ánh xạ một nhóm. Mặc định lưu thành quy tắc đơn vị (không train, chỉ ghi file)."""
        lc = _ctx(ctx)
        st, kho = lc["state"], lc["kho"]
        groups = st.groups.get(st.key(path)) or propose_mapping(st.drawing(path), kho.rules)
        for g in groups:
            if g.kind == kind and g.name == name:
                apply_decision(g, kho.rules, cong_tac=cong_tac, don_vi=don_vi, cach_tinh=cach_tinh,
                               tham_so=tham_so, ma_dinh_muc=ma_dinh_muc, save=save_rule)
                st.groups[st.key(path)] = groups
                kho.log("takeoff", "decide", kind=kind, name=name, cong_tac=cong_tac, saved=save_rule)
                return {"ok": True, "group": g.to_dict(), "rules_total": len(kho.rules.rules)}
        raise ToolError(f"Không có nhóm {kind} '{name}' trong bản vẽ này.")

    @mcp.tool(tags={"takeoff"})
    async def takeoff_compute(path: str, height_m: Annotated[float | None, "Chiều cao tầng (m); bỏ trống = tìm text H="] = None,
                              tru_lo_cua_m3: float = 0.0,
                              chap_nhan_B: Annotated[bool, "Chỉ khi người dùng nói rõ chấp nhận mọi đề xuất B"] = False,
                              ctx: Context = None) -> dict:
        """Bước 3 luồng A: tính khối lượng. Mỗi dòng có nguồn truy vết và tin cậy; thiếu dữ liệu thì để trống."""
        lc = _ctx(ctx)
        st, kho = lc["state"], lc["kho"]
        d = st.drawing(path)
        groups = st.groups.get(st.key(path)) or propose_mapping(d, kho.rules)
        rows = compute(d, groups, height_m=height_m, overrides={"tru_lo_cua": tru_lo_cua_m3}, chap_nhan_B=chap_nhan_B)
        hoi = takeoff_questions(rows)
        return {"can_hoi": hoi, "huong_dan": _ASK if hoi else "", "rows": [{"ma_dinh_muc": r.ma_dinh_muc, "cong_tac": r.cong_tac, "don_vi": r.don_vi,
                          "khoi_luong": r.khoi_luong,
                          "cach_tinh": r.cach_tinh, "nguon": r.nguon, "tin_cay": r.tin_cay,
                          "ghi_chu": r.ghi_chu, "so_handle": len(r.handles)} for r in rows]}

    @mcp.tool(tags={"takeoff"})
    async def takeoff_export(path: str, out: Annotated[str | None, "File .xlsx; bỏ trống = kho/out/<ten>.xlsx"] = None,
                             height_m: float | None = None,
                             chap_nhan_B: Annotated[bool, "Chỉ khi người dùng nói rõ chấp nhận mọi đề xuất B"] = False,
                             xuat_khi_con_hoi: Annotated[bool, "Xuất nháp dù còn câu hỏi (dòng chờ để trống)"] = False,
                             ctx: Context = None) -> dict:
        """Bước 4 luồng A: xuất Excel 4 sheet (Khối lượng, Chi tiết từng handle + lệnh zoom, Ánh xạ, Kiểm soát)."""
        lc = _ctx(ctx)
        st, kho, cfg = lc["state"], lc["kho"], lc["cfg"]
        d = st.drawing(path)
        groups = st.groups.get(st.key(path)) or propose_mapping(d, kho.rules)
        rows = compute(d, groups, height_m=height_m, chap_nhan_B=chap_nhan_B)
        hoi = takeoff_questions(rows)
        if hoi and not xuat_khi_con_hoi:
            return {"ok": False, "excel": None, "can_hoi": hoi, "huong_dan": _ASK, "stats": stats(groups)}
        out_p = Path(out) if out else cfg.kho / "out" / (Path(path).stem + ".xlsx")
        export_excel(d, groups, rows, out_p, meta={"stats": stats(groups)})
        for g in groups:
            if g.rule:
                kho.rules.bump(g.rule)
        kho.log("takeoff", "export", path=path, out=str(out_p))
        return {"ok": True, "excel": str(out_p), "stats": stats(groups), "rows": len(rows)}

    @mcp.tool(tags={"takeoff"})
    async def takeoff_run(path: Annotated[str, "File DXF hoặc thư mục"], height_m: float | None = None,
                          ctx: Context = None) -> dict:
        """Chạy trọn luồng A theo quy tắc đã có. Thư mục → mỗi file một Excel nháp: nhóm B (đề xuất) và C để trống,
        ghi lý do chờ xác nhận; câu hỏi từng file trả về trong can_hoi."""
        lc = _ctx(ctx)
        st, kho, cfg = lc["state"], lc["kho"], lc["cfg"]
        p = Path(path)
        files = sorted(p.glob("*.dxf")) if p.is_dir() else [p]
        results = []
        for f in files:
            try:
                d = st.drawing(str(f))
                groups = propose_mapping(d, kho.rules)
                rows = compute(d, groups, height_m=height_m)
                out_p = cfg.kho / "out" / (f.stem + ".xlsx")
                export_excel(d, groups, rows, out_p, meta={"stats": stats(groups)})
                results.append({"file": str(f), "excel": str(out_p), "stats": stats(groups),
                                "can_hoi": takeoff_questions(rows)})
            except Exception as exc:
                results.append({"file": str(f), "error": str(exc)})
        return {"count": len(results), "results": results}

    # ------------------------------------------------------------ cầu đường
    @mcp.tool(tags={"takeoff"})
    async def takeoff_earthwork(
        path: Annotated[str, "Bản vẽ trắc ngang DXF/DWG (Nova-TDN, bản vẽ tay…)"],
        out: Annotated[str | None, "File .xlsx; bỏ trống = không xuất, chỉ trả số liệu"] = None,
        ma_dinh_muc: Annotated[dict | None, "Mã định mức theo loại: {'dao': '...', 'dap_k95': '...'}"] = None,
        thieu_dien_tich: Annotated[str | None, "Trả lời câu hỏi: 'bang_0' | 'bo_doan'. Chỉ điền theo người dùng"] = None,
        cong_trung: Annotated[bool | None, "Trả lời câu hỏi: cộng hai giá trị cùng loại ở một trắc ngang"] = None,
        gan: Annotated[dict | None, "Trả lời câu hỏi: {handle diện tích: 'Km0+020'}"] = None,
        gan_o_so: Annotated[dict | None, "Trả lời câu hỏi: {handle ô nhãn: handle ô số}"] = None,
        xuat_khi_con_hoi: Annotated[bool, "Xuất Excel nháp dù còn câu hỏi (ô chờ trả lời để trống)"] = False,
        ctx: Context = None,
    ) -> dict:
        """Đào đắp từ trắc ngang: đọc text lý trình (Km0+100) và diện tích (F đào = …, ô 'Diện tích đắp'),
        tính V = (F1+F2)/2 × L giữa hai trắc ngang liền kề. Mỗi số có handle nguồn và tin cậy A/B/C.
        Không suy diễn: chỗ không rõ trả về can_hoi — hỏi người dùng nguyên văn, gọi lại với câu trả lời."""
        lc = _ctx(ctx)
        st, kho = lc["state"], lc["kho"]
        d = st.drawing(path)
        res = earthwork(d, thieu_dien_tich=thieu_dien_tich, cong_trung=cong_trung, gan=gan, gan_o_so=gan_o_so)
        hoi = res["can_hoi"]
        xl = None
        if out and (not hoi or xuat_khi_con_hoi):
            xl = str(export_earthwork(d, res, out, ma_dinh_muc=ma_dinh_muc))
        kho.log("takeoff", "earthwork", path=path, sections=len(res["sections"]), totals=res["totals"], out=xl,
                can_hoi=len(hoi))
        return {
            "can_hoi": hoi,
            "huong_dan": _ASK if hoi else "",
            "totals_m3": {res["names"].get(k, k): v for k, v in res["totals"].items()},
            "chua_du": [res["names"].get(k, k) for k in res.get("incomplete", [])],
            "sections": [{"ly_trinh": s.label, "m": s.station_m, "handle": s.handle, "F_m2": s.areas,
                          "tin_cay": s.tin_cay, "ghi_chu": s.ghi_chu} for s in res["sections"]],
            "segments": res["segments"], "warnings": res["warnings"], "excel": xl,
        }

    @mcp.tool(tags={"takeoff"})
    async def takeoff_rebar(
        path: Annotated[str, "Bản vẽ cốt thép DXF/DWG"],
        out: Annotated[str | None, "File .xlsx; bỏ trống = không xuất"] = None,
        ma_dinh_muc: Annotated[dict | None, "Mã định mức theo đường kính: {'16': '...'}"] = None,
        don_vi_L: Annotated[str | None, "Trả lời câu hỏi: 'mm' | 'm' cho L= không ghi đơn vị"] = None,
        trung_lap: Annotated[str | None, "Trả lời câu hỏi: 'mot_lan' | 'tung_cho' cho ghi chú lặp"] = None,
        xuat_khi_con_hoi: Annotated[bool, "Xuất Excel nháp dù còn câu hỏi (dòng chờ trả lời để trống)"] = False,
        ctx: Context = None,
    ) -> dict:
        """Thống kê thép từ ghi chú 'N1 12Ø16 L=5200' / '6%%c22 L=12.5m' / 'F1-D25-125': số thanh × dài ×
        khối lượng 1 m dài theo Bảng 2 TCVN 1651-2:2018 (thép trơn: TCVN 1651-1:2018, cùng giá trị).
        Không suy diễn: L= không ghi đơn vị, ghi chú lặp ở nhiều chỗ → can_hoi, khối lượng để trống tới khi trả lời."""
        lc = _ctx(ctx)
        st, kho = lc["state"], lc["kho"]
        d = st.drawing(path)
        items = rebar(d, trung_lap=trung_lap, don_vi_L=don_vi_L)
        hoi = rebar_questions(items)
        by_d = rebar_by_diameter(items)
        xl = None
        if out and (not hoi or xuat_khi_con_hoi):
            xl = str(export_rebar(d, items, by_d, out, ma_dinh_muc=ma_dinh_muc))
        kho.log("takeoff", "rebar", path=path, items=len(items), out=xl, can_hoi=len(hoi))
        return {
            "can_hoi": hoi,
            "huong_dan": _ASK if hoi else "",
            "tong_kg": round(sum(g["tong_kg"] for g in by_d.values()), 2),
            "tong_chua_du": any(g["thieu"] for g in by_d.values()),
            "theo_duong_kinh": {f"Ø{k}": v for k, v in by_d.items()},
            "items": [{"so_hieu": i.so_hieu, "d_mm": i.d_mm, "so_thanh": i.so_thanh, "dai_m": i.dai_m,
                       "tong_kg": i.tong_kg, "tin_cay": i.tin_cay, "ghi_chu": i.ghi_chu, "text": i.text,
                       "handles": i.handles} for i in items],
            "excel": xl,
        }

    # ------------------------------------------------------- nhà cho thuê (thiết kế)
    def _build_spec(
        rong_lo_m, sau_lo_m, so_tang, dien_tich_thang_may_m2, loai_phong,
        lui_truoc_m, lui_sau_m, lui_trai_m, lui_phai_m, xac_nhan_khoang_lui,
        rong_hanh_lang_m, rong_ve_thang_m, so_thang_thoat_nan,
        dien_tich_phong_ky_thuat_pccc_m2, xac_nhan_pccc,
        rong_phong_m, tuong_day_m, cao_tang_m, de_xe_tang_1,
    ) -> HouseSpec:
        if loai_phong not in ("phong_tro", "can_ho"):
            raise ToolError("loai_phong phải là 'phong_tro' hoặc 'can_ho'.")
        if rong_lo_m <= 0 or sau_lo_m <= 0 or so_tang < 1:
            raise ToolError("rong_lo_m, sau_lo_m phải > 0 và so_tang ≥ 1.")
        return HouseSpec(
            rong_lo_m=rong_lo_m, sau_lo_m=sau_lo_m, so_tang=int(so_tang),
            dien_tich_thang_may_m2=dien_tich_thang_may_m2, loai_phong=loai_phong,
            lui_truoc_m=lui_truoc_m, lui_sau_m=lui_sau_m, lui_trai_m=lui_trai_m, lui_phai_m=lui_phai_m,
            xac_nhan_khoang_lui=xac_nhan_khoang_lui, rong_hanh_lang_m=rong_hanh_lang_m,
            rong_ve_thang_m=rong_ve_thang_m, so_thang_thoat_nan=int(so_thang_thoat_nan),
            dien_tich_phong_ky_thuat_pccc_m2=dien_tich_phong_ky_thuat_pccc_m2, xac_nhan_pccc=xac_nhan_pccc,
            rong_phong_m=rong_phong_m, tuong_day_m=tuong_day_m, cao_tang_m=cao_tang_m,
            de_xe_tang_1=de_xe_tang_1,
        )

    @mcp.tool(tags={"design"})
    async def design_house_plan(
        rong_lo_m: Annotated[float, "Bề rộng thửa đất, mặt tiền (m)"],
        sau_lo_m: Annotated[float, "Chiều sâu thửa đất (m)"],
        so_tang: Annotated[int, "Số tầng nổi"],
        dien_tich_thang_may_m2: Annotated[float | None, "Diện tích hố thang máy tối thiểu (m²), vd 2.56 (1.6×1.6)"] = None,
        loai_phong: Annotated[str, "phong_tro (phòng trọ khép kín) | can_ho (căn hộ mini)"] = "phong_tro",
        out: Annotated[str | None, "File .dxf; bỏ trống = kho/out/nha-cho-thue.dxf"] = None,
        lui_truoc_m: float = 0.0, lui_sau_m: float = 0.0, lui_trai_m: float = 0.0, lui_phai_m: float = 0.0,
        xac_nhan_khoang_lui: Annotated[bool, "True khi người dùng đã xác nhận khoảng lùi theo quy hoạch"] = False,
        rong_hanh_lang_m: Annotated[float, "Bề rộng hành lang thoát nạn (m)"] = 1.2,
        rong_ve_thang_m: Annotated[float, "Bề rộng một vế thang bộ (m)"] = 1.0,
        so_thang_thoat_nan: Annotated[int, "Số thang bộ thoát nạn (1 hoặc 2)"] = 1,
        dien_tich_phong_ky_thuat_pccc_m2: Annotated[float, "Diện tích phòng bơm/kỹ thuật PCCC ở tầng 1 (m²), 0=không vẽ"] = 0.0,
        xac_nhan_pccc: Annotated[bool, "True khi người dùng đã xác nhận thông số thoát nạn/PCCC theo QCVN 06:2022"] = False,
        rong_phong_m: Annotated[float, "Bề rộng mỗi phòng dọc hành lang (m); 0 = tự theo loại phòng"] = 0.0,
        tuong_day_m: float = 0.2, cao_tang_m: float = 3.3,
        de_xe_tang_1: Annotated[bool, "Tầng 1 dành khoảng mặt tiền để xe"] = True,
        ve_tat_ca_tang: Annotated[bool, "Vẽ riêng từng tầng (1..N); mặc định chỉ tầng 1 + 1 tầng điển hình"] = False,
        ban_ve_chuan: Annotated[bool, "Xuất bộ bản vẽ CHUẨN: mỗi tầng + mặt cắt + mặt đứng trong khung A3 có khung tên "
                                      "và tỉ lệ, để chuyên gia thẩm định (tự vẽ mặt bằng tất cả các tầng)"] = False,
        ty_le: Annotated[int | None, "Tỉ lệ bản vẽ chuẩn, ví dụ 100 cho 1:100; bỏ trống = tự chọn vừa khổ A3"] = None,
        ve_dxf: Annotated[bool, "Xuất file DXF (False = chỉ trả số liệu bố trí)"] = True,
        xuat_png: Annotated[bool, "Xuất kèm ảnh PNG (mỗi tầng + ảnh tổng; bản vẽ chuẩn → ảnh cả bộ)"] = True,
        ctx: Context = None,
    ) -> dict:
        """Sơ phác mặt bằng nhà ở cho thuê từ kích thước đất, số tầng, hố thang máy và yêu cầu thoát nạn/PCCC.

        Bố trí lõi thang bộ + thang máy + hành lang, phòng/căn hộ hai bên (lô hẹp → một dãy), mỗi phòng có WC;
        tầng 1 có chỗ để xe và phòng kỹ thuật PCCC. Xuất DXF (ezdxf, đơn vị mét) + ảnh PNG từng tầng và ảnh tổng.
        ban_ve_chuan=True → bộ bản vẽ chuẩn A3 có khung tên + tỉ lệ: mặt bằng từng tầng, mặt cắt A–A, mặt đứng.
        Không suy diễn: khoảng lùi, kích thước hố thang máy, yêu cầu PCCC chưa xác nhận → trả can_hoi. Kết quả là
        SƠ PHÁC để nghiên cứu phương án, KHÔNG phải hồ sơ thiết kế — phải do KTS/kỹ sư có chứng chỉ triển khai và
        thẩm duyệt PCCC theo QCVN 06:2022/BXD, tuân thủ quy hoạch địa phương."""
        lc = _ctx(ctx)
        st, kho, cfg = lc["state"], lc["kho"], lc["cfg"]
        spec = _build_spec(rong_lo_m, sau_lo_m, so_tang, dien_tich_thang_may_m2, loai_phong,
                           lui_truoc_m, lui_sau_m, lui_trai_m, lui_phai_m, xac_nhan_khoang_lui,
                           rong_hanh_lang_m, rong_ve_thang_m, so_thang_thoat_nan,
                           dien_tich_phong_ky_thuat_pccc_m2, xac_nhan_pccc,
                           rong_phong_m, tuong_day_m, cao_tang_m, de_xe_tang_1)
        try:
            # bản vẽ chuẩn luôn vẽ mặt bằng tất cả các tầng để thẩm định
            layout = compute_layout(spec, tat_ca_tang=ve_tat_ca_tang or ban_ve_chuan)
        except ValueError as exc:
            raise ToolError(str(exc)) from exc
        hoi = layout_questions(spec, layout)
        dxf, pngs, png_tong, ban_ve_info = None, [], None, None
        if ve_dxf:
            out_p = Path(out) if out else cfg.kho / "out" / ("nha-cho-thue-chuan.dxf" if ban_ve_chuan
                                                             else "nha-cho-thue.dxf")
            if ban_ve_chuan:
                dxf, ban_ve_info = draw_standard_dxf(layout, out_p, scale=ty_le)
                if xuat_png:
                    png_tong = render_sheet_pngs(layout, out_p.with_suffix(".png"), scale=ty_le)
            else:
                dxf = str(draw_dxf(layout, out_p))
                if xuat_png:
                    pngs = render_floor_pngs(layout, out_p.with_suffix(""))
                    png_tong = render_overview_png(layout, out_p.with_name(out_p.stem + "-tong-hop.png"))
            st.designs[st.key(out_p)] = layout
        kho.log("design", "house_plan", rong=rong_lo_m, sau=sau_lo_m, tang=so_tang, out=dxf,
                chuan=ban_ve_chuan, png=len(pngs), can_hoi=len(hoi))
        return {
            "can_hoi": hoi,
            "huong_dan": _ASK if hoi else "",
            "luu_y": LUU_Y_DESIGN,
            "dien_tich": layout.dien_tich,
            "canh_bao": layout.canh_bao,
            "kieu_bo_tri": layout.kieu_bo_tri,
            "tang": [{"ten": fl.ten, "so_phong": fl.so_phong, "dien_tich_phong_m2": fl.dien_tich_phong_m2,
                      "cac_khoi": [c.to_dict() for c in fl.rects]} for fl in layout.floors],
            "dxf": dxf,
            "ban_ve_chuan": ban_ve_info,          # {ty_le, scale, so_ban_ve, kho_giay} khi ban_ve_chuan=True
            "png": pngs,                          # ảnh từng tầng (chế độ thường)
            "png_tong_hop": png_tong,             # ảnh tổng (chế độ thường) hoặc ảnh cả bộ bản vẽ chuẩn
            "png_ghi_chu": "" if (not ve_dxf or not xuat_png or png_tong or pngs)
                           else "Không render được PNG (thiếu matplotlib?).",
            "goi_y": "Gọi design_house_cost với cùng kích thước (hoặc plan=<đường dẫn DXF>) để ước tính chi phí; "
                     "truyền out=<.xlsx> để xuất bảng chi phí ra Excel.",
        }

    @mcp.tool(tags={"design"})
    async def design_house_cost(
        plan: Annotated[str | None, "Đường dẫn DXF đã tạo bởi design_house_plan để dùng lại bố trí; "
                                    "bỏ trống thì nhập kích thước bên dưới"] = None,
        out: Annotated[str | None, "File .xlsx để xuất bảng chi phí; bỏ trống = không xuất, chỉ trả số liệu"] = None,
        rong_lo_m: float | None = None, sau_lo_m: float | None = None, so_tang: int | None = None,
        dien_tich_thang_may_m2: float | None = None, loai_phong: str = "phong_tro",
        lui_truoc_m: float = 0.0, lui_sau_m: float = 0.0, lui_trai_m: float = 0.0, lui_phai_m: float = 0.0,
        de_xe_tang_1: bool = True,
        muc_hoan_thien: Annotated[str, "pho_thong | trung_binh | kha | cao_cap (dùng suất đầu tư THAM KHẢO)"] = "trung_binh",
        suat_dau_tu_dong_m2: Annotated[float | None, "Đơn giá xây dựng người dùng nhập (đồng/m² sàn); có thì ưu tiên"] = None,
        co_thang_may: Annotated[bool | None, "Có thang máy không; bỏ trống = theo bố trí (có hố thang)"] = None,
        don_gia_thang_may_dong: Annotated[float | None, "Báo giá thang máy trọn gói (đồng); có thì ưu tiên"] = None,
        tinh_pccc: Annotated[bool, "Tính chi phí hệ thống PCCC"] = True,
        pccc_dong_m2: Annotated[float | None, "Đơn giá PCCC người dùng nhập (đồng/m² sàn)"] = None,
        he_so_mong: Annotated[float | None, "Hệ số quy đổi móng theo footprint; bỏ trống = tham khảo 0.3"] = None,
        he_so_mai: Annotated[float | None, "Hệ số quy đổi mái/tum; bỏ trống = tham khảo 0.3"] = None,
        chi_phi_khac: Annotated[dict | None, "Chi phí khác người dùng thêm {'tên': số_tiền_đồng}"] = None,
        ctx: Context = None,
    ) -> dict:
        """Ước tính chi phí xây dựng SƠ BỘ theo suất đầu tư (đồng/m² sàn) từ bố trí nhà cho thuê.

        Dùng lại bố trí qua plan=<DXF> hoặc nhập kích thước. Số liệu lấy từ bảng THAM KHẢO → tin cậy B, có ghi nguồn;
        người dùng nhập đơn giá của mình → tin cậy A. Thiếu đơn giá thực tế → trả can_hoi (không bịa định mức).
        Dự toán chính thức lập theo NĐ 206/2026/NĐ-CP và định mức TT 38/2026/TT-BXD."""
        lc = _ctx(ctx)
        st, kho = lc["state"], lc["kho"]
        layout = None
        if plan:
            layout = st.designs.get(st.key(plan))
            if layout is None:
                raise ToolError("Chưa có bố trí cho plan này trong phiên. Gọi design_house_plan trước, hoặc nhập kích thước.")
        else:
            if not (rong_lo_m and sau_lo_m and so_tang):
                raise ToolError("Thiếu bố trí: truyền plan=<DXF> hoặc nhập rong_lo_m, sau_lo_m, so_tang.")
            spec = _build_spec(rong_lo_m, sau_lo_m, so_tang, dien_tich_thang_may_m2, loai_phong,
                               lui_truoc_m, lui_sau_m, lui_trai_m, lui_phai_m, True,
                               1.2, 1.0, 1, 0.0, True, 0.0, 0.2, 3.3, de_xe_tang_1)
            try:
                layout = compute_layout(spec)
            except ValueError as exc:
                raise ToolError(str(exc)) from exc
        try:
            res = estimate_cost(layout, muc_hoan_thien=muc_hoan_thien, suat_dau_tu_dong_m2=suat_dau_tu_dong_m2,
                                co_thang_may=co_thang_may, don_gia_thang_may_dong=don_gia_thang_may_dong,
                                tinh_pccc=tinh_pccc, pccc_dong_m2=pccc_dong_m2, he_so_mong=he_so_mong,
                                he_so_mai=he_so_mai, chi_phi_khac=chi_phi_khac)
        except ValueError as exc:
            raise ToolError(str(exc)) from exc
        xl = None
        if out:
            xl = str(export_cost(layout, res, out))
        kho.log("design", "house_cost", tong=res["tong_cong_dong"], muc=muc_hoan_thien,
                out=xl, can_hoi=len(res["can_hoi"]))
        return {
            "can_hoi": res["can_hoi"],
            "huong_dan": _ASK if res["can_hoi"] else "",
            "excel": xl,
            "ghi_chu_tham_khao": res["ghi_chu_tham_khao"],
            "tong_cong_dong": res["tong_cong_dong"],
            "suat_binh_quan_dong_m2": res["suat_binh_quan_dong_m2"],
            "dien_tich_san_m2": res["dien_tich_san_m2"],
            "dien_tich_quy_doi_m2": res["dien_tich_quy_doi_m2"],
            "chi_tiet": [{"hang_muc": r.hang_muc, "khoi_luong": r.khoi_luong, "don_vi": r.don_vi,
                          "don_gia_dong": r.don_gia, "thanh_tien_dong": r.thanh_tien, "tin_cay": r.tin_cay,
                          "nguon": r.nguon, "ghi_chu": r.ghi_chu} for r in res["rows"]],
        }

    @mcp.tool(tags={"design"})
    async def design_house_report(
        rong_lo_m: Annotated[float, "Bề rộng thửa đất (m)"],
        sau_lo_m: Annotated[float, "Chiều sâu thửa đất (m)"],
        so_tang: Annotated[int, "Số tầng nổi"],
        dien_tich_thang_may_m2: float | None = None,
        loai_phong: Annotated[str, "phong_tro | can_ho"] = "phong_tro",
        out: Annotated[str | None, "File .html; bỏ trống = kho/out/phuong-an-nha-cho-thue.html"] = None,
        lui_truoc_m: float = 0.0, lui_sau_m: float = 0.0, lui_trai_m: float = 0.0, lui_phai_m: float = 0.0,
        xac_nhan_khoang_lui: bool = False,
        rong_hanh_lang_m: float = 1.2, rong_ve_thang_m: float = 1.0, so_thang_thoat_nan: int = 1,
        dien_tich_phong_ky_thuat_pccc_m2: float = 0.0, xac_nhan_pccc: bool = False,
        rong_phong_m: float = 0.0, tuong_day_m: float = 0.2, cao_tang_m: float = 3.3, de_xe_tang_1: bool = True,
        ty_le: Annotated[int | None, "Tỉ lệ bản vẽ chuẩn (vd 100); bỏ trống = tự chọn vừa A3"] = None,
        muc_hoan_thien: Annotated[str, "pho_thong | trung_binh | kha | cao_cap"] = "trung_binh",
        suat_dau_tu_dong_m2: float | None = None,
        don_gia_thang_may_dong: float | None = None, pccc_dong_m2: float | None = None,
        he_so_mong: float | None = None, he_so_mai: float | None = None,
        chi_phi_khac: dict | None = None,
        ten_lo: Annotated[str, "Tên lô đất, ví dụ 'LK-1' — có thì vẽ kèm sơ đồ vị trí (hình bối cảnh)"] = "",
        dien_tich_lo_m2: Annotated[float | None, "Diện tích lô theo sổ đỏ/trích lục; bỏ trống = rộng×sâu"] = None,
        duong_tiep_giap: Annotated[dict | None, "Đường giáp theo phía: {'truoc':'đường nhựa','phai':'đường bê tông'}"] = None,
        lo_lien_ke: Annotated[dict | None, "Lô liền kề theo phía: {'trai':'LK-2','sau':'LK-3'}"] = None,
        dinh_thua: Annotated[list | None, "Đỉnh đa giác thửa theo sổ đỏ (mét), [[x,y],...] gốc góc trước-trái, "
                                          "mặt tiền ở dưới, ngược chiều kim đồng hồ — vẽ đúng hình thửa (vd hình thang). "
                                          "Bỏ trống = vẽ chữ nhật mat_tien×sâu"] = None,
        thang_ngoai_nha: Annotated[str, "Vẽ thang thoát hiểm NGOÀI nhà ở phía: 'truoc'/'sau'/'trai'/'phai' "
                                        "(sơ phác vị trí; buồng/bậc/vật liệu do PCCC thẩm duyệt). Bỏ trống = không vẽ"] = "",
        ctx: Context = None,
    ) -> dict:
        """Lập TÀI LIỆU PHƯƠNG ÁN đầy đủ (một file HTML tự chứa, mở bằng trình duyệt / in PDF).

        Gộp: thông tin dự án, phương án bố trí, bảng diện tích, số phòng từng tầng, hình mặt bằng + bộ bản vẽ chuẩn
        (mặt bằng/mặt cắt/mặt đứng, nhúng ảnh), khái toán chi phí (tin cậy A/B), các mục còn cần xác nhận (can_hoi),
        căn cứ pháp lý và lưu ý. Kèm xuất DXF bộ bản vẽ chuẩn bên cạnh. Toàn bộ là SƠ PHÁC — không phải hồ sơ thiết kế;
        đơn giá THAM KHẢO tới khi nhập đơn giá thực; khoảng lùi/PCCC chưa xác nhận → liệt kê trong can_hoi."""
        lc = _ctx(ctx)
        st, kho, cfg = lc["state"], lc["kho"], lc["cfg"]
        spec = _build_spec(rong_lo_m, sau_lo_m, so_tang, dien_tich_thang_may_m2, loai_phong,
                           lui_truoc_m, lui_sau_m, lui_trai_m, lui_phai_m, xac_nhan_khoang_lui,
                           rong_hanh_lang_m, rong_ve_thang_m, so_thang_thoat_nan,
                           dien_tich_phong_ky_thuat_pccc_m2, xac_nhan_pccc,
                           rong_phong_m, tuong_day_m, cao_tang_m, de_xe_tang_1)
        try:
            layout = compute_layout(spec, tat_ca_tang=True)
            res = estimate_cost(layout, muc_hoan_thien=muc_hoan_thien, suat_dau_tu_dong_m2=suat_dau_tu_dong_m2,
                                don_gia_thang_may_dong=don_gia_thang_may_dong, pccc_dong_m2=pccc_dong_m2,
                                he_so_mong=he_so_mong, he_so_mai=he_so_mai, chi_phi_khac=chi_phi_khac)
        except ValueError as exc:
            raise ToolError(str(exc)) from exc
        site = None
        if ten_lo or duong_tiep_giap or lo_lien_ke or dinh_thua:
            from ..design.site import SiteInfo
            dinh = [(float(p[0]), float(p[1])) for p in dinh_thua] if dinh_thua else []
            site = SiteInfo(ten_lo=ten_lo or "Lô đất", dien_tich_m2=dien_tich_lo_m2 or round(rong_lo_m * sau_lo_m, 1),
                            mat_tien_m=rong_lo_m, chieu_sau_m=sau_lo_m,
                            duong=duong_tiep_giap or {}, lan_can=lo_lien_ke or {}, dinh=dinh,
                            xay_rong=layout.W, xay_sau=layout.D, thang_ngoai=thang_ngoai_nha or "")
        hoi_layout = layout_questions(spec, layout)
        out_p = Path(out) if out else cfg.kho / "out" / "phuong-an-nha-cho-thue.html"
        html_path, anh = export_report(layout, res, out_p, scale=ty_le, can_hoi_layout=hoi_layout, site=site)
        dxf_path, bv = draw_standard_dxf(layout, out_p.with_suffix(".dxf"), scale=ty_le, site=site)
        st.designs[st.key(out_p.with_suffix(".dxf"))] = layout
        hoi = hoi_layout + res["can_hoi"]
        kho.log("design", "house_report", tong=res["tong_cong_dong"], out=html_path, can_hoi=len(hoi))
        return {
            "can_hoi": hoi,
            "huong_dan": _ASK if hoi else "",
            "luu_y": LUU_Y_DESIGN,
            "tai_lieu_html": html_path,
            "ban_ve_dxf": dxf_path,
            "ban_ve_chuan": bv,
            "anh": anh,
            "tong_cong_dong": res["tong_cong_dong"],
            "dien_tich": layout.dien_tich,
            "goi_y": "Mở file HTML bằng trình duyệt để xem/in PDF. Nhập đơn giá thực (suat_dau_tu_dong_m2, "
                     "don_gia_thang_may_dong, pccc_dong_m2) và xác nhận khoảng lùi/PCCC để tài liệu chính xác hơn.",
        }

    @mcp.tool(tags={"design"})
    async def design_asbuilt_plan(
        tang: Annotated[list, "Các tầng của nhà ĐÃ CÓ, mỗi tầng = {'ten': 'Tầng 1', 'phong': [ {'ten','x','y',"
                              "'rong','sau', 'loai'?('phong'|'wc'|'hanh_lang'|'thang'|'thang_may'|'de_xe'|'pccc'), "
                              "'cua'?(bool), 'chac_chan'?(bool: false = kích thước mới ước lượng từ ảnh, chưa chắc) } ]}. "
                              "Toạ độ x,y,rộng,sâu tính bằng mét, gốc góc trước-trái mỗi tầng."],
        out: Annotated[str, "Thư mục/đường dẫn xuất (tiền tố). Bỏ trống = kho/out/nha-hien-trang"] = "",
        cao_tang_m: Annotated[float, "Chiều cao tầng (m)"] = 3.3,
        tuong_day_m: Annotated[float, "Bề dày tường (m)"] = 0.2,
        ten_nha: Annotated[str, "Tên nhà/ghi chú"] = "NHÀ HIỆN TRẠNG",
        ban_ve_chuan: Annotated[bool, "Xuất kèm bộ bản vẽ chuẩn A3 (mặt bằng + mặt cắt + mặt đứng)"] = True,
        ty_le: Annotated[int | None, "Tỉ lệ bộ A3 (100 = 1:100); bỏ trống = tự chọn vừa khổ"] = None,
        ctx: Context = None,
    ) -> dict:
        """DỰNG MẶT BẰNG HIỆN TRẠNG (as-built) của nhà ĐÃ CÓ, từ bảng phòng + số đo (không phải thiết kế mới).

        Ghép các phòng (toạ độ, kích thước do người dùng đo + AI ước lượng từ ảnh) thành mặt bằng từng tầng,
        xuất DXF + PNG từng tầng + ảnh tổng + (tuỳ chọn) bộ A3 mặt bằng/mặt cắt/mặt đứng. Phòng nào kích thước
        mới ước lượng từ ảnh (chac_chan=false) → đưa vào can_hoi để người dùng đo xác nhận; KHÔNG tự chế số đo.
        Bản vẽ đóng dấu HIỆN TRẠNG — SƠ PHÁC, chưa đo đạc chính xác; không thay hồ sơ hoàn công/kiểm định."""
        lc = _ctx(ctx)
        st, kho, cfg = lc["state"], lc["kho"], lc["cfg"]
        nha, layout = _hien_trang(tang, cao_tang_m, tuong_day_m, ten_nha)
        tangs = nha.tang

        out_p = Path(out) if out else cfg.kho / "out" / "nha-hien-trang"
        out_p.parent.mkdir(parents=True, exist_ok=True)
        dxf_path = str(draw_dxf(layout, out_p.with_suffix(".dxf")))
        pngs = render_floor_pngs(layout, out_p)
        tong_hop = render_overview_png(layout, out_p.with_name(out_p.name + "-tong-hop.png"))
        bv = None
        if ban_ve_chuan:
            _d, bv = draw_standard_dxf(layout, out_p.with_name(out_p.name + "-A3.dxf"), scale=ty_le)
            render_sheet_pngs(layout, out_p.with_name(out_p.name + "-A3.png"), scale=ty_le)
        hoi = cau_hoi_hien_trang(nha)
        st.designs[st.key(out_p.with_suffix(".dxf"))] = layout
        kho.log("design", "asbuilt_plan", tang=len(tangs), phong=layout.dien_tich["tong_so_phong"],
                out=dxf_path, can_hoi=len(hoi))
        return {
            "can_hoi": hoi,
            "huong_dan": _ASK if hoi else "",
            "luu_y": LUU_Y_HT,
            "ban_ve_dxf": dxf_path,
            "png_tang": pngs,
            "png_tong_hop": tong_hop,
            "ban_ve_chuan": bv,
            "dien_tich": layout.dien_tich,
            "goi_y": "Đây là HIỆN TRẠNG sơ phác. Phòng trong can_hoi cần đo thực rồi gọi lại với kích thước đúng. "
                     "Mở DXF/PNG để xem. Muốn so sánh phương án cải tạo theo chi phí/hoàn vốn → design_nha(che_do='cai_tao').",
        }

    @mcp.tool(tags={"design"})
    async def design_nha(
        che_do: Annotated[str, "'moi' = thiết kế MỚI trên đất trống | 'cai_tao' = thiết kế LẠI nhà đã có, "
                               "so sánh phương án A/B/C theo hoàn vốn"],
        rong_lo_m: Annotated[float | None, "moi: bề rộng thửa (m). cai_tao: thửa cho phương án C "
                                           "(bỏ trống = theo khung nhà hiện trạng)"] = None,
        sau_lo_m: Annotated[float | None, "moi: chiều sâu thửa (m). cai_tao: như trên"] = None,
        so_tang: Annotated[int | None, "moi: số tầng nổi. cai_tao: số tầng XÂY MỚI cho phương án C "
                                       "(bỏ trống = bằng hiện trạng, có hỏi lại)"] = None,
        tang: Annotated[list | None, "cai_tao: bảng phòng hiện trạng — cùng schema với design_asbuilt_plan"] = None,
        gia_thue_phong_thang: Annotated[float | dict | None, "Giá thuê 1 phòng/tháng (đồng). cai_tao có thể nhập "
                                                             "theo phương án {'A':..,'B':..,'C':..}. "
                                                             "Bỏ trống = không tính hoàn vốn, hỏi lại"] = None,
        chi_phi_van_hanh_phong_thang: Annotated[float | None, "Chi phí vận hành/phòng/tháng (đồng)"] = None,
        so_nam_so_sanh: Annotated[int, "Số năm để so lợi nhuận"] = 10,
        phuong_an: Annotated[str, "cai_tao: phương án cần so — tổ hợp của A (giữ nguyên + bổ sung bắt buộc), "
                                  "B (chia lại phòng trong khung cũ), C (phá dỡ, xây mới)"] = "ABC",
        don_gia_cai_tao: Annotated[dict | None, "cai_tao: đơn giá người dùng nhập, khoá như pha_do_vach_m2, "
                                                "xay_vach_m2, wc_tron_goi, dien_nuoc_m2, hoan_thien_m2, sua_nho_m2, "
                                                "thang_ngoai_moi_tang, pha_do_toan_bo_m2 (đồng)"] = None,
        thoi_gian_thi_cong_thang: Annotated[float | dict | None, "Thời gian thi công (tháng). moi: một số; "
                                                                 "cai_tao: {'A':..,'B':..,'C':..}"] = None,
        dien_tich_thang_may_m2: float | None = None,
        loai_phong: Annotated[str, "phong_tro | can_ho"] = "phong_tro",
        muc_hoan_thien: Annotated[str, "pho_thong | trung_binh | kha | cao_cap"] = "trung_binh",
        suat_dau_tu_dong_m2: float | None = None,
        don_gia_thang_may_dong: float | None = None,
        pccc_dong_m2: float | None = None,
        tuy_chon: Annotated[dict | None, "Tham số thêm. moi: lui_truoc_m, lui_sau_m, lui_trai_m, lui_phai_m, "
                                         "xac_nhan_khoang_lui, rong_hanh_lang_m, rong_ve_thang_m, so_thang_thoat_nan, "
                                         "dien_tich_phong_ky_thuat_pccc_m2, xac_nhan_pccc, rong_phong_m, tuong_day_m, "
                                         "cao_tang_m, de_xe_tang_1. cai_tao: so_wc_giu_lai, xac_nhan_tuong_ngan, "
                                         "hien_trang_co_2_loi_thoat, rong_hanh_lang_m, de_xe_tang_1"] = None,
        cao_tang_m: Annotated[float, "cai_tao: chiều cao tầng hiện trạng (m)"] = 3.3,
        tuong_day_m: Annotated[float, "cai_tao: bề dày tường hiện trạng (m)"] = 0.2,
        out: Annotated[str | None, "File .html tài liệu; bỏ trống = kho/out/design-nha-<che_do>.html"] = None,
        ctx: Context = None,
    ) -> dict:
        """THIẾT KẾ NHÀ CHO THUÊ — một tool, hai chế độ.

        che_do='moi': thiết kế mới trên đất trống → mặt bằng + bộ bản vẽ A3 + khái toán + tài liệu HTML; có giá
        thuê thì tính thêm hoàn vốn (tháng, tính từ khởi công) và lợi nhuận sau N năm.
        che_do='cai_tao': nhà ĐÃ CÓ (bảng phòng hiện trạng) → so sánh A giữ nguyên + bổ sung bắt buộc (PCCC, lối
        thoát), B chia lại phòng trong khung cũ, C phá dỡ xây mới; xếp hạng theo HOÀN VỐN NHANH NHẤT, nêu cả
        phương án lãi nhiều nhất nếu khác. Tài liệu HTML so sánh + DXF từng phương án.
        Không suy diễn: thiếu giá thuê → không xếp hạng; đơn giá THAM KHẢO (tin cậy B) tới khi người dùng nhập;
        tường chịu lực, vị trí thang, phép xây lại… → can_hoi. Toàn bộ là SƠ PHÁC, phải do KTS/kỹ sư có chứng
        chỉ triển khai, thẩm duyệt PCCC theo QCVN 06:2022/BXD, kỹ sư kết cấu kiểm tra trước khi đục/phá tường."""
        lc = _ctx(ctx)
        st, kho, cfg = lc["state"], lc["kho"], lc["cfg"]
        tuy_chon = dict(tuy_chon or {})
        if che_do not in ("moi", "cai_tao"):
            raise ToolError("che_do phải là 'moi' (thiết kế mới) hoặc 'cai_tao' (thiết kế lại nhà đã có).")
        hop_le = _TUY_CHON_MOI if che_do == "moi" else _TUY_CHON_CAI_TAO
        sai = sorted(set(tuy_chon) - hop_le)
        if sai:
            raise ToolError(f"tuy_chon không nhận {sai} ở chế độ '{che_do}'. Nhận: {sorted(hop_le)}.")
        out_p = Path(out) if out else cfg.kho / "out" / f"design-nha-{che_do}.html"
        out_p.parent.mkdir(parents=True, exist_ok=True)

        if che_do == "moi":
            if not (rong_lo_m and sau_lo_m and so_tang):
                raise ToolError("Chế độ 'moi' cần rong_lo_m, sau_lo_m, so_tang.")
            if isinstance(gia_thue_phong_thang, dict) or isinstance(thoi_gian_thi_cong_thang, dict):
                raise ToolError("Chế độ 'moi' nhận gia_thue_phong_thang và thoi_gian_thi_cong_thang là MỘT số.")
            g = {k: tuy_chon.get(k, d) for k, d in (
                ("lui_truoc_m", 0.0), ("lui_sau_m", 0.0), ("lui_trai_m", 0.0), ("lui_phai_m", 0.0),
                ("xac_nhan_khoang_lui", False), ("rong_hanh_lang_m", 1.2), ("rong_ve_thang_m", 1.0),
                ("so_thang_thoat_nan", 1), ("dien_tich_phong_ky_thuat_pccc_m2", 0.0), ("xac_nhan_pccc", False),
                ("rong_phong_m", 0.0), ("tuong_day_m", 0.2), ("cao_tang_m", 3.3), ("de_xe_tang_1", True))}
            spec = _build_spec(rong_lo_m, sau_lo_m, so_tang, dien_tich_thang_may_m2, loai_phong,
                               g["lui_truoc_m"], g["lui_sau_m"], g["lui_trai_m"], g["lui_phai_m"],
                               g["xac_nhan_khoang_lui"], g["rong_hanh_lang_m"], g["rong_ve_thang_m"],
                               g["so_thang_thoat_nan"], g["dien_tich_phong_ky_thuat_pccc_m2"], g["xac_nhan_pccc"],
                               g["rong_phong_m"], g["tuong_day_m"], g["cao_tang_m"], g["de_xe_tang_1"])
            try:
                layout = compute_layout(spec, tat_ca_tang=True)
                res = estimate_cost(layout, muc_hoan_thien=muc_hoan_thien, suat_dau_tu_dong_m2=suat_dau_tu_dong_m2,
                                    don_gia_thang_may_dong=don_gia_thang_may_dong, pccc_dong_m2=pccc_dong_m2)
            except ValueError as exc:
                raise ToolError(str(exc)) from exc
            hoi = layout_questions(spec, layout) + res["can_hoi"]
            html_path, anh = export_report(layout, res, out_p, can_hoi_layout=layout_questions(spec, layout))
            dxf_path, bv = draw_standard_dxf(layout, out_p.with_suffix(".dxf"))
            st.designs[st.key(out_p.with_suffix(".dxf"))] = layout
            so_phong = int(layout.dien_tich.get("tong_so_phong", 0))
            t = float(thoi_gian_thi_cong_thang) if thoi_gian_thi_cong_thang is not None \
                else THOI_GIAN_THI_CONG_THANG["C"]
            hv = hoan_von(res["tong_cong_dong"], so_phong, gia_thue_phong_thang,
                          chi_phi_van_hanh_phong_thang, t, so_nam_so_sanh)
            if gia_thue_phong_thang is None:
                hoi.append({"ma": "gia_thue", "cau_hoi": "Giá thuê 1 phòng/tháng (đồng) là bao nhiêu? Cần để tính "
                            "hoàn vốn. Có thể thêm chi phí vận hành/phòng/tháng.",
                            "tham_so": "gia_thue_phong_thang, chi_phi_van_hanh_phong_thang"})
            elif thoi_gian_thi_cong_thang is None:
                hoi.append({"ma": "thoi_gian_thi_cong", "cau_hoi": f"Hoàn vốn đang tính với thời gian thi công "
                            f"THAM KHẢO {t:g} tháng. Thời gian thực tế theo nhà thầu là bao nhiêu tháng?",
                            "tham_so": "thoi_gian_thi_cong_thang"})
            kho.log("design", "nha_moi", tong=res["tong_cong_dong"], phong=so_phong, out=html_path, can_hoi=len(hoi))
            return {
                "che_do": "moi",
                "can_hoi": hoi,
                "huong_dan": _ASK if hoi else "",
                "luu_y": LUU_Y_DESIGN,
                "tai_lieu_html": html_path,
                "ban_ve_dxf": dxf_path,
                "ban_ve_chuan": bv,
                "anh": anh,
                "dien_tich": layout.dien_tich,
                "tong_dau_tu_dong": res["tong_cong_dong"],
                "so_phong": so_phong,
                "thi_cong_thang": t,
                "thi_cong_tin_cay": "A" if thoi_gian_thi_cong_thang is not None else "B",
                "doanh_thu_rong_thang_dong": hv["doanh_thu_rong_thang"],
                "hoan_von_thang": hv["hoan_von_thang"],
                f"loi_nhuan_{so_nam_so_sanh}_nam_dong": hv["loi_nhuan"],
                "goi_y": "Hoàn vốn = thời gian thi công + vốn đầu tư / doanh thu ròng tháng (chưa tính lãi vay, "
                         "tỉ lệ lấp đầy, trượt giá). Nhập đơn giá thực để tin cậy A.",
            }

        # ------------------------------------------------------------ cai_tao
        if not tang:
            raise ToolError("Chế độ 'cai_tao' cần tang = bảng phòng hiện trạng (schema như design_asbuilt_plan).")
        if isinstance(thoi_gian_thi_cong_thang, (int, float)):
            raise ToolError("Chế độ 'cai_tao' nhận thoi_gian_thi_cong_thang theo phương án {'A':..,'B':..,'C':..}.")
        nha, ht = _hien_trang(tang, cao_tang_m, tuong_day_m, "NHÀ HIỆN TRẠNG")
        try:
            kq = de_xuat_cai_tao(
                ht, gia_thue_phong_thang=gia_thue_phong_thang,
                chi_phi_van_hanh_phong_thang=chi_phi_van_hanh_phong_thang, so_nam_so_sanh=so_nam_so_sanh,
                phuong_an=phuong_an, don_gia_cai_tao=don_gia_cai_tao,
                thoi_gian_thi_cong_thang=thoi_gian_thi_cong_thang, pccc_dong_m2=pccc_dong_m2,
                loai_phong=loai_phong, so_tang_moi=so_tang, rong_lo_m=rong_lo_m, sau_lo_m=sau_lo_m,
                dien_tich_thang_may_m2=dien_tich_thang_may_m2, suat_dau_tu_dong_m2=suat_dau_tu_dong_m2,
                muc_hoan_thien=muc_hoan_thien, don_gia_thang_may_dong=don_gia_thang_may_dong, **tuy_chon)
        except ValueError as exc:
            raise ToolError(str(exc)) from exc
        html_path, anh = export_cai_tao_report(ht, kq, out_p)
        dxf = {"HT": str(draw_dxf(ht, out_p.with_name(out_p.stem + "-hien-trang.dxf")))}
        for p in kq["phuong_an"]:
            if p.ma != "A":                       # A giữ nguyên mặt bằng hiện trạng
                pth = out_p.with_name(f"{out_p.stem}-phuong-an-{p.ma}.dxf")
                dxf[p.ma] = str(draw_dxf(p.layout, pth))
                st.designs[st.key(pth)] = p.layout
        hoi = cau_hoi_hien_trang(nha) + kq["can_hoi"]
        kho.log("design", "nha_cai_tao", phuong_an=[p.ma for p in kq["phuong_an"]],
                khuyen_nghi=kq["khuyen_nghi"], out=html_path, can_hoi=len(hoi))
        return {
            "che_do": "cai_tao",
            "can_hoi": hoi,
            "huong_dan": _ASK if hoi else "",
            "luu_y": LUU_Y_HT,
            "tai_lieu_html": html_path,
            "ban_ve_dxf": dxf,
            "anh": anh,
            "hien_trang": {"dien_tich": ht.dien_tich},
            "phuong_an": [p.to_dict() for p in kq["phuong_an"]],
            "bo_qua": kq["bo_qua"],
            "khuyen_nghi": kq["khuyen_nghi"],
            "ly_do": kq["ly_do"],
            "ghi_chu": kq["ghi_chu"],
            "goi_y": "Hoàn vốn nhanh nhất chưa chắc lãi nhiều nhất — xem cột lợi nhuận và 'hoàn vốn phần tăng thêm "
                     "so với A'. Nhập giá thuê theo phương án và đơn giá thực để kết quả tin cậy A.",
        }

    # ----------------------------------------------------------------- check
    @mcp.tool(tags={"check"}, annotations={"readOnlyHint": True})
    async def check_rulesets(ctx: Context = None) -> dict:
        """Liệt kê bộ quy tắc trong kho (tiêu chuẩn đã bóc + chuẩn công ty), kèm hiệu lực và số dòng chờ duyệt."""
        kho = _ctx(ctx)["kho"]
        return {"rulesets": kho.rulesets()}

    @mcp.tool(tags={"check"}, annotations={"readOnlyHint": True})
    async def check_run(path: str, ruleset: Annotated[str, "id bộ quy tắc hoặc đường dẫn .rules.json"],
                        include_unapproved: bool = False, ctx: Context = None) -> dict:
        """Luồng D: rà bản vẽ theo bộ quy tắc. Trả về từng vấn đề kèm điều khoản, handle, vị trí, có tự sửa được không."""
        lc = _ctx(ctx)
        st, kho = lc["state"], lc["kho"]
        rp = Path(ruleset)
        if not rp.exists():
            rp = kho.ruleset_path(ruleset)
            if rp is None:
                raise ToolError(f"Không thấy bộ quy tắc '{ruleset}'. Gọi check_rulesets để xem danh sách.")
        rs = load_ruleset(rp)
        d = st.drawing(path)
        findings = check_drawing(d, rs, only_approved=not include_unapproved)
        kho.log("check", "run", path=path, ruleset=rs.id, **summarize(findings))
        return {"ruleset": rs.id, "summary": summarize(findings), "findings": [f.to_dict() for f in findings]}

    @mcp.tool(name="knowledge_industries", tags={"kho", "check"}, annotations={"readOnlyHint": True})
    async def knowledge_industries(ctx: Context = None) -> dict:
        """Liệt kê danh mục ngành với mã máy và tên tiếng Việt để chọn tiêu chuẩn."""
        return {"industries": _ctx(ctx)["kho"].industries()}

    @mcp.tool(name="knowledge_standards", tags={"kho", "check"}, annotations={"readOnlyHint": True})
    async def knowledge_standards(
        industry: Annotated[str | None, "building, structural, fire, mechanical, pid, architecture, civil hoặc bỏ trống"] = None,
        ctx: Context = None,
    ) -> dict:
        """Liệt kê tiêu chuẩn/rule theo ngành, phiên bản, nguồn và trạng thái duyệt."""
        return {"standards": _ctx(ctx)["kho"].standard_list(industry)}

    @mcp.tool(name="knowledge_standard_add", tags={"kho", "check"})
    async def knowledge_standard_add(
        standard: Annotated[dict, "id, nganh, ten, phien_ban, nguon, hieu_luc và rules"],
        overwrite: Annotated[bool, "Cho phép cập nhật tiêu chuẩn do người dùng đã thêm"] = False,
        ctx: Context = None,
    ) -> dict:
        """Thêm tiêu chuẩn/rule JSON vào kho người dùng; không ghi vào bộ mặc định."""
        kho = _ctx(ctx)["kho"]
        try:
            path = kho.standard_add(standard, overwrite=overwrite)
        except (FileExistsError, ValueError) as exc:
            raise ToolError(str(exc)) from exc
        kho.log("standard", "add", id=standard.get("id"), path=str(path), overwrite=overwrite)
        return {"ok": True, "path": str(path), "standards": kho.standard_list()}

    @mcp.tool(name="knowledge_standard_delete", tags={"kho"})
    async def knowledge_standard_delete(
        standard_id: str,
        confirm: Annotated[bool, "Bắt buộc True để xóa tiêu chuẩn người dùng"] = False,
        ctx: Context = None,
    ) -> dict:
        """Xóa tiêu chuẩn do người dùng thêm; tiêu chuẩn mặc định không thể xóa."""
        if not confirm:
            raise ToolError("Cần confirm=true để xóa tiêu chuẩn.")
        kho = _ctx(ctx)["kho"]
        try:
            path = kho.standard_delete(standard_id)
        except (FileNotFoundError, PermissionError, ValueError) as exc:
            raise ToolError(str(exc)) from exc
        kho.log("standard", "delete", id=standard_id, path=str(path))
        return {"ok": True, "deleted": str(path), "standards": kho.standard_list()}

    # ------------------------------------------------------------------- kho
    @mcp.tool(name="knowledge_status", tags={"kho"}, annotations={"readOnlyHint": True})
    async def knowledge_status(ctx: Context = None) -> dict:
        """Tình trạng kho tri thức và backend AutoCAD."""
        lc = _ctx(ctx)
        b = lc["backend"]
        return lc["kho"].status() | {"backend": getattr(b, "name", None), "backend_error": lc.get("init_error"),
                                     "version": lc["cfg"].version}

    @mcp.tool(name="knowledge_rules_export", tags={"kho"}, annotations={"readOnlyHint": True})
    async def knowledge_rules_export(ctx: Context = None) -> dict:
        """Xuất quy tắc ánh xạ của đơn vị (chỉ quy tắc, không bản vẽ) để chia sẻ."""
        return {"rules": _ctx(ctx)["kho"].rules.export()}

    @mcp.tool(name="knowledge_rules_import", tags={"kho"})
    async def knowledge_rules_import(rules: list[dict], ctx: Context = None) -> dict:
        """Nhập quy tắc ánh xạ từ nơi khác (ghi đè theo pattern)."""
        n = _ctx(ctx)["kho"].rules.import_rules(rules)
        return {"imported": n}

    @mcp.tool(name="knowledge_skills", tags={"kho"}, annotations={"readOnlyHint": True})
    async def knowledge_skills(ctx: Context = None) -> dict:
        """Skill chuyên ngành trong kho/skill (mỗi thư mục một SKILL.md), bật/tắt."""
        return {"skills": _ctx(ctx)["kho"].skills()}

    @mcp.tool(name="knowledge_skill_toggle", tags={"kho"})
    async def knowledge_skill_toggle(name: str, enabled: bool, ctx: Context = None) -> dict:
        """Bật/tắt một skill."""
        _ctx(ctx)["kho"].set_skill(name, enabled)
        return {"ok": True, "skills": _ctx(ctx)["kho"].skills()}

    @mcp.tool(name="knowledge_skill_add", tags={"kho"})
    async def knowledge_skill_add(
        name: Annotated[str, "Tên ASCII kebab-case, ví dụ qa-mep"],
        content: Annotated[str, "Nội dung SKILL.md có YAML frontmatter"],
        overwrite: Annotated[bool, "Cho phép cập nhật skill do người dùng đã tạo"] = False,
        ctx: Context = None,
    ) -> dict:
        """Thêm skill do LLM soạn vào kho người dùng; chỉ ghi SKILL.md, không chạy mã."""
        kho = _ctx(ctx)["kho"]
        try:
            path = kho.add_skill(name, content, overwrite=overwrite)
        except (FileExistsError, ValueError) as exc:
            raise ToolError(str(exc)) from exc
        kho.log("skill", "add", name=name, path=str(path), overwrite=overwrite)
        return {"ok": True, "name": name, "path": str(path), "skills": kho.skills()}

    # Backward-compatible aliases for clients that used the original kho_* names.
    # The knowledge_* names remain canonical and are advertised in new documentation.
    legacy_aliases = {
        "kho_industries": knowledge_industries,
        "kho_standards": knowledge_standards,
        "kho_standard_add": knowledge_standard_add,
        "kho_standard_delete": knowledge_standard_delete,
        "kho_status": knowledge_status,
        "kho_rules_export": knowledge_rules_export,
        "kho_rules_import": knowledge_rules_import,
        "kho_skills": knowledge_skills,
        "kho_skill_toggle": knowledge_skill_toggle,
        "kho_skill_add": knowledge_skill_add,
    }
    for legacy_name, canonical_tool in legacy_aliases.items():
        canonical_name = legacy_name.replace("kho_", "knowledge_", 1)
        mcp.tool(name=legacy_name, description=f"Tương thích cũ; dùng {canonical_name} cho kết nối mới.")(canonical_tool)

    # -------------------------------------------------------------- duyệt
    @mcp.tool(name="approval_execute", tags={"approval"})
    async def approval_execute(
        token: Annotated[str, "Token từ kết quả approval_required, chỉ dùng sau khi người dùng đồng ý"],
        ctx: Context = None,
    ) -> dict:
        """Chạy thao tác phá huỷ đã được người dùng đồng ý, đúng tham số đã xem trước. Token dùng một lần."""
        # ApprovalMiddleware chặn lời gọi này và chạy tool gốc; tới được đây nghĩa là middleware chưa cài.
        raise ToolError("Bước duyệt chưa được cài trên server (ApprovalMiddleware).")

    @mcp.resource("cadtroly://skill/{name}")
    async def skill_text(name: str, ctx: Context = None) -> str:
        """Nội dung SKILL.md của một skill (hướng dẫn cho AI theo ngành)."""
        p = _ctx(ctx)["kho"].skill_path(name)
        return p.read_text(encoding="utf-8") if p else f"Không có skill {name}"

