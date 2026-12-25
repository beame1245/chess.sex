"""Chess Companion: local chessboard, screenshot recognition and Stockfish 19."""

from __future__ import annotations

import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import chess
import chess.engine

from core.engine_manager import find_engine, install_stockfish19
from core.recognition import recognize_image
from core.time_manager import get_engine_move

PIECE_GLYPHS = {
    "K": "♔", "Q": "♕", "R": "♖", "B": "♗", "N": "♘", "P": "♙",
    "k": "♚", "q": "♛", "r": "♜", "b": "♝", "n": "♞", "p": "♟",
}
LIGHT_SQUARE = "#EEEED2"
DARK_SQUARE = "#769656"
SELECTED_SQUARE = "#F6F669"
LEGAL_SQUARE = "#BACA44"


class ChessCompanionApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Chess Companion — Stockfish 19")
        self.root.geometry("1120x790")
        self.root.minsize(980, 720)

        self.board = chess.Board()
        self.initial_fen = self.board.fen()
        self.clock_initialized = False
        self.selected_square: chess.Square | None = None
        self.buttons: dict[chess.Square, tk.Button] = {}
        self.legal_targets: set[chess.Square] = set()
        self.remaining = {chess.WHITE: 600.0, chess.BLACK: 600.0}
        self.initial_minutes = tk.StringVar(value="10")
        self.ai_mode = tk.StringVar(value="Đen (AI)")
        self.fen_var = tk.StringVar(value=self.board.fen())
        self.status_var = tk.StringVar(value="Sẵn sàng. Mở ảnh bàn cờ hoặc bắt đầu từ vị trí ban đầu.")
        self.white_clock_var = tk.StringVar(value="10:00")
        self.black_clock_var = tk.StringVar(value="10:00")
        self.detail_var = tk.StringVar(value="Stockfish 19 chưa được kiểm tra.")
        self.running = False
        self.game_over = False
        self.last_tick = time.monotonic()
        self.engine_thinking = False
        self.engine_path: Path | None = find_engine()

        self._build_ui()
        self._draw_board()
        self.root.after(100, self._heartbeat)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        outer = ttk.Frame(self.root, padding=12)
        outer.pack(fill="both", expand=True)

        header = ttk.Frame(outer)
        header.pack(fill="x", pady=(0, 10))
        ttk.Label(header, text="CHESS COMPANION", font=("Segoe UI", 20, "bold")).pack(side="left")
        ttk.Label(header, text="Nhận diện ảnh · Stockfish 19 · Đồng hồ thích ứng", font=("Segoe UI", 10)).pack(side="right")

        content = ttk.Frame(outer)
        content.pack(fill="both", expand=True)
        board_frame = ttk.Frame(content, padding=(0, 4, 12, 4))
        board_frame.pack(side="left", fill="both", expand=False)
        panel = ttk.Frame(content, padding=(12, 4, 4, 4))
        panel.pack(side="left", fill="both", expand=True)

        self.board_grid = ttk.Frame(board_frame)
        self.board_grid.pack()
        for row in range(8):
            for file in range(8):
                square = chess.square(file, 7 - row)
                button = tk.Button(
                    self.board_grid,
                    text="",
                    width=2,
                    height=1,
                    font=("Segoe UI Symbol", 34),
                    relief="flat",
                    borderwidth=0,
                    padx=0,
                    pady=0,
                    command=lambda sq=square: self._on_square_click(sq),
                )
                button.grid(row=row, column=file, sticky="nsew")
                self.buttons[square] = button
        for i in range(8):
            self.board_grid.grid_rowconfigure(i, minsize=76)
            self.board_grid.grid_columnconfigure(i, minsize=76)

        clocks = ttk.LabelFrame(panel, text="Đồng hồ", padding=10)
        clocks.pack(fill="x", pady=(0, 10))
        ttk.Label(clocks, text="Trắng", font=("Segoe UI", 10, "bold")).grid(row=0, column=0, sticky="w")
        ttk.Label(clocks, textvariable=self.white_clock_var, font=("Consolas", 21, "bold")).grid(row=0, column=1, sticky="e", padx=(10, 0))
        ttk.Label(clocks, text="Đen", font=("Segoe UI", 10, "bold")).grid(row=1, column=0, sticky="w")
        ttk.Label(clocks, textvariable=self.black_clock_var, font=("Consolas", 21, "bold")).grid(row=1, column=1, sticky="e", padx=(10, 0))
        clocks.columnconfigure(1, weight=1)

        setup = ttk.LabelFrame(panel, text="Thiết lập ván", padding=10)
        setup.pack(fill="x", pady=(0, 10))
        ttk.Label(setup, text="AI điều khiển:").grid(row=0, column=0, sticky="w")
        ttk.Combobox(
            setup, textvariable=self.ai_mode, state="readonly", width=18,
            values=("Đen (AI)", "Trắng (AI)", "Cả hai (AI vs AI)", "Không AI"),
        ).grid(row=0, column=1, sticky="ew", padx=(8, 0))
        ttk.Label(setup, text="Phút mỗi bên:").grid(row=1, column=0, sticky="w", pady=(8, 0))
        ttk.Entry(setup, textvariable=self.initial_minutes, width=8).grid(row=1, column=1, sticky="w", padx=(8, 0), pady=(8, 0))
        setup.columnconfigure(1, weight=1)
        controls = ttk.Frame(setup)
        controls.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        ttk.Button(controls, text="Bắt đầu / tiếp tục", command=self.start_game).pack(side="left", padx=(0, 6))
        ttk.Button(controls, text="Tạm dừng", command=self.pause_game).pack(side="left", padx=6)
        ttk.Button(controls, text="Ván mới", command=self.reset_game).pack(side="left", padx=6)

        image_box = ttk.LabelFrame(panel, text="Nhận diện bàn cờ từ ảnh", padding=10)
        image_box.pack(fill="x", pady=(0, 10))
        ttk.Button(image_box, text="Chọn ảnh / screenshot…", command=self.import_image).pack(anchor="w")
        ttk.Label(
            image_box,
            text="Hỗ trợ ảnh PNG/JPG/WebP. Ảnh được xử lý trên máy; kiểm tra lại FEN sau nhận diện.",
            wraplength=400,
        ).pack(anchor="w", pady=(6, 0))

        fen_box = ttk.LabelFrame(panel, text="Vị trí FEN (có thể chỉnh sửa)", padding=10)
        fen_box.pack(fill="x", pady=(0, 10))
        self.fen_entry = ttk.Entry(fen_box, textvariable=self.fen_var)
        self.fen_entry.pack(fill="x")
        ttk.Button(fen_box, text="Nạp vị trí FEN", command=self.load_fen).pack(anchor="w", pady=(7, 0))

        engine_box = ttk.LabelFrame(panel, text="Stockfish 19", padding=10)
        engine_box.pack(fill="x", pady=(0, 10))
        ttk.Label(engine_box, textvariable=self.detail_var, wraplength=400).pack(anchor="w")
        ttk.Button(engine_box, text="Cài / kiểm tra Stockfish 19", command=self.install_engine).pack(anchor="w", pady=(7, 0))

        info_box = ttk.LabelFrame(panel, text="Trạng thái", padding=10)
        info_box.pack(fill="both", expand=True)
        ttk.Label(info_box, textvariable=self.status_var, wraplength=400, justify="left").pack(anchor="w")
        ttk.Separator(info_box).pack(fill="x", pady=8)
        ttk.Label(
            info_box,
            text="Thời gian suy nghĩ tăng khi có nhiều phương án khó phân biệt hoặc nhiều yếu tố chiến thuật. Nước hiển nhiên thường được đi nhanh; khi đồng hồ thấp, AI tự giảm thời gian tìm kiếm.",
            wraplength=400,
            justify="left",
        ).pack(anchor="w")
        ttk.Label(
            outer,
            text="Ứng dụng hoạt động trên bàn cờ riêng. Không tự click, đọc DOM hay điều khiển trận đấu trên website bên thứ ba.",
            foreground="#666666",
        ).pack(anchor="w", pady=(8, 0))

    def _draw_board(self) -> None:
        for square, button in self.buttons.items():
            file = chess.square_file(square)
            rank = chess.square_rank(square)
            piece = self.board.piece_at(square)
            glyph = PIECE_GLYPHS.get(piece.symbol(), "") if piece else ""
            color = LIGHT_SQUARE if (file + rank) % 2 else DARK_SQUARE
            if square in self.legal_targets:
                color = LEGAL_SQUARE
            if square == self.selected_square:
                color = SELECTED_SQUARE
            button.configure(text=glyph, bg=color, activebackground=color, fg="#222222")

    def _on_square_click(self, square: chess.Square) -> None:
        if not self.running or self.game_over or self.engine_thinking or self._is_ai_turn():
            return
        piece = self.board.piece_at(square)
        if self.selected_square is None:
            if piece and piece.color == self.board.turn:
                self.selected_square = square
                self.legal_targets = {move.to_square for move in self.board.legal_moves if move.from_square == square}
        else:
            candidates = [
                move for move in self.board.legal_moves
                if move.from_square == self.selected_square and move.to_square == square
            ]
            if candidates:
                move = next((m for m in candidates if m.promotion == chess.QUEEN), candidates[0])
                self._make_move(move, source="Bạn")
            elif piece and piece.color == self.board.turn:
                self.selected_square = square
                self.legal_targets = {move.to_square for move in self.board.legal_moves if move.from_square == square}
            else:
                self.selected_square = None
                self.legal_targets.clear()
        self._draw_board()

    def _ai_colors(self) -> set[chess.Color]:
        mode = self.ai_mode.get()
        if mode == "Đen (AI)":
            return {chess.BLACK}
        if mode == "Trắng (AI)":
            return {chess.WHITE}
        if mode == "Cả hai (AI vs AI)":
            return {chess.WHITE, chess.BLACK}
        return set()

    def _is_ai_turn(self) -> bool:
        return self.board.turn in self._ai_colors()

    def _validate_minutes(self) -> float:
        try:
            minutes = float(self.initial_minutes.get().strip())
        except ValueError as exc:
            raise ValueError("Số phút phải là một số hợp lệ.") from exc
        if not 0.1 <= minutes <= 180:
            raise ValueError("Thời gian mỗi bên phải nằm trong khoảng 0.1 đến 180 phút.")
        return minutes

    def start_game(self) -> None:
        if self.game_over:
            self.reset_game()
        if not self.clock_initialized:
            try:
                minutes = self._validate_minutes()
            except ValueError as exc:
                messagebox.showerror("Thời gian không hợp lệ", str(exc))
                return
            self.remaining = {chess.WHITE: minutes * 60.0, chess.BLACK: minutes * 60.0}
            self.white_clock_var.set(self._format_clock(self.remaining[chess.WHITE]))
            self.black_clock_var.set(self._format_clock(self.remaining[chess.BLACK]))
            self.clock_initialized = True
        if not self.running:
            self.running = True
            self.last_tick = time.monotonic()
        if self._is_ai_turn():
            self._ensure_engine_then_move()
        else:
            self.status_var.set("Ván đang chạy. Chọn quân rồi chọn ô đích để đi.")

    def pause_game(self) -> None:
        self.running = False
        self.status_var.set("Đã tạm dừng đồng hồ và ván cờ.")

    def reset_game(self) -> None:
        try:
            minutes = self._validate_minutes()
        except ValueError as exc:
            messagebox.showerror("Thời gian không hợp lệ", str(exc))
            return
        self.running = False
        self.game_over = False
        self.engine_thinking = False
        self.board = chess.Board(self.initial_fen)
        self.clock_initialized = False
        self.remaining = {chess.WHITE: minutes * 60.0, chess.BLACK: minutes * 60.0}
        self.selected_square = None
        self.legal_targets.clear()
        self.white_clock_var.set(self._format_clock(self.remaining[chess.WHITE]))
        self.black_clock_var.set(self._format_clock(self.remaining[chess.BLACK]))
        self.fen_var.set(self.board.fen())
        self._draw_board()
        self.status_var.set("Đã đặt lại đồng hồ. Nhấn Bắt đầu / tiếp tục.")

    def load_fen(self) -> None:
        try:
            board = chess.Board(self.fen_var.get().strip())
            if not board.is_valid():
                raise ValueError("Vị trí không hợp lệ theo luật cờ vua.")
        except ValueError as exc:
            messagebox.showerror("FEN không hợp lệ", str(exc))
            return
        self.pause_game()
        self.board = board
        self.initial_fen = self.board.fen()
        self.clock_initialized = False
        self.game_over = False
        self.engine_thinking = False
        self.selected_square = None
        self.legal_targets.clear()
        self.fen_var.set(self.board.fen())
        self._draw_board()
        self.status_var.set("Đã nạp vị trí. Hãy kiểm tra lượt đi và quyền nhập thành trước khi bắt đầu.")

    def import_image(self) -> None:
        path = filedialog.askopenfilename(
            title="Chọn ảnh bàn cờ",
            filetypes=(("Ảnh", "*.png *.jpg *.jpeg *.webp *.bmp"), ("Tất cả", "*.*")),
        )
        if not path:
            return
        self.status_var.set("Đang nhận diện ảnh bàn cờ…")

        def worker() -> None:
            try:
                fen = recognize_image(path)
                self.root.after(0, lambda: self._on_image_recognized(fen))
            except Exception as exc:
                self.root.after(0, lambda message=str(exc): self._show_recognition_error(message))

        threading.Thread(target=worker, daemon=True).start()

    def _on_image_recognized(self, fen: str) -> None:
        self.fen_var.set(fen)
        try:
            board = chess.Board(fen)
        except ValueError as exc:
            self._show_recognition_error(str(exc))
            return
        self.pause_game()
        self.board = board
        self.initial_fen = self.board.fen()
        self.clock_initialized = False
        self.game_over = False
        self.engine_thinking = False
        self.selected_square = None
        self.legal_targets.clear()
        self._draw_board()
        self.status_var.set(
            "Đã nhận diện vị trí. Hãy kiểm tra quân, màu đang đi và quyền nhập thành; ảnh không thể cho biết chắc các quyền lịch sử này."
        )

    def _show_recognition_error(self, message: str) -> None:
        self.status_var.set("Nhận diện ảnh thất bại.")
        messagebox.showerror("Không nhận diện được bàn cờ", message)

    def install_engine(self) -> None:
        if self.engine_path and self.engine_path.exists():
            self.detail_var.set(f"Đã tìm thấy Stockfish: {self.engine_path}")
            return
        self.detail_var.set("Đang tải Stockfish 19 từ release chính thức…")
        self.status_var.set("Đang cài engine. Không đóng ứng dụng trong lúc tải.")

        def worker() -> None:
            try:
                path = install_stockfish19()
                self.root.after(0, lambda: self._on_engine_installed(path))
            except Exception as exc:
                self.root.after(0, lambda message=str(exc): self._on_engine_install_error(message))

        threading.Thread(target=worker, daemon=True).start()

    def _on_engine_installed(self, path: Path) -> None:
        self.engine_path = path
        self.detail_var.set(f"Stockfish 19 sẵn sàng: {path}")
        self.status_var.set("Cài Stockfish 19 thành công.")

    def _on_engine_install_error(self, message: str) -> None:
        self.detail_var.set("Chưa cài được Stockfish 19.")
        self.status_var.set("Cài engine thất bại.")
        messagebox.showerror("Lỗi cài Stockfish", message)

    def _ensure_engine_then_move(self) -> None:
        if self.engine_thinking or not self.running or self.game_over:
            return
        self.engine_path = find_engine()
        if self.engine_path is None:
            self.engine_thinking = True
            self.detail_var.set("Đang tải Stockfish 19 lần đầu…")

            def worker_install() -> None:
                try:
                    path = install_stockfish19()
                    self.root.after(0, lambda: self._after_auto_install(path))
                except Exception as exc:
                    self.root.after(0, lambda message=str(exc): self._auto_install_failed(message))

            threading.Thread(target=worker_install, daemon=True).start()
            return
        self._start_engine_search()

    def _after_auto_install(self, path: Path) -> None:
        self.engine_path = path
        self.engine_thinking = False
        self.detail_var.set(f"Stockfish 19 sẵn sàng: {path}")
        self._start_engine_search()

    def _auto_install_failed(self, message: str) -> None:
        self.engine_thinking = False
        self.running = False
        messagebox.showerror("Không thể cài Stockfish", message)

    def _start_engine_search(self) -> None:
        if not self.running or self.game_over or self.engine_thinking:
            return
        if not self._is_ai_turn():
            return
        snapshot_fen = self.board.fen()
        board_copy = self.board.copy(stack=False)
        color = board_copy.turn
        remaining = self.remaining[color]
        self.engine_thinking = True
        self.status_var.set("Stockfish đang đánh giá vị trí…")

        def worker() -> None:
            engine: chess.engine.SimpleEngine | None = None
            try:
                engine = chess.engine.SimpleEngine.popen_uci(str(self.engine_path))
                engine.configure({"Threads": 2, "Hash": 128})
                move, decision, depth = get_engine_move(engine, board_copy, remaining)
                self.root.after(0, lambda: self._apply_engine_move(snapshot_fen, move, decision, depth))
            except Exception as exc:
                self.root.after(0, lambda message=str(exc): self._engine_failed(message))
            finally:
                if engine is not None:
                    try:
                        engine.quit()
                    except chess.engine.EngineError:
                        pass

        threading.Thread(target=worker, daemon=True).start()

    def _apply_engine_move(self, snapshot_fen: str, move: chess.Move, decision: object, depth: int | None) -> None:
        self.engine_thinking = False
        if self.board.fen() != snapshot_fen or not self.running or self.game_over:
            return
        color_name = "Trắng" if self.board.turn == chess.WHITE else "Đen"
        self._make_move(move, source=f"AI {color_name}")
        complexity = getattr(decision, "complexity", 0.0)
        seconds = getattr(decision, "seconds", 0.0)
        reason = getattr(decision, "reason", "")
        depth_text = f", depth {depth}" if depth else ""
        self.detail_var.set(
            f"Stockfish 19: {move.uci()} · nghĩ {seconds:.2f}s · độ phức tạp {complexity:.2f}{depth_text}. {reason}"
        )
        if self.running and not self.game_over and self._is_ai_turn():
            self.root.after(80, self._ensure_engine_then_move)

    def _engine_failed(self, message: str) -> None:
        self.engine_thinking = False
        self.running = False
        self.status_var.set("Engine gặp lỗi; ván đã dừng để tránh đi sai.")
        messagebox.showerror("Stockfish gặp lỗi", message)

    def _make_move(self, move: chess.Move, source: str) -> None:
        if move not in self.board.legal_moves:
            return
        san = self.board.san(move)
        self.board.push(move)
        self.selected_square = None
        self.legal_targets.clear()
        self.fen_var.set(self.board.fen())
        self._draw_board()
        self.status_var.set(f"{source}: {san} ({move.uci()})")
        if self.board.is_game_over(claim_draw=True):
            self.game_over = True
            self.running = False
            outcome = self.board.outcome(claim_draw=True)
            termination = outcome.termination.name if outcome else "kết thúc"
            self.status_var.set(f"Ván kết thúc: {self.board.result(claim_draw=True)} — {termination}")
        elif self._is_ai_turn():
            self.root.after(80, self._ensure_engine_then_move)

    def _heartbeat(self) -> None:
        now = time.monotonic()
        if self.running and not self.game_over:
            elapsed = max(0.0, now - self.last_tick)
            self.remaining[self.board.turn] -= elapsed
            if self.remaining[self.board.turn] <= 0:
                self.remaining[self.board.turn] = 0
                loser = "Trắng" if self.board.turn == chess.WHITE else "Đen"
                self.running = False
                self.game_over = True
                self.status_var.set(f"{loser} hết giờ.")
            self.last_tick = now
        else:
            self.last_tick = now
        self.white_clock_var.set(self._format_clock(self.remaining[chess.WHITE]))
        self.black_clock_var.set(self._format_clock(self.remaining[chess.BLACK]))
        self.root.after(100, self._heartbeat)

    @staticmethod
    def _format_clock(seconds: float) -> str:
        total = max(0, int(seconds))
        minutes, secs = divmod(total, 60)
        tenths = int((max(0.0, seconds) - int(max(0.0, seconds))) * 10)
        return f"{minutes:02d}:{secs:02d}.{tenths}"

    def _on_close(self) -> None:
        self.running = False
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    try:
        style = ttk.Style(root)
        if "vista" in style.theme_names():
            style.theme_use("vista")
    except tk.TclError:
        pass
    ChessCompanionApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
