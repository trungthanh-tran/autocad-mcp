# 4. Hướng dẫn sử dụng

[← Mục lục tài liệu](README.md) · Trước: [2. Kết nối client](2-ket-noi-client.md) · Tiếp: [5. Kho, tiêu chuẩn, skill](5-kho-tieu-chuan-skill.md)

Bạn không cần biết Python, JSON hay tên tool. Mô tả việc cần làm bằng tiếng Việt trong ô chat; LLM sẽ hiểu, tự chọn tool
(tên tool bằng tiếng Anh, ví dụ `pdf_to_dwg`, `view_screenshot`), tự điền tham số và gọi MCP. MCP mới là phần thật sự đọc/sửa
bản vẽ.

## Bắt đầu nhanh

1. Đã cài và kết nối MCP ([1](1-cai-dat.md), [2](2-ket-noi-client.md)).
2. Muốn sửa trực tiếp trong AutoCAD: mở AutoCAD trước.
3. Đặt file DWG/PDF trong thư mục dự án (thuộc `DWG_MCP_ALLOWED_ROOTS`) hoặc đưa đường dẫn đầy đủ.
4. Gõ yêu cầu. Ví dụ:

> Đọc file `D:\DuAn\mat-bang.pdf`, dựng thành DWG A1 ngang, tách layer tường, cột, cửa, nội thất, kích thước và ghi chú.
> Lưu thành `D:\DuAn\mat-bang_semantic.dwg`. Sau đó kiểm tra lại kích thước và chụp ảnh kết quả.

## Viết yêu cầu tốt

Nên nêu:

- File nguồn và file đích.
- Muốn đọc, kiểm tra, sửa hay tạo mới.
- Khổ giấy, tỷ lệ, đơn vị, hướng giấy nếu liên quan.
- Layer cần tạo hoặc cần giữ nguyên.
- Có được ghi đè file gốc không. Mặc định **không ghi đè**.
- Có muốn chụp ảnh trước/sau, xuất báo cáo không.

Mẫu:

> Làm [công việc] trên file [đường dẫn]. Giữ nguyên file gốc, lưu kết quả vào [đường dẫn đích]. Dùng đơn vị [mm/m],
> khổ [A1/A3], tách layer [danh sách]. Kiểm tra [nội dung] và báo lỗi trước khi kết thúc.

## Quy trình cho mọi lần sửa bản vẽ

1. **Khoanh phạm vi** — tên file, layout, khu vực, trục hoặc handle.
2. **Đọc trước** — units, extents, layer, entity.
3. **Chụp trước** — toàn bản vẽ hoặc một vùng.
4. **Nêu thay đổi** — đối tượng nào, đổi gì, layer nào, kích thước nào.
5. **Xác nhận trước khi ghi** — với xoá, đổi hàng loạt, ghi đè: yêu cầu LLM liệt kê đối tượng và hỏi lại.
6. **Sửa trong transaction** — nhiều bước thì tạo checkpoint để rollback được.
7. **Chụp sau và kiểm tra** — chụp lại đúng vùng, chạy `drawing_diff`, `validation_check`, `view_render_report`.
8. **Lưu bản mới** — nói rõ đường dẫn.

```text
Mở D:\DuAn\mat-bang.dwg, đọc units, layout, layer và extents trước. Chụp vùng trục A-B/1-2.
Tách tường, cửa và dimension thành layer riêng. Không đoán đối tượng mờ; đưa vào danh sách REVIEW.
Tạo checkpoint, sửa, chụp lại, báo handle đã đổi và lưu thành bản mới.
```

### Sửa từng phần bằng ảnh

- Nói **tên vùng**: "phòng vệ sinh góc Đông Bắc", "khu trục A-B/1-2".
- Chưa đủ thì nói **toạ độ góc**, hoặc yêu cầu LLM dùng `view_zoom_window`.
- Cần chính xác: yêu cầu ảnh có handle (`view_screenshot` với `overlay_handles=true`), rồi nói "sửa handle `AB12`".
- Nhiều khu vực: xử lý từng vùng, chụp sau mỗi vùng.

