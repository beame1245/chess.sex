"""Screen Chess Assistant with a transparent one-best-move overlay.

The app observes a selected display and draws a click-through arrow overlay.
It provides suggestions and analysis only; it does not control third-party
online chess games or inject mouse/keyboard actions into them.
"""

from __future__ import annotations

import ctypes
import platform
import tempfile
import threading
import time
import tkinter as tk
from pathlib import Path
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
from core.overlay import SuggestionOverlay
from core.screen_capture import capture_monitor, list_monitors
from core.suggestion import Suggestion, analyze_suggestion
from core.windows_hotkey import GlobalF8Hotkey


class ScreenChessAssistant:
    def __init__(self, root: tk.Tk) -> None:
        if platform.system() != "Windows":
            raise OSError("Screen Chess Assistant hiện hỗ trợ Windows 10/11.")

        self.root = root
        self.root.title("Screen Chess Assistant — Stockfish 19")
        self.root.geometry("980x690")
        self.root.minsize(900, 620)

        self.monitors: list[dict[str, int]] = []
        self.monitor_var = tk.StringVar(value="Màn hình 1")
        self.turn_var = tk.StringVar(value="Trắng")
        self.castling_var = tk.StringVar(value="KQkq")
        self.minutes_var = tk.StringVar(value="10")
        self.interval_var = tk.StringVar(value="1.5")
        self.fen_var = tk.StringVar(value="")
        self.status_var = tk.StringVar(value="Chưa quan sát. Chọn màn hình và nhấn Bắt đầu.")
        self.position_var = tk.StringVar(value="Chưa nhận diện bàn cờ.")
        self.suggestion_var = tk.StringVar(value="Chưa có nước đề xuất.")
        self.eval_var = tk.StringVar(value="—")
        self.depth_var = tk.StringVar(value="—")
        self.think_var = tk.StringVar(value="—")
        self.move_quality_var = tk.StringVar(value="Chưa có nước mới để đánh giá.")
        self.white_clock_var = tk.StringVar(value="10:00")
        self.black_clock_var = tk.StringVar(value="10:00")
        self.orientation_var = tk.StringVar(value="Hướng bàn: chưa rõ")
        self.confidence_var = tk.StringVar(value="Độ tin cậy: —")
        self.engine_var = tk.StringVar(value="Stockfish 19: chưa kiểm tra")
        self.overlay_var = tk.StringVar(value="Overlay: ẩn · F8 để bật/ẩn")

        self.board: chess.Board | None = None
        self._pending_review: tuple[chess.Board, chess.Move] | None = None
        self._last_detection: BoardDetection | None = None
        self._last_suggestion: Suggestion | None = None
        self._overlay_user_hidden = False
        self._active_monitor: dict[str, int] | None = None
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
        try:
            self.overlay = SuggestionOverlay(self.root)
        except Exception as exc:
            messagebox.showerror(
                "Không khởi tạo được overlay",
                f"Không thể tạo lớp gợi ý trong suốt.\n\n{exc}",
            )
            raise

        self._hotkey = GlobalF8Hotkey(
            lambda: self.root.after(0, self.toggle_overlay)
        )
        self._hotkey.start()

        self._refresh_monitors()
        self._draw_clocks()
        self.root.after(500, self._check_hotkey_status)
        self.root.after(100, self._heartbeat)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        outer = ttk.Frame(self.root, padding=14)
        outer.pack(fill="both", expand=True)

        header = ttk.Frame(outer)
        header.pack(fill="x", pady=(0, 10))
        ttk.Label(
            header,
            text="SCREEN CHESS ASSISTANT",
            font=("Segoe UI", 19, "bold"),
        ).pack(side="left")
        ttk.Label(
            header,
            text="Screen Recognition · Stockfish 19 · Transparent Overlay",
        ).pack(side="right")

        monitor_box = ttk.LabelFrame(
            outer,
            text="1. Chọn màn hình và quan sát",
            padding=10,
        )
        monitor_box.pack(fill="x", pady=(0, 10))

        ttk.Label(monitor_box, text="Màn hình:").grid(row=0, column=0, sticky="w")
        self.monitor_combo = ttk.Combobox(
            monitor_box,
            textvariable=self.monitor_var,
            state="readonly",
            width=22,
        )
        self.monitor_combo.grid(row=0, column=1, padx=(6, 10), sticky="w")
        ttk.Button(
            monitor_box,
            text="Làm mới",
            command=self._refresh_monitors,
        ).grid(row=0, column=2, padx=4)
        ttk.Label(monitor_box, text="Chu kỳ quét (giây):").grid(
            row=0, column=3, padx=(14, 4), sticky="e"
        )
        ttk.Entry(monitor_box, textvariable=self.interval_var, width=6).grid(
            row=0, column=4, sticky="w"
        )
        ttk.Button(
            monitor_box,
            text="BẮT ĐẦU",
            command=self.start_watching,
        ).grid(row=0, column=5, padx=(14, 4))
        ttk.Button(
            monitor_box,
            text="DỪNG",
            command=self.stop_watching,
        ).grid(row=0, column=6, padx=4)
        ttk.Button(
            monitor_box,
            text="Quét ngay",
            command=self.scan_once,
        ).grid(row=0, column=7, padx=4)

        setup = ttk.LabelFrame(
            outer,
            text="2. Đồng bộ ván đang quan sát",
            padding=10,
        )
        setup.pack(fill="x", pady=(0, 10))

        ttk.Label(setup, text="Lượt đi ban đầu:").grid(
            row=0, column=0, sticky="w"
        )
        ttk.Combobox(
            setup,
            textvariable=self.turn_var,
            state="readonly",
            values=("Trắng", "Đen"),
            width=9,
        ).grid(row=0, column=1, padx=5, sticky="w")

        ttk.Label(setup, text="Quyền nhập thành:").grid(
            row=0, column=2, padx=(14, 4), sticky="e"
        )
        ttk.Entry(setup, textvariable=self.castling_var, width=9).grid(
            row=0, column=3, sticky="w"
        )
        ttk.Label(setup, text="Thường là KQkq ở đầu ván").grid(
            row=0, column=4, padx=5, sticky="w"
        )

        ttk.Label(setup, text="Thời gian mỗi bên (phút):").grid(
            row=1, column=0, sticky="w", pady=(8, 0)
        )
        ttk.Entry(setup, textvariable=self.minutes_var, width=9).grid(
            row=1, column=1, padx=5, sticky="w", pady=(8, 0)
        )

        ttk.Label(setup, text="FEN đầy đủ (nếu vào giữa ván):").grid(
            row=2, column=0, sticky="w", pady=(8, 0)
        )
        ttk.Entry(setup, textvariable=self.fen_var).grid(
            row=2, column=1, columnspan=4, sticky="ew", padx=5, pady=(8, 0)
        )
        ttk.Button(
            setup,
            text="Nạp FEN / đồng bộ",
            command=self.resync_from_fen,
        ).grid(row=2, column=5, padx=6, pady=(8, 0))
        setup.columnconfigure(4, weight=1)

        body = ttk.Frame(outer)
        body.pack(fill="both", expand=True)

        left = ttk.Frame(body)
        left.pack(side="left", fill="both", expand=True, padx=(0, 8))
        right = ttk.Frame(body)
        right.pack(side="left", fill="both", expand=True, padx=(8, 0))

        clocks = ttk.LabelFrame(left, text="Đồng hồ được đồng bộ", padding=10)
        clocks.pack(fill="x", pady=(0, 10))
        ttk.Label(clocks, text="Trắng", font=("Segoe UI", 10, "bold")).grid(
            row=0, column=0, sticky="w"
        )
        ttk.Label(
            clocks,
            textvariable=self.white_clock_var,
            font=("Consolas", 22, "bold"),
        ).grid(row=0, column=1, sticky="e", padx=12)
        ttk.Label(clocks, text="Đen", font=("Segoe UI", 10, "bold")).grid(
            row=1, column=0, sticky="w"
        )
        ttk.Label(
            clocks,
            textvariable=self.black_clock_var,
            font=("Consolas", 22, "bold"),
        ).grid(row=1, column=1, sticky="e", padx=12)
        clocks.columnconfigure(1, weight=1)
        ttk.Label(
            clocks,
            text="Nhập thời gian còn lại ban đầu. Đồng hồ trong app tự chuyển lượt khi nhận ra một nước đi.",
            wraplength=410,
            foreground="#666666",
        ).grid(row=2, column=0, columnspan=2, sticky="w", pady=(7, 0))

        position_box = ttk.LabelFrame(left, text="Nhận diện", padding=10)
        position_box.pack(fill="both", expand=True, pady=(0, 10))
        ttk.Label(
            position_box,
            textvariable=self.position_var,
            wraplength=430,
            justify="left",
        ).pack(anchor="w")
        ttk.Label(
            position_box,
            textvariable=self.orientation_var,
        ).pack(anchor="w", pady=(6, 0))
        ttk.Label(
            position_box,
            textvariable=self.confidence_var,
        ).pack(anchor="w", pady=(2, 0))
        ttk.Label(
            position_box,
            textvariable=self.status_var,
            wraplength=430,
            justify="left",
        ).pack(anchor="w", pady=(8, 0))

        engine_box = ttk.LabelFrame(left, text="Engine", padding=10)
        engine_box.pack(fill="x")
        ttk.Label(
            engine_box,
            textvariable=self.engine_var,
            wraplength=430,
        ).pack(anchor="w")
        ttk.Button(
            engine_box,
            text="Cài / kiểm tra Stockfish 19",
            command=self.install_engine,
        ).pack(anchor="w", pady=(7, 0))

        suggestion_box = ttk.LabelFrame(
            right,
            text="3. Nước tốt nhất — vẽ trực tiếp lên bàn cờ",
            padding=12,
        )
        suggestion_box.pack(fill="x", pady=(0, 10))

        ttk.Label(
            suggestion_box,
            textvariable=self.suggestion_var,
            font=("Segoe UI", 24, "bold"),
            wraplength=430,
        ).pack(anchor="w")
        ttk.Label(
            suggestion_box,
            textvariable=self.eval_var,
            font=("Consolas", 17, "bold"),
        ).pack(anchor="w", pady=(5, 0))
        ttk.Label(
            suggestion_box,
            textvariable=self.depth_var,
            wraplength=430,
        ).pack(anchor="w")
        ttk.Label(
            suggestion_box,
            textvariable=self.think_var,
            wraplength=430,
        ).pack(anchor="w", pady=(5, 0))
        ttk.Separator(suggestion_box).pack(fill="x", pady=9)
        ttk.Label(
            suggestion_box,
            textvariable=self.overlay_var,
            font=("Segoe UI", 10, "bold"),
        ).pack(anchor="w")
        overlay_buttons = ttk.Frame(suggestion_box)
        overlay_buttons.pack(fill="x", pady=(7, 0))
        ttk.Button(
            overlay_buttons,
            text="ẨN / HIỆN MŨI TÊN (F8)",
            command=self.toggle_overlay,
        ).pack(side="left")
        ttk.Button(
            overlay_buttons,
            text="Xóa mũi tên",
            command=self.clear_overlay,
        ).pack(side="left", padx=7)

        quality_box = ttk.LabelFrame(
            right,
            text="4. Đánh giá nước vừa được thực hiện",
            padding=12,
        )
        quality_box.pack(fill="both", expand=True)
        ttk.Label(
            quality_box,
            textvariable=self.move_quality_var,
            font=("Segoe UI", 12, "bold"),
            wraplength=430,
            justify="left",
        ).pack(anchor="w")
        ttk.Label(
            quality_box,
            text=(
                "Nhãn đánh giá là ước lượng độc lập dựa trên Stockfish, "
                "không phải bản sao hệ thống Chess.com."
            ),
            wraplength=430,
            foreground="#666666",
        ).pack(anchor="w", pady=(8, 0))

        ttk.Label(
            outer,
            text=(
                "Overlay trong suốt và click-through; F8 ẩn/hiện. "
                "Ứng dụng gợi ý và phân tích, không tự thao tác trận đấu online bên thứ ba."
            ),
            foreground="#8A3B12",
            wraplength=930,
        ).pack(fill="x", pady=(9, 0))

    def _refresh_monitors(self) -> None:
        try:
            self.monitors = list_monitors()
        except Exception as exc:
            messagebox.showerror("Không đọc được màn hình", str(exc))
            return

        values = [
            f"Màn hình {i + 1} ({monitor['width']}x{monitor['height']})"
            for i, monitor in enumerate(self.monitors)
        ]
        self.monitor_combo["values"] = values
        if values:
            self.monitor_var.set(values[0])

    def _selected_monitor_index(self) -> int:
        try:
            return int(self.monitor_var.get().split()[1].split("(")[0]) - 1
        except (ValueError, IndexError):
            return 0

    def _selected_monitor(self) -> dict[str, int]:
        index = self._selected_monitor_index()
        if index < 0 or index >= len(self.monitors):
            raise ValueError("Hãy chọn một màn hình hợp lệ.")
        return self.monitors[index]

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
            monitor = self._selected_monitor()
        except ValueError as exc:
            messagebox.showerror("Thiết lập không hợp lệ", str(exc))
            return

        self._active_monitor = monitor
        self.overlay.set_monitor(monitor)
        self.remaining = {
            chess.WHITE: minutes * 60.0,
            chess.BLACK: minutes * 60.0,
        }
        self._draw_clocks()

        self._watching = True
        self._resync_required = self.board is None
        self._stop_event.clear()
        self._clock_last_tick = time.monotonic()
        self.status_var.set("Đang quan sát màn hình và tìm bàn cờ…")

        self._monitor_thread = threading.Thread(
            target=self._monitor_loop,
            args=(self._selected_monitor_index(), interval),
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
        try:
            monitor = self._selected_monitor()
        except ValueError as exc:
            messagebox.showerror("Màn hình không hợp lệ", str(exc))
            return

        self._active_monitor = monitor
        self.overlay.set_monitor(monitor)
        self.status_var.set("Đang chụp và nhận diện màn hình…")
        threading.Thread(
            target=self._capture_and_detect,
            args=(self._selected_monitor_index(),),
            daemon=True,
        ).start()

    def _capture_and_detect(self, monitor_index: int) -> None:
        try:
            capture_monitor(monitor_index, self._last_capture_path)
            detection = detect_board(self._last_capture_path)
            self.root.after(0, lambda item=detection: self._handle_detection(item))
        except Exception as exc:
            self.root.after(
                0,
                lambda error=str(exc): self._set_scan_error(error),
            )

    def _monitor_loop(self, monitor_index: int, interval: float) -> None:
        while not self._stop_event.is_set():
            self._capture_and_detect(monitor_index)
            self._stop_event.wait(interval)

    def _set_scan_error(self, message: str) -> None:
        self.status_var.set(f"Quét màn hình: {message}")

    def _handle_detection(self, detection: BoardDetection) -> None:
        self._last_detection = detection
        self.orientation_var.set(f"Hướng bàn: {detection.orientation}")
        confidence = (
            "không được model cung cấp"
            if detection.confidence is None
            else f"{detection.confidence:.1%}"
        )
        self.confidence_var.set(f"Độ tin cậy thấp nhất của ô: {confidence}")

        if detection.corners is not None and self._active_monitor:
            self.overlay.set_monitor(self._active_monitor)
        elif detection.corners is None:
            self.overlay.clear()
            self.overlay.hide()

        if self.board is None or self._resync_required:
            self._initialize_from_detection(detection)
            return

        if self.board.board_fen() == detection.placement:
            self._draw_suggestion_overlay()
            self.status_var.set("Đã nhận diện bàn cờ; vị trí chưa thay đổi.")
            return

        before = self.board.copy(stack=False)
        move, state = match_observed_move(before, detection.placement)

        if state == "matched" and move is not None:
            self.board.push(move)
            self._last_suggestion = None
            self.overlay.clear()
            mover = "Trắng" if before.turn == chess.WHITE else "Đen"
            self.fen_var.set(self.board.fen())
            self.position_var.set(
                f"Đã phát hiện nước {mover}: {before.san(move)} ({move.uci()}).\n"
                f"FEN: {self.board.fen()}"
            )
            self.status_var.set(
                "Đã nhận diện nước mới. Đang chấm nước vừa đi và tính nước tốt nhất tiếp theo…"
            )
            self._pending_review = (before, move)
            self._queue_analysis()
        elif state == "ambiguous":
            self._resync_required = True
            self.status_var.set(
                "Vị trí khớp nhiều nước khác nhau. Hãy nạp FEN đầy đủ để đồng bộ."
            )
        else:
            self._resync_required = True
            self.status_var.set(
                "Bàn cờ đã thay đổi quá một nước hoặc tracker bị lệch. "
                "Hãy nạp FEN hiện tại để đồng bộ lại."
            )

    def _initialize_from_detection(self, detection: BoardDetection) -> None:
        supplied_fen = self.fen_var.get().strip()
        try:
            if supplied_fen:
                board = chess.Board(supplied_fen)
                if not board.is_valid():
                    raise ValueError("FEN không hợp lệ.")
                if board.board_fen() != detection.placement:
                    raise ValueError(
                        "FEN không khớp với vị trí quân đang được nhận diện trên màn hình."
                    )
            else:
                turn = "w" if self.turn_var.get() == "Trắng" else "b"
                castling = self.castling_var.get().strip() or "-"
                board = board_from_detection(
                    detection,
                    turn=turn,
                    castling=castling,
                )
        except ValueError as exc:
            self._resync_required = True
            self.status_var.set(str(exc))
            return

        self.board = board
        self._last_suggestion = None
        self.overlay.clear()
        self._resync_required = False
        self.fen_var.set(board.fen())
        self.position_var.set(f"Đã nhận diện bàn cờ.\nFEN: {board.fen()}")
        self.status_var.set(
            "Đã đồng bộ vị trí. Đang tính nước tốt nhất; kiểm tra lượt đi và quyền nhập thành."
        )
        self._queue_analysis()

    def resync_from_fen(self) -> None:
        fen = self.fen_var.get().strip()
        if not fen:
            messagebox.showinfo(
                "Cần FEN",
                "Nhập FEN đầy đủ cho vị trí hiện tại rồi thử lại.",
            )
            return
        try:
            board = chess.Board(fen)
            if not board.is_valid():
                raise ValueError("Vị trí FEN không hợp lệ.")
        except ValueError as exc:
            messagebox.showerror("FEN không hợp lệ", str(exc))
            return

        self.board = board
        self._last_suggestion = None
        self.overlay.clear()
        self._resync_required = False
        self._pending_review = None
        self.position_var.set(f"Đã nạp FEN và đồng bộ tracker.\n{board.fen()}")
        self.status_var.set("Đang tính nước tốt nhất…")
        self._queue_analysis()

    def _queue_analysis(self) -> None:
        if self.board is None:
            return
        with self._analysis_lock:
            self._new_position_waiting = True
            if self._analysis_running:
                return
            self._analysis_running = True
        threading.Thread(target=self._analysis_loop, daemon=True).start()

    def _analysis_loop(self) -> None:
        try:
            while True:
                with self._analysis_lock:
                    if not self._new_position_waiting:
                        break
                    self._new_position_waiting = False
                if self.board is None:
                    break

                board_copy = self.board.copy(stack=False)
                fen_snapshot = board_copy.fen()
                pending_review = self._pending_review
                self._pending_review = None
                remaining = max(1.0, self.remaining[board_copy.turn])

                try:
                    engine_path = self._engine_path or find_engine()
                    if engine_path is None:
                        self.root.after(
                            0,
                            lambda: self.status_var.set(
                                "Đang tải Stockfish 19 lần đầu…"
                            ),
                        )
                        engine_path = install_stockfish19()
                        self._engine_path = engine_path
                        self.root.after(
                            0,
                            lambda path=engine_path: self.engine_var.set(
                                f"Stockfish 19: {path}"
                            ),
                        )

                    with chess.engine.SimpleEngine.popen_uci(str(engine_path)) as engine:
                        engine.configure({"Threads": 2, "Hash": 128})
                        review: MoveReview | None = None
                        if pending_review is not None:
                            before, move = pending_review
                            try:
                                review = classify_move(engine, before, move)
                            except Exception:
                                review = None
                        suggestion = analyze_suggestion(
                            engine,
                            board_copy,
                            remaining,
                        )

                    self.root.after(
                        0,
                        lambda r=review, s=suggestion, f=fen_snapshot: self._show_analysis(
                            r, s, f
                        ),
                    )
                except Exception as exc:
                    self.root.after(
                        0,
                        lambda error=str(exc): self._analysis_error(error),
                    )
                    break
        finally:
            with self._analysis_lock:
                self._analysis_running = False
                rerun = self._new_position_waiting
            if rerun and self.board is not None:
                self._queue_analysis()

    def _show_analysis(
        self,
        review: MoveReview | None,
        suggestion: Suggestion,
        fen_snapshot: str,
    ) -> None:
        if self.board is None or self.board.fen() != fen_snapshot:
            return

        move = chess.Move.from_uci(suggestion.best_uci)
        self.suggestion_var.set(
            f"{suggestion.best_san}   ({suggestion.best_uci})"
        )
        self.eval_var.set(f"Đánh giá: {suggestion.evaluation}")
        self.depth_var.set(f"Độ sâu tìm kiếm: {suggestion.depth or '—'}")
        self.think_var.set(
            f"Thời gian suy nghĩ: {suggestion.decision.seconds:.2f}s · "
            f"độ khó {suggestion.decision.complexity:.2f}"
        )

        if review is not None:
            self.move_quality_var.set(
                f"{review.symbol} {review.label} — {review.san}\n"
                f"Best trước nước đi: {review.best_eval} · "
                f"Sau nước đi: {review.played_eval}\n"
                f"Mất điểm kỳ vọng ước lượng: {review.expected_points_lost:.3f}\n"
                f"{review.explanation}"
            )

        self._last_suggestion = suggestion
        self._draw_suggestion_overlay()
        self.status_var.set(
            f"Đã phân tích xong. {suggestion.decision.reason}"
        )

    def _draw_suggestion_overlay(self) -> None:
        if (
            self.board is None
            or self._last_detection is None
            or self._last_detection.corners is None
            or self._last_suggestion is None
        ):
            return
        move = chess.Move.from_uci(self._last_suggestion.best_uci)
        caption = (
            f"{self._last_suggestion.best_san}  "
            f"{self._last_suggestion.evaluation}  Best"
        )
        self.overlay.set_suggestion(
            corners=self._last_detection.corners,
            orientation=self._last_detection.orientation,
            from_square=chess.square_name(move.from_square),
            to_square=chess.square_name(move.to_square),
            caption=caption,
        )
        if not self._overlay_user_hidden:
            self.overlay.show()
            self.overlay_var.set("Overlay: đang hiện · nhấn F8 để ẩn")

    def _analysis_error(self, message: str) -> None:
        self.status_var.set(f"Lỗi phân tích: {message}")
        if "Stockfish" in message or "engine" in message.lower():
            self.engine_var.set("Stockfish 19: chưa sẵn sàng")

    def toggle_overlay(self) -> None:
        visible = self.overlay.toggle()
        self._overlay_user_hidden = not visible
        self.overlay_var.set(
            "Overlay: đang hiện · nhấn F8 để ẩn"
            if visible
            else "Overlay: đang ẩn · nhấn F8 để hiện"
        )

    def clear_overlay(self) -> None:
        self.overlay.clear()
        self.overlay.hide()
        self._overlay_user_hidden = True
        self.overlay_var.set("Overlay: đã xóa mũi tên")

    def _check_hotkey_status(self) -> None:
        if self._hotkey.error:
            self.overlay_var.set(
                f"Phím F8 chưa hoạt động: {self._hotkey.error}"
            )

    def install_engine(self) -> None:
        self.engine_var.set("Đang tải Stockfish 19…")

        def worker() -> None:
            try:
                path = self._engine_path or find_engine() or install_stockfish19()
                self._engine_path = path
                self.root.after(
                    0,
                    lambda: self.engine_var.set(f"Stockfish 19: {path}"),
                )
                self.root.after(
                    0,
                    lambda: self.status_var.set("Stockfish 19 đã sẵn sàng."),
                )
            except Exception as exc:
                self.root.after(
                    0,
                    lambda error=str(exc): self._analysis_error(error),
                )

        threading.Thread(target=worker, daemon=True).start()

    def _heartbeat(self) -> None:
        now = time.monotonic()
        elapsed = max(0.0, now - self._clock_last_tick)
        self._clock_last_tick = now
        if self._watching and self.board is not None:
            side = self.board.turn
            self.remaining[side] = max(0.0, self.remaining[side] - elapsed)
            if self.remaining[side] <= 0:
                self.status_var.set(
                    ("Trắng" if side == chess.WHITE else "Đen")
                    + " đã hết giờ theo đồng hồ đồng bộ."
                )
        self._draw_clocks()
        self.root.after(100, self._heartbeat)

    def _draw_clocks(self) -> None:
        self.white_clock_var.set(self._format_clock(self.remaining[chess.WHITE]))
        self.black_clock_var.set(self._format_clock(self.remaining[chess.BLACK]))

    @staticmethod
    def _format_clock(seconds: float) -> str:
        total = max(0, int(seconds))
        minutes, secs = divmod(total, 60)
        tenths = int(
            (max(0.0, seconds) - int(max(0.0, seconds))) * 10
        )
        return f"{minutes:02d}:{secs:02d}.{tenths}"

    def _on_close(self) -> None:
        self.stop_watching()
        self._hotkey.stop()
        self.overlay.close()
        self.root.destroy()


def main() -> None:
    # Align Tkinter's coordinates with MSS physical-pixel screenshot coordinates.
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except (AttributeError, OSError):
        pass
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
