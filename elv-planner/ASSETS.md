# Tài nguyên đi kèm (font, biểu tượng)

Mục này ghi nguồn, phiên bản, mã băm và giấy phép của mọi tệp nhị phân đưa vào mã nguồn. Không hotlink khi chạy.

## Font PDF: DejaVu Sans

Thư mục: `backend/app/assets/fonts/`

| Tệp | Kích thước (byte) | SHA-256 | Phiên bản font |
|---|---|---|---|
| `DejaVuSans.ttf` | 756072 | `3fdf69cabf06049ea70a00b5919340e2ce1e6d02b0cc3c4b44fb6801bd1e0d22` | 2.35 |
| `DejaVuSans-Bold.ttf` | 704128 | `b184b89e3c1075f22f6b71575b6fc20d4972b3cfd3b23322ca6fd596dcaef167` | 2.35 |
| `LICENSE-DejaVu.txt` | 4915 | (văn bản giấy phép, nguyên bản) | |

- **Nguồn:** gói wheel `matplotlib-3.11.2-cp312-cp312-win_amd64.whl` trên PyPI, thư mục `matplotlib/mpl-data/fonts/ttf/`. Đây là bản DejaVu nguyên gốc, không sửa đổi. Tải bằng `pip download matplotlib --no-deps`, rồi giải nén hai tệp trên. Không cài matplotlib vào dự án.
- **Lý do chọn:** có đủ chữ tiếng Việt (ạ ả ấ ầ ... đ, ơ, ư, mọi dấu thanh). Bitstream Vera (Vera.ttf có sẵn trong reportlab) thiếu 49 ký tự tiếng Việt, nên không dùng.
- **Giấy phép:** DejaVu fonts (Bitstream Vera Fonts license, cho phép dùng, nhúng và phân phối kèm phần mềm). Xem `LICENSE-DejaVu.txt`.
- **Cách dùng:** `pdf.py` đăng ký hai tệp này bằng `TTFont`. Reportlab nhúng dạng subset (`/FontFile2`).
- **Kiểm chứng:** mỗi ký tự tiếng Việt có trong cmap (`fontTools`); PDF sinh ra có `DejaVuSans` và `/FontFile2`; trích văn bản PDF cho chuỗi có dấu đúng.

## Không dùng

- Arial và các font Windows khác (`C:\Windows\Fonts`): bản quyền Microsoft, không đưa vào mã nguồn và không dùng trong xuất PDF.
- Thư viện tính công thức Excel (formulas, pycel): không thêm vào `requirements.txt`. Kiểm tra công thức dùng bộ đánh giá nhỏ trong `backend/tests/xlsx_formula_eval.py`.