## Công việc thường dùng

| Công việc | Mẫu câu |
|---|---|
| PDF → DWG | Chuyển `D:\DuAn\sheet.pdf` sang `D:\DuAn\sheet.dwg`. Khổ A1, đúng hướng bản vẽ, tách layer kiến trúc, giữ đủ text và kích thước. Chụp trước và sau. |
| Đọc, thống kê | Đọc `D:\DuAn\existing.dwg`, thống kê đối tượng và layer, xác định tường, cột, cửa, nội thất, dim, text. Không sửa file. |
| Tách layer | Tách thành `A-WALL`, `A-COLS`, `A-DOOR`, `A-FURN`, `A-DIMS`, `A-TEXT`, `A-HATCH`. Chưa rõ chuẩn Việt Nam hay quốc tế thì hỏi tôi. |
| Áp dụng chuẩn layer | Áp dụng chuẩn layer Việt Nam cho bản vẽ nhà. / Áp dụng chuẩn NCS quốc tế cho bản vẽ cầu. |
| Sửa bản vẽ | Mở `plan.dwg`, chụp hiện trạng, sửa các dim sai và đưa cửa về đúng layer. Lưu `plan_fixed.dwg`, chụp sau, báo danh sách thay đổi. |
| Kiểm tra | Kiểm tra theo chuẩn kiến trúc: layer, đơn vị, tỷ lệ, text, dim, đối tượng trùng, đường hở, khung tên. Phân loại Error/Warning/Info. Không tự sửa. |
| Bóc khối lượng | Bóc tường, cửa, sàn, thiết bị. Hiện công thức, đơn vị, layer nguồn, độ tin cậy; đối tượng không chắc đưa vào danh sách cần xác nhận. Xuất Excel. |
| Vẽ mới | Vẽ mặt bằng WC 3500 x 5200 mm, tường 200 mm, bố trí thiết bị, dim và text, layer kiến trúc, khung A1, lưu DWG mới. |
| Cơ khí, P&ID | Tạo bản vẽ cơ khí/P&ID theo mô tả, dùng layer và ký hiệu đúng ngành. Chưa có tiêu chuẩn thì hỏi trước. |
| Dọn dẹp | Tìm đối tượng hình học trùng nhau. Chưa xoá; trả layer, handle, toạ độ và đề xuất nhóm nên xoá để tôi xác nhận. |
| Lưu, dọn file tạm | Chuyển PDF thành DWG, lưu kết quả, xoá DXF và file tạm nhưng giữ PDF nguồn. |
| Đào đắp (cầu đường) | Bóc đào đắp file trắc ngang `D:\DuAn\tn.dwg` ra Excel. Chỗ nào không rõ thì hỏi tôi. |
| Thống kê thép | Thống kê thép bản vẽ trụ T1 theo đường kính, đối chiếu với bảng thống kê trên bản vẽ nếu có. |
| Kiểm tra trước | Kiểm tra sức khoẻ bản vẽ này trước khi bóc: xref, đơn vị, layer, đối tượng lỗi. Không sửa gì. |
| Kết cấu, PCCC | Kiểm tra sơ bộ lối thoát nạn, cửa thoát, hành lang, cầu thang, ký hiệu PCCC. Thiếu tiêu chuẩn hoặc số người thì hỏi, không tự điền. |
| Sơ phác nhà cho thuê | Sơ phác mặt bằng nhà trọ/căn hộ mini trên đất `5×20 m`, 5 tầng, hố thang máy `2.56 m²`, 2 thang thoát nạn, phòng kỹ thuật PCCC `6 m²`. Xuất DXF, cho tôi diện tích sàn và số phòng. Khoảng lùi và PCCC chưa chắc thì hỏi tôi. |
| Chi phí xây dựng sơ bộ | Ước tính chi phí khu nhà trên theo suất đầu tư mức trung bình (bảng tham khảo), rồi tôi sẽ nhập đơn giá thực `đồng/m²`, báo giá thang máy và PCCC để tính lại. |
| Tài liệu phương án | Lập tài liệu phương án đầy đủ (HTML) cho khu nhà cho thuê trên: mặt bằng, mặt cắt, mặt đứng, diện tích, số phòng và khái toán chi phí, để tôi in trình thẩm định. |

