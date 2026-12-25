# Screen Chess Assistant — Stockfish 19

**This is a Windows screen-observation and chess-analysis assistant, not a chess game.**

It captures a selected monitor, detects a chessboard anywhere in the screenshot, tracks legal moves between captures, and displays Stockfish 19 recommendations plus an independent Chess.com-style move-quality estimate.

## What it does

- Captures a selected physical monitor with mss.
- Detects a chessboard anywhere in the full screenshot with chessimg2pos (board location, orientation, confidence and FEN piece placement).
- Tracks a single legal move from one observed position to the next.
- Shows the best move, UCI, evaluation, depth, top candidate lines, and adaptive search time.
- Reviews the move just played with labels inspired by Chess.com Game Review: Brilliant, Great, Best, Excellent, Good, Inaccuracy, Mistake, Miss and Blunder.
- Mirrors a user-supplied clock and switches the running side when a move is detected.
- Downloads the official Stockfish 19 Windows engine when needed.

The move-quality labels are **an independent approximation**, not Chess.com's proprietary classification or accuracy algorithm. The current model does not include a full opening book, so it does not yet award the Book label.

## Important limitations

- The app suggests moves and reviews positions. It does not inject mouse/keyboard input into third-party chess websites or play online games for the user.
- The app does not OCR the website clock. Enter the current remaining time when starting observation; the local mirrored clock counts down and switches side when a new move is detected.
- A screenshot cannot reveal whose turn it is, castling rights or en-passant history. Before starting in the middle of a game, enter a complete FEN in the FEN field. For a fresh game, choose the correct side to move and castling rights (usually KQkq at the start).
- The tracker matches one legal move between consecutive observations. If multiple moves happen between screenshots, or the page changes to a new game, use a fresh FEN and click Nạp FEN / đồng bộ lại.
- Board detection can fail when the board is tiny, covered, animated, or shown with unusual piece sets. Increase the screen resolution or move the board into view.
- The search-time policy is a heuristic. An extremely difficult position may receive up to about 2 minutes with a 10-minute clock, but the budget shrinks when the remaining time is low.

## Install (Windows 10/11)

Requirements: Python 3.12 (64-bit recommended), internet access for installing packages, downloading the recognition model and downloading Stockfish 19.

1. Download this repository using Code → Download ZIP, then extract it.
2. Install Python 3.12 and enable the Python Launcher.
3. Double-click setup_windows.bat.
4. When installation finishes, the app opens. Later, double-click run_windows.bat.

Or use PowerShell in the extracted folder:

~~~powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python app.py
~~~

If PowerShell blocks activation:

~~~powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
~~~

The first board-recognition run downloads model weights (about 170 MB) into the local user cache. The first Stockfish use downloads the Windows engine from the official Stockfish 19 release.

## How to use

1. Open the chess position on the monitor you want to observe.
2. Start Screen Chess Assistant.
3. Select the monitor containing the board. The detector searches the whole monitor image, so you do not need to crop the board manually.
4. Set the side to move and castling rights if this is the first observed position. If you have the exact full FEN, enter it in the FEN field instead.
5. Enter the current remaining clock time in minutes for the two sides. For a new 10-minute game enter 10.
6. Keep the screen board visible and click BẮT ĐẦU QUAN SÁT. Chụp / quét ngay can test recognition once.
7. When a move is detected, the app shows its move-quality label. Stockfish then searches the new position and displays its best suggestion, evaluation and principal variations.
8. If the tracker loses sync, enter a current full FEN and click Nạp FEN / đồng bộ lại.

## Move-quality labels

The app estimates expected-points loss using engine evaluations and a smooth centipawn-to-score curve. It uses the following approximate categories:

- **Best**: virtually no expected-score loss against the engine's top line.
- **Excellent / Good**: small expected-score loss.
- **Inaccuracy / Mistake / Blunder**: increasingly large expected-score loss.
- **Miss**: a large winning opportunity was not taken.
- **Great / Brilliant**: conservative special-case heuristics for a critical best move or a sound piece sacrifice.
- **Forced**: only one legal move was available.

These labels help explain the engine output; they are not guaranteed to match Chess.com for the same move. Official Chess.com Game Review uses its own Expected Points model and special-case rules.

## Adaptive thinking time

The app first probes with MultiPV, then estimates complexity from legal move count, tactical options and how close the leading engine evaluations are. Obvious positions should return quickly; complex positions can receive tens of seconds or around two minutes, subject to the remaining clock and a time reserve.

## Project structure

~~~text
app.py
core/
  board_tracker.py
  engine_manager.py
  move_evaluator.py
  recognition.py
  screen_capture.py
  suggestion.py
  time_manager.py
tests/
requirements.txt
requirements-dev.txt
setup_windows.bat
run_windows.bat
~~~

## Tests

~~~powershell
pip install -r requirements-dev.txt
python -m pytest -q
~~~

## Upstream projects

- Stockfish 19: https://github.com/official-stockfish/Stockfish/releases/tag/sf_19
- chessimg2pos: https://pypi.org/project/chessimg2pos/
- python-chess: https://python-chess.readthedocs.io/
- mss: https://python-mss.readthedocs.io/

Stockfish is downloaded from the official release at runtime; the engine binary is not committed to this repository.
