# Screen Chess Assistant — Stockfish 19

**Windows screen-observation assistant with one best-move arrow overlay. It is not a chess game.**

The app captures a selected monitor, recognizes a chessboard anywhere in the screenshot, tracks legal moves, asks Stockfish 19 for the single best move, and draws that move directly over the observed board using a transparent, click-through overlay.

## Main features

- Select a physical monitor; recognition scans the full monitor image.
- Transparent always-on-top overlay draws **one arrow only**: source square → destination square.
- Global hotkey **F8** toggles the arrow overlay without bringing the control window to the front.
- Overlay is configured click-through so normal mouse clicks continue to the window underneath.
- Arrow coordinates use the detected four board corners and account for White-at-bottom or Black-at-bottom orientation.
- Stockfish 19 returns one best move, centipawn/mate evaluation and search depth.
- Adaptive think time: easy positions are quick; complex positions can receive tens of seconds and potentially around two minutes when the clock has time available.
- After a legal move is detected, a separate panel rates that move with approximate labels inspired by Chess.com Game Review (Brilliant, Great, Best, Excellent, Good, Inaccuracy, Mistake, Miss, Blunder).

Move-quality labels are an independent approximation, not Chess.com's proprietary Expected Points or classification algorithm.

## Important boundaries and limitations

- This app provides analysis and an on-screen suggestion. It does not inject mouse/keyboard actions into third-party online chess websites or play online games for the user.
- The current local clock is initialized from the time entered by the user. It then counts down and switches side when a move is detected. It does **not** OCR the website's clock digits yet.
- A screenshot does not reveal whose turn it is, castling rights or en-passant history. At the start of observation, select the correct side to move and castling rights. For a game already in progress, enter a complete FEN.
- The tracker matches one legal move between consecutive scans. If multiple moves occur between scans, or the game restarts, enter a fresh FEN to resynchronize.
- Recognition quality depends on board size, contrast and whether pieces obscure the squares. The board must be visible on the selected monitor.
- F8 can conflict with another application that has registered the same global hotkey. The app reports if registration fails.
- A transparent topmost overlay can behave differently with exclusive-fullscreen applications. Use a normal or borderless window if the overlay is not visible.
- The app is intended for positions and environments where engine assistance is permitted.

## Install (Windows 10/11, 64-bit)

Requirements: Python 3.12, internet access for Python packages, the recognition model and Stockfish 19. The overlay uses pywin32 and is Windows-only.

1. Open this repository and choose **Code → Download ZIP**.
2. Extract the ZIP to a folder such as D:\ScreenChessAssistant.
3. Install Python 3.12 (64-bit) and enable the Python Launcher.
4. Double-click setup_windows.bat.
5. After installation, use run_windows.bat to open the app next time.

PowerShell alternative, from the extracted folder:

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

The first recognition run downloads model files (approximately 170 MB) to the local user cache. Stockfish 19 is downloaded from the official release when the engine is first needed.

## How to use

1. Open the chess position on the monitor you want to observe.
2. Start Screen Chess Assistant.
3. Select that monitor in the app.
4. For a new game, set the side to move and castling rights (usually KQkq before the first move). If starting mid-game, enter a full FEN instead.
5. Enter the current clock time for each side in minutes; for example, 10 for a 10-minute game.
6. Set scan interval to about 1.5 seconds and click **BẮT ĐẦU**. Use **Quét ngay** to test one capture first.
7. Wait until recognition and Stockfish analysis finish. One green arrow appears directly on the detected board, showing the single best move.
8. Press **F8** at any time to hide or show the overlay. The arrow is click-through.
9. When a new legal move appears on the screen, the app detects it, evaluates it and calculates the next best-move arrow.
10. If recognition loses synchronization, enter the current full FEN and click **Nạp FEN / đồng bộ**.

## Move quality labels

The panel rates the move that was just played. The suggested move is the engine's current best move and is shown with a position evaluation.

- Best: closest to the engine's preferred move.
- Excellent / Good: small estimated loss.
- Inaccuracy / Mistake / Blunder: progressively larger estimated loss.
- Miss: a significant opportunity was missed.
- Great / Brilliant: special-case heuristics; not guaranteed to match Chess.com.
- Forced: only one legal move was available.

## Adaptive search time

The engine first performs a short MultiPV probe to estimate complexity, then runs the final search for the calculated time. Final recommendation uses one line only. Time is capped using remaining clock and a reserve, so the app cannot spend an unlimited amount on one move.

## Project structure

~~~text
app.py
core/
  board_tracker.py
  engine_manager.py
  move_evaluator.py
  overlay.py
  recognition.py
  screen_capture.py
  suggestion.py
  time_manager.py
  windows_hotkey.py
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

The coordinate mapping for both board orientations and the legal-move tracker have unit tests. The GUI and click-through behavior still need a real Windows desktop test.

## Upstream projects

- Stockfish 19: https://github.com/official-stockfish/Stockfish/releases/tag/sf_19
- chessimg2pos: https://pypi.org/project/chessimg2pos/
- python-chess: https://python-chess.readthedocs.io/
- mss: https://python-mss.readthedocs.io/
- pywin32: https://github.com/mhammond/pywin32

Stockfish is downloaded from its official release at runtime; no engine binary is committed to this repository.