Chuẩn layer: `KT-`, `KC-`, `HT-`, `CAU-` là quy ước Việt Nam (`vn`); `A-`, `C-`, `S-` là NCS quốc tế (`ncs`). Không đủ bằng
chứng thì MCP hỏi lại, không chọn bừa.

```text
Việt Nam: KT-TUONG, KC-COT, HT-MATDUONG, CAU-TRU
NCS:      A-WALL,   S-DECK, C-ROAD,      S-PIER
```

## PDF → DWG: kết quả nhận được

Dùng PDF xuất trực tiếp từ CAD (Plot to PDF). Bản scan hoặc ảnh chụp không có nét vector — MCP sẽ báo, không dựng
được hình.

| Trên PDF | Trong DWG |
|---|---|
| Một nét gấp khúc, khung, hình chữ nhật | Một polyline liền (kín nếu PDF kín), giữ độ dày nét, nét đứt đúng mẫu, màu |
| Chữ, kể cả chữ xoay đứng | TEXT đúng chân chữ và góc; một dòng bị PDF chia mảnh được gộp lại |
| Kích thước (số + đường dim + vạch/mũi tên/đường gióng) | DIMENSION thật, hiện đúng số trên PDF; chữ dạng `25x250=6250` giữ nguyên |
| Nhãn thép có đường dẫn (`S2-D25-250`) | MLEADER (chữ + đường dẫn + chấm/mũi tên là một đối tượng) |
| Dấu, chữ ký, phần ảnh | IMAGE nền trong suốt; file PNG trong thư mục `<tên-file>_anh` cạnh DWG — gửi DWG thì gửi kèm thư mục này |
| Từng hình có tỷ lệ (1:60, 1:100…) | `pdf_to_dwg` mặc định: model space vẽ **1:1 kích thước thật**; layout A1 có khung tên, ghi chú, dấu và một viewport đúng tỷ lệ cho mỗi hình |

Tỷ lệ mỗi hình lấy từ các kích thước trong hình; hình không có kích thước thì lấy từ nhãn `(1:N)` ngay dưới tên
hình. Hình không xác định được tỷ lệ để nguyên ở layout theo khổ giấy. Kết quả trả về có danh sách `views`
(tỷ lệ, nguồn) — kiểm tra lại các hình ghi "nhãn" vì không có kích thước để đối chiếu.

> Chuyển `D:\DuAn\HCDS-cot-thep.pdf` sang DWG, vẽ 1:1. Báo tỷ lệ từng hình, số kích thước dựng được và các hình chưa
> xác định tỷ lệ.

## Nhà cho thuê: sơ phác mặt bằng và chi phí

Hai tool `design_house_plan` và `design_house_cost` dựng nhanh một phương án nhà trọ/căn hộ mini để nghiên cứu.

- **Đầu vào:** kích thước thửa đất, số tầng, diện tích hố thang máy tối thiểu; tuỳ chọn khoảng lùi, bề rộng hành
  lang, số thang thoát nạn, phòng kỹ thuật PCCC, loại phòng (`phong_tro` khép kín | `can_ho` mini), chiều cao tầng.
- **Mặt bằng (DXF, đơn vị mét):** tường ngoài, lõi thang bộ + thang máy + hành lang (lô rộng → hành lang giữa hai
  dãy phòng; lô hẹp → hành lang một bên, một dãy phòng), mỗi phòng có WC và cửa; tầng 1 có chỗ để xe và phòng kỹ
  thuật PCCC. Có các layer `TUONG`, `THANG`, `THANG_MAY`, `HANH_LANG`, `PHONG`, `WC`, `PCCC`… và kích thước bao.
  Mặc định vẽ tầng 1 + 1 tầng điển hình; đặt `ve_tat_ca_tang=true` để vẽ riêng từng tầng 1..N.
