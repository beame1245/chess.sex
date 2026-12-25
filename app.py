"""Screen Chess Assistant — observe a monitor, recognize positions, and suggest moves.

The application does not inject mouse/keyboard actions into third-party chess
websites. It provides live analysis and move-quality feedback; use it only in
contexts where analysis assistance is permitted.
"""

from __future__ import annotations

import threading
import time
import tempfile
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk

import chess
import chess.engine

from core.board_tracker import (
    BoardDetection,
    board_from_detection,
    detect_board,
    match_observed_move,
)
from core.engine_manager import find_engine, install_stockfish19
from core.move_evaluator import MoveReview, classify_move
from core.screen_capture import capture_monitor, list_monitors
from core.suggestion import Suggestion, analyze_suggestion


class ScreenChessAssistant:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Screen Chess Assistant — Stockfish 19")
        self.root.geometry("1120x820")
        self.root.minsize(980, 700)

        self.monitors: list[dict[str, int]] = []
        self.monitor_var = tk.StringVar(value="Màn hình 1")
        self.turn_var = tk.StringVar(value="Trắng")
        self.castling_var = tk.StringVar(value="-")
        self.minutes_var = tk.StringVar(value="10")
        self.interval_var = tk.StringVar(value="1.5")
        self.fen_var = tk.StringVar(value="")
        self.status_var = tk.StringVar(value="Chưa quan sát. Chọn màn hình rồi nhấn Bắt đầu.")
        self.position_var = tk.StringVar(value="Chưa nhận diện bàn cờ.")
        self.suggestion_var = tk.StringVar(value="Chưa có gợi ý.")
        self.eval_var = tk.StringVar(value="—")
        self.depth_var = tk.StringVar(value="—")
        self.think_var = tk.StringVar(value="—")
        self.move_quality_var = tk.StringVar(value="Chưa có nước đi mới để đánh giá.")
        self.lines_var = tk.StringVar(value="Các phương án tốt nhất sẽ xuất hiện ở đây.")
        self.white_clock_var = tk.StringVar(value="10:00")
        self.black_clock_var = tk.StringVar(value="10:00")
        self.orientation_var = tk.StringVar(value="Hướng bàn: chưa rõ")
        self.confidence_var = tk.StringVar(value="Độ tin cậy: —")
        self.engine_var = tk.StringVar(value="Stockfish 19: chưa kiểm tra")

        self.board: chess.Board | None = None
        self._previous_board: chess.Board | None = None
        self._pending_review: tuple[chess.Board, chess.Move] | None = None
        self._last_placement: str | None = None
        self._last_detection: BoardDetection | None = None
        self._engine_path: Path | None = find_engine()

        self._watching = False
        self._stop_event = threading.Event()
        self._monitor_thread: threading.Thread | None = None
        self._analysis_running = False
        self._analysis_lock = threading.Lock()
        self._new_position_waiting = False
        self._resync_required = False

        self.remaining = {chess.WHITE: 600.0, chess.BLACK: 600.0}
        self._clock_last_tick = time.monotonic()
        self._last_capture_path = Path(tempfile.gettempdir()) / "screen-chess-assistant.png"

        self._build_ui()
        self._refresh_monitors()
        self._draw_clocks()
        self.root.after(100, self._heartbeat)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        outer = ttk.Frame(self.root, padding=14)
        outer.pack(fill="both", expand=True)

        header = ttk.Frame(outer)
        header.pack(fill="x", pady=(0, 10))
        ttk.Label(header, text="SCREEN CHESS ASSISTANT", font=("Segoe UI", 20, "bold")).pack(side="left")
        ttk.Label(header, text="Live screen recognition · Stockfish 19", font=("Segoe UI", 10)).pack(side="right")

        monitor_box = ttk.LabelFrame(outer, text="1. Chọn màn hình và bắt đầu quan sát", padding=10)
        monitor_box.pack(fill="x", pady=(0, 10))

        ttk.Label(monitor_box, text="Màn hình:").grid(row=0, column=0, sticky="w")
        self.monitor_combo = ttk.Combobox(
            monitor_box, textvariable=self.monitor_var, state="readonly", width=18
        )
        self.monitor_combo.grid(row=0, column=1, padx=(6, 14), sticky="w")
        ttk.Button(monitor_box, text="Làm mới danh sách", command=self._refresh_monitors).grid(row=0, column=2, padx=4)
        ttk.Label(monitor_box, text="Chu kỳ quét (giây):").grid(row=0, column=3, padx=(18, 4), sticky="e")
        ttk.Entry(monitor_box, textvariable=self.interval_var, width=7).grid(row=0, column=4, sticky="w")
        ttk.Button(monitor_box, text="BẮT ĐẦU QUAN SÁT", command=self.start_watching).grid(row=0, column=5, padx=(18, 4))
        ttk.Button(monitor_box, text="DỪNG", command=self.stop_watching).grid(row=0, column=6, padx=4)
        ttk.Button(monitor_box, text="Chụp / quét ngay", command=self.scan_once).grid(row=0, column=7, padx=4)

        setup = ttk.LabelFrame(outer, text="2. Đồng bộ vị trí ban đầu", padding=10)
        setup.pack(fill="x", pady=(0, 10))
        ttk.Label(setup, text="Lượt đi khi nhận diện lần đầu:").grid(row=0, column=0, sticky="w")
        ttk.Combobox(setup, textvariable=self.turn_var, state="readonly", values=("Trắng", "Đen"), width=10).grid(row=0, column=1, padx=5, sticky="w")
        ttk.Label(setup, text="Quyền nhập thành:").grid(row=0, column=2, padx=(16, 4), sticky="e")
        ttk.Entry(setup, textvariable=self.castling_var, width=9).grid(row=0, column=3, sticky="w")
        ttk.Label(setup, text="Ví dụ: KQkq hoặc -").grid(row=0, column=4, padx=6, sticky="w")
        ttk.Label(setup, text="Thời gian còn lại mỗi bên (phút):").grid(row=1, column=0, sticky="w", pady=(8, 0))
        ttk.Entry(setup, textvariable=self.minutes_var, width=10).grid(row=1, column=1, padx=5, sticky="w", pady=(8, 0))
        ttk.Label(setup, text="FEN đầy đủ (không bắt buộc):").grid(row=2, column=0, sticky="w", pady=(8, 0))
        ttk.Entry(setup, textvariable=self.fen_var).grid(row=2, column=1, columnspan=4, sticky="ew", padx=5, pady=(8, 0))
        ttk.Button(setup, text="Nạp FEN / đồng bộ lại", command=self.resync_from_fen).grid(row=2, column=5, padx=6, pady=(8, 0))
        setup.columnconfigure(4, weight=1)

        body = ttk.Frame(outer)
        body.pack(fill="both", expand=True)

        left = ttk.Frame(body)
        left.pack(side="left", fill="both", expand=True, padx=(0, 8))
        right = ttk.Frame(body)
        right.pack(side="left", fill="both", expand=True, padx=(8, 0))

        clocks = ttk.LabelFrame(left, text="Đồng hồ theo dõi", padding=12)
        clocks.pack(fill="x", pady=(0, 10))
        ttk.Label(clocks, text="Trắng", font=("Segoe UI", 10, "bold")).grid(row=0, column=0, sticky="w")
        ttk.Label(clocks, textvariable=self.white_clock_var, font=("Consolas", 24, "bold")).grid(row=0, column=1, sticky="e", padx=12)
        ttk.Label(clocks, text="Đen", font=("Segoe UI", 10, "bold")).grid(row=1, column=0, sticky="w")
        ttk.Label(clocks, textvariable=self.black_clock_var, font=("Consolas", 24, "bold")).grid(row=1, column=1, sticky="e", padx=12)
        clocks.columnconfigure(1, weight=1)
        ttk.Label(
            clocks,
            text="Đồng hồ này được đồng bộ thủ công lúc bắt đầu rồi tự đếm theo lượt nhận diện; chưa OCR trực tiếp chữ số đồng hồ trên website.",
            wraplength=450,
            foreground="#666666",
        ).grid(row=2, column=0, columnspan=2, sticky="w", pady=(8, 0))

        pos_box = ttk.LabelFrame(left, text="Nhận diện màn hình", padding=12)
        pos_box.pack(fill="x", pady=(0, 10))
        ttk.Label(pos_box, textvariable=self.position_var, wraplength=460, justify="left").pack(anchor="w")
        ttk.Label(pos_box, textvariable=self.orientation_var).pack(anchor="w", pady=(6, 0))
        ttk.Label(pos_box, textvariable=self.confidence_var).pack(anchor="w", pady=(2, 0))
        ttk.Label(pos_box, textvariable=self.status_var, wraplength=460, justify="left").pack(anchor="w", pady=(8, 0))

        engine_box = ttk.LabelFrame(left, text="Stockfish 19", padding=12)
        engine_box.pack(fill="x", pady=(0, 10))
        ttk.Label(engine_box, textvariable=self.engine_var, wraplength=460).pack(anchor="w")
        ttk.Button(engine_box, text="Cài / kiểm tra Stockfish 19", command=self.install_engine).pack(anchor="w", pady=(8, 0))

        quality_box = ttk.LabelFrame(right, text="3. Đánh giá nước vừa đi", padding=12)
        quality_box.pack(fill="x", pady=(0, 10))
        ttk.Label(quality_box, textvariable=self.move_quality_var, font=("Segoe UI", 13, "bold"), wraplength=450).pack(anchor="w")
        ttk.Label(
            quality_box,
            text="Nhãn tham khảo: Brilliant / Great / Best / Excellent / Good / Inaccuracy / Mistake / Miss / Blunder. Bộ phân loại này là xấp xỉ độc lập, không phải thuật toán chính thức của Chess.com.",
            wraplength=450,
            justify="left",
        ).pack(anchor="w", pady=(8, 0))

        suggest_box = ttk.LabelFrame(right, text="4. Gợi ý Stockfish", padding=12)
        suggest_box.pack(fill="both", expand=True)
        ttk.Label( suggest_box, text="NƯỚC ĐI ĐỀ XUẤT", foreground="#555555").pack(anchor="w")
        ttk.Label(suggest_box, textvariable=self.suggestion_var, font=("Segoe UI", 23, "bold"), wraplength=450).pack(anchor="w", pady=(2, 8))
        stats = ttk.Frame(suggest_box)
        stats.pack(fill="x")
        ttk.Label(stats, text="Đánh giá:").grid(row=0, column=0, sticky="w")
        ttk.Label(stats, textvariable=self.eval_var, font=("Consolas", 16, "bold")).grid(row=0, column=1, sticky="w", padx=(4, 16))
        ttk.Label(stats, text="Depth:").grid(row=0, column=2, sticky="w")
        ttk.Label(stats, textvariable=self.depth_var, font=("Consolas", 12, "bold")).grid(row=0, column=3, sticky="w", padx=4)
        ttk.Label(stats, text="Thời gian suy nghĩ:").grid(row=1, column=0, sticky="w", pady=(6, 0))
        ttk.Label(stats, textvariable=self.think_var, wraplength=350).grid(row=1, column=1, columnspan=3, sticky="w", padx=4, pady=(6, 0))
        ttk.Separator(suggest_box).pack(fill="x", pady=10)
        ttk.Label(suggest_box, text="Top phương án", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        ttk.Label(suggest_box, textvariable=self.lines_var, wraplength=450, justify="left").pack(anchor="w", pady=(6, 0))

        footer = ttk.Label(
            outer,
            text="Screen Chess Assistant chỉ quan sát và phân tích. Không tự click hoặc nhập nước đi vào website cờ vua bên thứ ba; hãy dùng trợ giúp ở nơi được phép.",
            foreground="#8A3B12",
            wraplength=1050,
        )
        footer.pack(fill="x", pady=(10, 0))

    def _refresh_monitors(self) -> None:
        try:
            self.monitors = list_monitors()
        except Exception as exc:
            messagebox.showerror("Không đọc được màn hình", str(exc))
            return
        values = [f"Màn hình {i + 1} ({m['width']}x{m['height']})" for i, m in enumerate(self.monitors)]
        self.monitor_combo["values"] = values
        if values:
            self.monitor_var.set(values[0])

    def _selected_monitor_index(self) -> int:
        selected = self.monitor_var.get()
        try:
            return int(selected.split()[2].split("(")[0]) - 1
        except (ValueError, IndexError):
            return 0

    def _read_interval(self) -> float:
        try:
            interval = float(self.interval_var.get())
        except ValueError as exc:
            raise ValueError("Chu kỳ quét phải là số giây.") from exc
        if not 0.5 <= interval <= 10:
            raise ValueError("Chu kỳ quét phải từ 0.5 đến 10 giây.")
        return interval

    def _read_minutes(self) -> float:
        try:
            minutes = float(self.minutes_var.get())
        except ValueError as exc:
            raise ValueError("Thời gian phải là số phút hợp lệ.") from exc
        if not 0.1 <= minutes <= 180:
            raise ValueError("Thời gian mỗi bên phải từ 0.1 đến 180 phút.")
        return minutes

    def start_watching(self) -> None:
        if self._watching:
            return
        if not self.monitors:
            self._refresh_monitors()
        if not self.monitors:
            return
        try:
            interval = self._read_interval()
            minutes = self._read_minutes()
        except ValueError as exc:
            messagebox.showerror("Thiết lập không hợp lệ", str(exc))
            return

        self.remaining = {chess.WHITE: minutes * 60.0, chess.BLACK: minutes * 60.0}
        self._draw_clocks()
        self._watching = True
        self._resync_required = False
        self._stop_event.clear()
        self._clock_last_tick = time.monotonic()
        monitor_index = self._selected_monitor_index()
        self.status_var.set("Đang quan sát màn hình. Đang tìm bàn cờ…")
        self._monitor_thread = threading.Thread(
            target=self._monitor_loop,
            args=(monitor_index, interval),
            daemon=True,
        )
        self._monitor_thread.start()

    def stop_watching(self) -> None:
        self._watching = False
        self._stop_event.set()
        self.status_var.set("Đã dừng quan sát và tạm dừng đồng hồ.")

    def scan_once(self) -> None:
        if not self.monitors:
            self._refresh_monitors()
        if not self.monitors:
            return
        monitor_index = self._selected_monitor_index()
        self.status_var.set("Đang chụp và nhận diện màn hình…")

        def worker() -> None:
            try:
                capture_monitor(monitor_index, self._last_capture_path)
                detection = detect_board(self._last_capture_path)
                self.root.after(0, lambda: self._handle_detection(detection))
            except Exception as exc:
                self.root.after(0, lambda error=str(exc): self._set_scan_error(error))

        threading.Thread(target=worker, daemon=True).start()

    def _monitor_loop(self, monitor_index: int, interval: float) -> None:
        while not self._stop_event.is_set():
            try:
                capture_monitor(monitor_index, self._last_capture_path)
                detection = detect_board(self._last_capture_path)
                self.root.after(0, lambda item=detection: self._handle_detection(item))
            except Exception as exc:
                self.root.after(0, lambda error=str(exc): self._set_scan_error(error))
            self._stop_event.wait(interval)

    def _set_scan_error(self, message: str) -> None:
        self.status_var.set(f"Quét màn hình: {message}")

    def _handle_detection(self, detection: BoardDetection) -> None:
        if not self._watching and self.board is None:
            # A one-shot scan can initialize the position too.
            pass
        self._last_detection = detection
        self.orientation_var.set(f"Hướng bàn: {detection.orientation}")
        confidence = "không được model cung cấp" if detection.confidence is None else f"{detection.confidence:.1%}"
        self.confidence_var.set(f"Độ tin cậy ô khó nhất: {confidence}")

        if self.board is None or self._resync_required:
            self._initialize_from_detection(detection)
            return

        if self.board.board_fen() == detection.placement:
            self.status_var.set("Đã nhận diện bàn cờ; vị trí chưa thay đổi.")
            return

        before = self.board.copy(stack=False)
        move, state = match_observed_move(before, detection.placement)
        if state == "matched" and move is not None:
            self._previous_board = before
            self.board.push(move)
            self._last_placement = detection.placement
            self.fen_var.set(self.board.fen())
            mover = "Trắng" if before.turn == chess.WHITE else "Đen"
            self.position_var.set(
                f"Đã phát hiện nước {mover}: {before.san(move)} ({move.uci()}).\nFEN: {self.board.fen()}"
            )
            self.status_var.set("Nước mới đã được nhận diện. Đang đánh giá chất lượng và tìm gợi ý tiếp theo…")
            self._pending_review = (before, move)
            self._queue_analysis()
        elif state == "ambiguous":
            self._resync_required = True
            self.status_var.set("Có nhiều nước có thể tạo ra vị trí này. Hãy nạp FEN đầy đủ để đồng bộ lại.")
        else:
            self._resync_required = True
            self.status_var.set(
                "Bàn cờ đã thay đổi quá một nước hoặc tracker bị lệch. Hãy nạp FEN đầy đủ rồi nhấn Nạp FEN / đồng bộ lại."
            )

    def _initialize_from_detection(self, detection: BoardDetection) -> None:
        supplied_fen = self.fen_var.get().strip()
        try:
            if supplied_fen:
                board = chess.Board(supplied_fen)
                if not board.is_valid():
                    raise ValueError("FEN không hợp lệ.")
                if board.board_fen() != detection.placement:
                    raise ValueError("FEN nhập vào không khớp vị trí quân đang được nhận diện trên màn hình.")
            else:
                turn = "w" if self.turn_var.get() == "Trắng" else "b"
                castling = self.castling_var.get().strip() or "-"
                board = board_from_detection(detection, turn=turn, castling=castling)
        except ValueError as exc:
            self._resync_required = True
            self.status_var.set(str(exc))
            return

        self.board = board
        self._last_placement = detection.placement
        self._resync_required = False
        self.fen_var.set(board.fen())
        self.position_var.set(f"Đã nhận diện bàn cờ.\nFEN: {board.fen()}")
        self.status_var.set(
            "Đã đồng bộ vị trí. Kiểm tra lượt đi và quyền nhập thành; ứng dụng đang tìm nước đề xuất."
        )
        self._queue_analysis()

    def resync_from_fen(self) -> None:
        fen = self.fen_var.get().strip()
        if not fen:
            messagebox.showinfo("Cần FEN", "Nhập FEN đầy đủ hoặc quét màn hình để nhận diện vị trí quân.")
            return
        try:
            board = chess.Board(fen)
            if not board.is_valid():
                raise ValueError("Vị trí FEN không hợp lệ.")
        except ValueError as exc:
            messagebox.showerror("FEN không hợp lệ", str(exc))
            return
        self.board = board
        self._last_placement = board.board_fen()
        self._resync_required = False
        self._pending_review = None
        self.position_var.set(f"Đã nạp FEN và đồng bộ tracker.\n{board.fen()}")
        self.status_var.set("Đang phân tích vị trí đã nạp…")
        self._queue_analysis()

    def _queue_analysis(self) -> None:
        if self.board is None:
            return
        self._new_position_waiting = True
        with self._analysis_lock:
            if self._analysis_running:
                return
            self._analysis_running = True
        threading.Thread(target=self._analysis_loop, daemon=True).start()

    def _analysis_loop(self) -> None:
        try:
            while self._new_position_waiting and self.board is not None:
                self._new_position_waiting = False
                board_copy = self.board.copy(stack=False)
                fen_snapshot = board_copy.fen()
                pending_review = self._pending_review
                self._pending_review = None
                remaining = max(1.0, self.remaining[board_copy.turn])
                try:
                    engine_path = self._engine_path or find_engine()
                    if engine_path is None:
                        self.root.after(0, lambda: self.status_var.set("Đang cài Stockfish 19 lần đầu…"))
                        engine_path = install_stockfish19()
                        self._engine_path = engine_path
                        self.root.after(0, lambda: self.engine_var.set(f"Stockfish 19: {engine_path}"))

                    with chess.engine.SimpleEngine.popen_uci(str(engine_path)) as engine:
                        engine.configure({"Threads": 2, "Hash": 128})
                        review: MoveReview | None = None
                        if pending_review is not None:
                            before, move = pending_review
                            try:
                                review = classify_move(engine, before, move)
                            except Exception:
                                review = None
                        suggestion = analyze_suggestion(engine, board_copy, remaining)

                    if self.board is not None and self.board.fen() == fen_snapshot:
                        self.root.after(0, lambda r=review, s=suggestion, f=fen_snapshot: self._show_analysis(r, s, f))
                    else:
                        self._new_position_waiting = True
                except Exception as exc:
                    self.root.after(0, lambda error=str(exc): self._analysis_error(error))
                    break
        finally:
            with self._analysis_lock:
                self._analysis_running = False
            if self._new_position_waiting and self.board is not None:
                self._queue_analysis()

    def _show_analysis(
        self,
        review: MoveReview | None,
        suggestion: Suggestion,
        fen_snapshot: str,
    ) -> None:
        if self.board is None or self.board.fen() != fen_snapshot:
            return
        self._engine_path = find_engine() or self._engine_path
        if self._engine_path:
            self.engine_var.set(f"Stockfish 19: {self._engine_path}")
        if review is not None:
            self.move_quality_var.set(
                f"{review.symbol} {review.label} — {review.san}\n"
                f"Mất điểm kỳ vọng xấp xỉ: {review.expected_points_lost:.3f}\n"
                f"Best: {review.best_eval} · Sau nước đi: {review.played_eval}\n"
                f"{review.explanation}"
            )
        self.suggestion_var.set(f"{suggestion.best_san}   ({suggestion.best_uci})")
        self.eval_var.set(suggestion.evaluation)
        self.depth_var.set(str(suggestion.depth or "—"))
        self.think_var.set(
            f"{suggestion.decision.seconds:.2f}s / ngân sách tối đa {suggestion.decision.max_budget:.2f}s · "
            f"độ khó {suggestion.decision.complexity:.2f}"
        )
        lines = []
        for index, candidate in enumerate(suggestion.candidates, start=1):
            lines.append(
                f"{index}. {candidate.san} ({candidate.uci})   {candidate.evaluation}   depth {candidate.depth or '—'}"
            )
        self.lines_var.set("\n".join(lines) if lines else "Không có biến thể.")
        self.status_var.set(f"Đã phân tích xong. {suggestion.decision.reason}")

    def _analysis_error(self, message: str) -> None:
        self.status_var.set(f"Lỗi phân tích: {message}")
        if "Stockfish" in message or "engine" in message.lower():
            self.engine_var.set("Stockfish 19: chưa sẵn sàng")

    def install_engine(self) -> None:
        self.engine_var.set("Đang tải Stockfish 19…")

        def worker() -> None:
            try:
                path = self._engine_path or find_engine() or install_stockfish19()
                self._engine_path = path
                self.root.after(0, lambda: self.engine_var.set(f"Stockfish 19: {path}"))
                self.root.after(0, lambda: self.status_var.set("Stockfish 19 đã sẵn sàng."))
            except Exception as exc:
                self.root.after(0, lambda error=str(exc): self._analysis_error(error))

        threading.Thread(target=worker, daemon=True).start()

    def _heartbeat(self) -> None:
        now = time.monotonic()
        elapsed = max(0.0, now - self._clock_last_tick)
        self._clock_last_tick = now
        if self._watching and self.board is not None:
            side = self.board.turn
            self.remaining[side] = max(0.0, self.remaining[side] - elapsed)
            if self.remaining[side] <= 0:
                self.status_var.set(("Trắng" if side == chess.WHITE else "Đen") + " đã hết giờ theo đồng hồ đồng bộ.")
        self._draw_clocks()
        self.root.after(100, self._heartbeat)

    def _draw_clocks(self) -> None:
        self.white_clock_var.set(self._format_clock(self.remaining[chess.WHITE]))
        self.black_clock_var.set(self._format_clock(self.remaining[chess.BLACK]))

    @staticmethod
    def _format_clock(seconds: float) -> str:
        total = max(0, int(seconds))
        minutes, secs = divmod(total, 60)
        tenths = int((max(0.0, seconds) - int(max(0.0, seconds))) * 10)
        return f"{minutes:02d}:{secs:02d}.{tenths}"

    def _on_close(self) -> None:
        self.stop_watching()
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    try:
        style = ttk.Style(root)
        if "vista" in style.theme_names():
            style.theme_use("vista")
    except tk.TclError:
        pass
    ScreenChessAssistant(root)
    root.mainloop()


if __name__ == "__main__":
    main()
