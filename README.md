# Chess Companion — Stockfish 19

Ứng dụng desktop cho Windows để nhận diện ảnh bàn cờ thành FEN, hiển thị bàn cờ riêng, chơi người-vs-AI hoặc AI-vs-AI bằng Stockfish 19 và quản lý đồng hồ từng bên.

> Ứng dụng không tự điều khiển website cờ vua bên thứ ba. Ảnh được nhập vào ứng dụng để phân tích; các nước đi tự động chỉ diễn ra trên bàn cờ riêng của chương trình.

## Tính năng
- Nạp vị trí từ FEN hoặc nhận diện từ PNG/JPG/WebP.
- Chơi bằng cách click quân rồi click ô đích.
- Stockfish 19 tự tải từ release chính thức khi cần.
- Chọn AI Trắng, AI Đen, AI-vs-AI hoặc không dùng AI.
- Đồng hồ mỗi bên, mặc định 10 phút.
- Nước rõ ràng được xử lý nhanh; vị trí phức tạp được cấp thêm thời gian; đồng hồ thấp làm engine rút ngắn lượt tìm kiếm.

## Cài đặt (Windows 10/11, Python 3.10–3.13)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python app.py
```

Lần đầu nhận diện ảnh, package `chessimg2pos` có thể tải model ONNX. Lần đầu dùng AI, nhấn **Cài / kiểm tra Stockfish 19** trong ứng dụng (hoặc chọn AI rồi Bắt đầu để app tự cài).

Nếu PowerShell chặn kích hoạt môi trường ảo:
```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

## Cách dùng
1. Chọn AI điều khiển: `Đen (AI)` để bạn cầm Trắng, `Trắng (AI)` để bạn cầm Đen, `Cả hai (AI vs AI)` để xem máy tự chơi, hoặc `Không AI`.
2. Đặt số phút mỗi bên, ví dụ `10`.
3. Nhấn **Bắt đầu / tiếp tục**. Khi tới lượt người chơi, click quân rồi click ô đích.
4. Để nạp ảnh, bấm **Chọn ảnh / screenshot…**; kiểm tra bàn cờ và FEN sau nhận diện trước khi bắt đầu.

### Lưu ý với ảnh
Ảnh chỉ thể hiện vị trí quân hiện tại, không xác định chắc quyền nhập thành hoặc trạng thái en-passant theo lịch sử ván. Hãy kiểm tra FEN và chỉnh các trường này khi cần. Model cũng có thể nhầm nếu ảnh mờ, bàn cờ bị che hoặc dùng bộ quân hiếm.

## Cơ chế thời gian
Mỗi lượt engine thăm dò MultiPV ngắn rồi ước lượng độ khó dựa trên số nước hợp lệ, số nước bắt/chiếu, độ chênh giữa các phương án đầu và trạng thái bị chiếu. Nước rõ ràng có thể được xử lý trong khoảng 0.1–0.5 giây; vị trí khó được cấp hàng chục giây; vị trí cực kỳ phức tạp có thể được cấp khoảng 2 phút trong ván 10 phút. Ngân sách giảm theo đồng hồ còn lại, giữ lại một phần thời gian dự phòng. Mức tối đa cấu hình mặc định là 180 giây, nhưng bị giới hạn thêm bởi đồng hồ và ước lượng số nước còn lại. Đây là heuristic, không bảo đảm Stockfish luôn cần hoặc dùng hết thời gian đó; chỉnh trong `core/time_manager.py`.

## Cấu trúc
```text
app.py
core/
  engine_manager.py
  recognition.py
  time_manager.py
tests/
requirements.txt
requirements-dev.txt
engines/                 # Stockfish được tải tại máy; không commit binary
```

## Kiểm thử
```powershell
pip install -r requirements-dev.txt
python -m pytest -q
```

## Upstream
- Stockfish 19: https://github.com/official-stockfish/Stockfish/releases/tag/sf_19
- Stockfish downloads: https://stockfishchess.org/download/
- chessimg2pos: https://pypi.org/project/chessimg2pos/
- python-chess: https://python-chess.readthedocs.io/

Chương trình không đóng gói lại binary Stockfish; engine được tải riêng từ release chính thức.