- **Ảnh PNG mỗi tầng + ảnh tổng:** kèm theo DXF, tool render mỗi tầng thành `*-01-tang-1-tret.png`… và một **ảnh
  tổng** `*-tong-hop.png` gộp tất cả tầng (tắt bằng `xuat_png=false`).
- **Bộ bản vẽ chuẩn A3 để thẩm định** (`ban_ve_chuan=true`): gộp trong một DXF, mỗi bản vẽ nằm trong **khung A3 có
  khung tên + tỉ lệ** (`ty_le=100` cho 1:100, bỏ trống thì tự chọn vừa khổ): **mặt bằng từng tầng**, **mặt cắt A–A**
  (chiều cao tầng × số tầng, thang, cao độ) và **mặt đứng** (cửa/cửa sổ, cao độ, parapet). Khung tên ghi rõ "SƠ PHÁC
  — CHƯA THẨM ĐỊNH" để kỹ sư/KTS có chứng chỉ rà soát rồi triển khai hồ sơ chính thức.
- **Sơ đồ vị trí (hình bối cảnh)**: khai báo `ten_lo` (vd `LK-1`), `duong_tiep_giap` (vd `{"truoc":"đường nhựa",
  "phai":"đường bê tông"}`) và `lo_lien_ke` (vd `{"trai":"LK-2","sau":"LK-3"}`) để vẽ thửa chủ thể trong khu phân lô:
  đường tiếp giáp, lô liền kề, mũi tên hướng, kích thước mặt tiền/chiều sâu. Là **sơ đồ minh hoạ** — ranh/kích thước
  chính xác theo sổ đỏ/trích lục. Sơ đồ vị trí thành bản vẽ đầu trong bộ chuẩn A3 và một mục trong tài liệu phương án.
  - **Đúng hình thửa**: thửa không vuông (hình thang, có cạnh vát…) thì truyền `dinh_thua` = danh sách đỉnh theo sổ đỏ,
    `[[x,y],…]` mét, gốc góc trước-trái, mặt tiền ở dưới, đi ngược chiều kim đồng hồ. Thửa vẽ đúng đa giác, gắn nhãn
    chiều dài từng cạnh; **footprint nhà là chữ nhật nội tiếp** (ôm cạnh ngắn, dồn về sau), phần vát trước là **sân /
    khoảng lùi**. Bỏ trống `dinh_thua` = vẽ chữ nhật mặt tiền × sâu.
  - **Thang thoát hiểm ngoài nhà**: `thang_ngoai_nha` = `truoc`/`sau`/`trai`/`phai` để vẽ **vị trí sơ phác** thang thoát
    hiểm bám ngoài tường phía đó (đua ra sân/khoảng lùi), làm lối thoát nạn thứ 2 mà không ăn diện tích trong nhà. Chỉ
    là vị trí — buồng thang/bậc/vật liệu chịu lửa/cửa ngăn cháy/cự ly tới ô cửa do **thiết kế PCCC thẩm duyệt**.
- **Dựng mặt bằng HIỆN TRẠNG nhà đã có** (`design_asbuilt_plan`): khác với thiết kế nhà mới — đây là **ghép lại
  nhà đang tồn tại** từ **bảng phòng + số đo** (bạn đo vài mốc thực, AI đọc ảnh từng phòng ước lượng phần còn lại rồi
  **hỏi xác nhận**). Mỗi phòng khai `{ten, x, y, rong, sau, loai?, cua?, chac_chan?}` (toạ độ mét). Phòng `chac_chan=false`
  (mới ước lượng từ ảnh) được đưa vào `can_hoi` để đo lại — **không tự chế số đo**. Xuất DXF + PNG từng tầng + ảnh tổng +
  bộ A3 (mặt bằng/mặt cắt/mặt đứng), đóng dấu **HIỆN TRẠNG — SƠ PHÁC, chưa đo đạc chính xác**; không thay hồ sơ hoàn
  công/kiểm định.
- **Một tool, hai nhánh: thiết kế MỚI và thiết kế LẠI** (`design_nha`):
  - `che_do='moi'`: đất trống → mặt bằng + bộ A3 + khái toán + tài liệu HTML (như `design_house_report`). Thêm tham
    số bố trí qua `tuy_chon` (khoảng lùi, hành lang, số thang, …). Có `gia_thue_phong_thang` thì tính thêm **hoàn vốn**
    (tháng, tính từ khởi công) và **lợi nhuận sau N năm**.
  - `che_do='cai_tao'`: nhà ĐÃ CÓ (bảng phòng như `design_asbuilt_plan`) → so sánh 3 phương án:
    **A** giữ nguyên + bổ sung bắt buộc (PCCC, thang thoát hiểm ngoài nếu thiếu lối thoát thứ 2, sửa nhỏ);
    **B** giữ khung/sàn, phá vách cũ, chia lại phòng khép kín (đo chiều dài vách trên mặt bằng hiện trạng);
    **C** phá dỡ, xây mới (có thể đổi số tầng). Xếp hạng theo **hoàn vốn nhanh nhất**; kèm "hoàn vốn phần đầu tư thêm so
    với A" và chỉ ra nếu phương án **lãi nhiều nhất sau N năm** khác phương án hoàn vốn nhanh nhất.
  - Công thức: doanh thu ròng/tháng R = số phòng × (giá thuê − chi phí vận hành); hoàn vốn = thời gian thi công + vốn /
    R. Chưa tính lãi vay, tỉ lệ lấp đầy, trượt giá.
  - **Không suy diễn**: chưa có giá thuê → **không xếp hạng**. Giá thuê có thể nhập theo phương án
    `{'A':..,'B':..,'C':..}` (phòng B/C có WC riêng thường thuê giá khác). Đơn giá cải tạo, thời gian thi công, PCCC là
    **THAM KHẢO (tin cậy B)** tới khi bạn nhập (`don_gia_cai_tao`, `thoi_gian_thi_cong_thang`, `pccc_dong_m2`). Tường
    chịu lực, vị trí thang mới, số WC giữ lại, phép xây lại/số tầng được phép → `can_hoi`. **Kỹ sư kết cấu phải kiểm
    tra trước khi đục/phá tường.**
- **Tài liệu phương án đầy đủ** (`design_house_report` → file HTML): một trang tự chứa (mở bằng trình duyệt, in PDF)
  gồm thông tin dự án, **sơ đồ vị trí**, phương án bố trí, bảng diện tích, số phòng từng tầng, **hình mặt bằng + bộ
  bản vẽ chuẩn nhúng sẵn**, khái toán chi phí (tin cậy A/B), mục còn cần xác nhận (`can_hoi`), căn cứ pháp lý và lưu
  ý. Kèm xuất DXF bản vẽ chuẩn bên cạnh.
- **Số liệu trả về:** diện tích xây dựng mỗi sàn, tổng diện tích sàn, số phòng từng tầng và tổng số phòng.
- **Chi phí sơ bộ:** tính theo suất đầu tư (đồng/m² sàn quy đổi) + thang máy + PCCC. Mỗi dòng có độ tin cậy: **B** =
  dùng bảng **tham khảo** của tool, **A** = đơn giá bạn tự nhập. Thiếu đơn giá thực → tool hỏi lại, không bịa định mức.
  Truyền `out=<.xlsx>` cho `design_house_cost` để **xuất bảng chi phí ra Excel** (sheet Chi phí tô màu theo tin cậy,
  sheet Thông số, sheet Kiểm soát có căn cứ pháp lý).

> Đây là **sơ phác bố trí khối** để so sánh phương án, **không phải hồ sơ thiết kế**. Khoảng lùi/chỉ giới theo quy
> hoạch địa phương, và số lối thoát nạn, bề rộng hành lang/thang, yêu cầu PCCC phải do KTS/kỹ sư có chứng chỉ triển
> khai và thẩm duyệt theo **QCVN 06:2022/BXD**. Tool để các thông tin này trong `can_hoi` cho tới khi bạn xác nhận.

> Sơ phác nhà cho thuê đất 5×20 m, 5 tầng, hố thang máy 2.56 m², 2 thang thoát nạn; xuất DXF rồi ước tính chi phí
> mức trung bình, sau đó tôi nhập đơn giá thực để tính lại.

## Chụp ảnh

> Chụp ảnh toàn bản vẽ trước và sau khi sửa.

> Chụp riêng vùng mặt bằng tầng 1, vùng khung tên và vùng kích thước bên phải.

LLM phải báo file ảnh, vùng chụp và thay đổi quan sát được. Ảnh chỉ là bằng chứng trực quan; kích thước và QA vẫn kiểm bằng
dữ liệu CAD. Nếu `view_render_report` báo có loại đối tượng không render được, phải kiểm tra lại trong AutoCAD.

Ảnh live trước/sau cần backend COM và AutoCAD đang mở.

## Không suy diễn — chỗ không rõ MCP hỏi lại

MCP chỉ báo những gì đọc được trên bản vẽ và văn bản tiêu chuẩn. Khi dữ liệu không rõ — tỷ lệ hình chỉ có nhãn, nguồn
tỷ lệ mâu thuẫn, `L=` không ghi đơn vị, ghi chú thép lặp ở nhiều chỗ, diện tích nằm giữa hai lý trình, ánh xạ
layer/block chỉ là đề xuất — tool **không tự chọn**: để trống, trả về câu hỏi, và không ghi file/Excel cho tới khi bạn
trả lời. LLM phải hỏi lại bạn đúng câu đó; nếu LLM tự trả lời thay, yêu cầu nó dừng và hỏi.

> Bóc thép bản vẽ này. Chỗ nào không rõ (đơn vị, ghi chú lặp, tỷ lệ) thì hỏi tôi, không tự chọn.

## An toàn

Thao tác phá huỷ (xoá, purge, ghi đè file, lệnh/LISP thô…) luôn dừng lại chờ bạn đồng ý: client hiện hộp
**Đồng ý / Huỷ**, hoặc LLM đưa nội dung sẽ làm và hỏi bạn. Đọc kỹ rồi mới đồng ý — xem
[Cấu hình](3-cau-hinh.md#duyệt-thao-tác-phá-huỷ).


- Luôn lưu sang file mới khi chưa kiểm tra kết quả.
- Không nói "sửa hết cho đúng" khi chưa chỉ rõ chuẩn, phạm vi và file đầu ra.
- Không cho xoá hàng loạt khi chưa có danh sách handle và ảnh trước.
- Kích thước mâu thuẫn phải được báo lại, không tự chọn số lớn/nhỏ hơn.
- PDF raster hoặc kích thước mờ: yêu cầu đánh dấu `REVIEW`, không suy luận.
- Có `Error` thì dừng phát hành cho tới khi xử lý hoặc xác nhận ngoại lệ.
- Kết cấu, chịu lực, PCCC, an toàn công trình: kết quả chỉ là rà soát hỗ trợ; kỹ sư có thẩm quyền phải phê duyệt.

## Báo cáo kết thúc nên có

Yêu cầu LLM trả về:

- File nguồn và file kết quả.
- Số đối tượng/layer đã xử lý, thay đổi chính, handle đã đổi.
- Error, Warning, Info.
- Ảnh trước/sau nếu đã yêu cầu.
- Phần chưa chắc chắn cần kỹ sư xác nhận.

## Tra cứu thêm

- Mọi chức năng theo ngành, kèm câu lệnh mẫu: [6. Danh mục chức năng](6-danh-muc-chuc-nang.md).
- Tiêu chuẩn, skill, bóc khối lượng, mức kết quả: [5. Kho, tiêu chuẩn, skill](5-kho-tieu-chuan-skill.md).
- LLM làm sai: [7. Xử lý sự cố](7-xu-ly-su-co.md#llm-làm-chưa-đúng).
