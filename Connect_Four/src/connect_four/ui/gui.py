"""Giao dien pygame nang cao cho Connect Four.

Chuc nang:
    - Man hinh chon truc quan: chon truc tiep Nguoi choi hoac 6 cap do AI (Random -> DQN)
      cho tung ben X/O, nut Doi ben, tuy chinh nhanh Depth (Alpha-Beta) va Simulations (MCTS).
    - Ban co 3D co chieu sau: hieu ung roi quan co gia toc & nay nhe, highlight cot
      dang tro, ghost piece o o se roi xuong, duong noi & phat sang 4 quan thang.
    - Bang dieu khien trong van: Hoan tac (Undo / Z), Tam dung AI vs AI (Space),
      chinh toc do AI (Nhanh / Vua / Cham), hien thi thong ke tim kiem & lich su nuoc di.

Phim tat trong van: R = van moi, Z = hoan tac, Space = tam dung/tiep tuc, M = menu, Esc = thoat.

Chay tu thu muc Connect_Four:
    PYTHONPATH=src python -m connect_four.ui.gui
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path
from secrets import randbits
import threading
import time
from typing import Callable

from connect_four.agents import AGENTS, Agent, SearchStats, make_agent
from connect_four.game.base import ConnectFourGame
from connect_four.game.constants import COLS, PLAYER_1, PLAYER_2, ROWS, WIN_LENGTH
from connect_four.game.engine import ConnectFour

HUMAN = "human"
SYMBOL = {PLAYER_1: "X", PLAYER_2: "O"}

AGENT_LABELS: dict[str, tuple[str, str]] = {
    "human": ("Người chơi", "Tự chọn cột"),
    "random": ("Cấp 1 · Random", "Ngẫu nhiên"),
    "heuristic": ("Cấp 2 · Heuristic", "Luật & lượng giá"),
    "alphabeta": ("Cấp 3 · Alpha-Beta", "Tìm kiếm cắt tỉa"),
    "mcts": ("Cấp 4 · MCTS", "Cây Monte Carlo"),
    "nn": ("Cấp 5 · CNN", "Mạng học giám sát"),
    "dqn": ("Cấp 6 · DQN", "Học tăng cường"),
}

MCTS_SIM_PRESETS = (200, 500, 1000, 2000, 5000)
AI_SPEED_PRESETS = (
    ("Nhanh", 0.08),
    ("Vừa", 0.35),
    ("Chậm", 0.80),
)

# Thong tin gioi thieu & so lieu giai dau 3.000 van mac dinh (y6_default)
AGENT_GUIDE: tuple[dict[str, str], ...] = (
    {
        "key": "random",
        "title": "Cấp 1 · Random",
        "method": "Chọn ngẫu nhiên đều trong các cột hợp lệ (~0.003 ms/nước).",
        "strength": "Cực nhanh, dùng làm mốc đối chứng cơ bản.",
        "weakness": "Không nhìn thắng/thua; đạt 7,3% điểm toàn giải.",
    },
    {
        "key": "heuristic",
        "title": "Cấp 2 · Heuristic",
        "method": "Ưu tiên thắng ngay, chặn đối thủ, đánh giá chuỗi 2-3 & cột giữa (~0.22 ms).",
        "strength": "Rất nhanh; đạt 100% điểm trước Random và 91,2% trước DQN.",
        "weakness": "Chỉ nhìn 1 bước, dễ dính bẫy 2 nước của Alpha-Beta/MCTS.",
    },
    {
        "key": "alphabeta",
        "title": "Cấp 3 · Alpha-Beta",
        "method": "Tìm kiếm cây đối kháng Negamax + cắt tỉa Alpha-Beta (~38.1 ms).",
        "strength": "Tính sâu chiến thuật (79.3% điểm tổng), áp đảo Heuristic & CNN.",
        "weakness": "Chậm hơn khi tăng depth; ngang ngửa sát nút với MCTS (48.7%).",
    },
    {
        "key": "mcts",
        "title": "Cấp 4 · MCTS (UCT)",
        "method": "Cây Monte Carlo 4 bước (1000 mô phỏng mặc định, ~20.7 ms).",
        "strength": "Mạnh nhất giải đấu mặc định (81.7%), nhỉnh hơn Alpha-Beta (51.2%).",
        "weakness": "Tốn thời gian nếu tăng mô phỏng; phụ thuộc chất lượng rollout.",
    },
    {
        "key": "nn",
        "title": "Cấp 5 · CNN (Học giám sát)",
        "method": "Mạng CNN dự đoán nước đi học từ nhãn của Alpha-Beta (~0.60 ms).",
        "strength": "Suy luận dưới 1 ms; đạt 98,8% điểm trước Random và 89,5% trước DQN.",
        "weakness": "Không tìm kiếm cây; đạt 23,3% điểm trước Alpha-Beta và 21,3% trước MCTS.",
    },
    {
        "key": "dqn",
        "title": "Cấp 6 · DQN (Học tăng cường)",
        "method": "Deep Q-Network học giá trị Q(s, a) qua Replay Buffer (~0.46 ms).",
        "strength": "Tự học từ tương tác; đạt 65,7% điểm trước Random.",
        "weakness": "Chưa ổn định trước đối thủ chiến thuật (17,9% điểm toàn giải).",
    },
)

H2H_ORDER = ("mcts", "alphabeta", "heuristic", "nn", "dqn", "random")
H2H_SHORT = {
    "mcts": "MCTS",
    "alphabeta": "AlphaBeta",
    "heuristic": "Heuristic",
    "nn": "CNN",
    "dqn": "DQN",
    "random": "Random",
}
H2H_OVERALL = {
    "mcts": 81.7,
    "alphabeta": 79.3,
    "heuristic": 59.2,
    "nn": 54.7,
    "dqn": 17.9,
    "random": 7.3,
}
# Diem doi dau (%) cua tac tu hang khi gap tac tu cot (nguon: y6_default_score_matrix.csv)
H2H_MATRIX: dict[str, dict[str, float | None]] = {
    "mcts": {"mcts": None, "alphabeta": 51.2, "heuristic": 78.7, "nn": 78.7, "dqn": 99.8, "random": 100.0},
    "alphabeta": {"mcts": 48.7, "alphabeta": None, "heuristic": 76.0, "nn": 76.7, "dqn": 96.0, "random": 99.0},
    "heuristic": {"mcts": 21.2, "alphabeta": 24.0, "heuristic": None, "nn": 59.5, "dqn": 91.2, "random": 100.0},
    "nn": {"mcts": 21.3, "alphabeta": 23.3, "heuristic": 40.5, "nn": None, "dqn": 89.5, "random": 98.8},
    "dqn": {"mcts": 0.2, "alphabeta": 4.0, "heuristic": 8.8, "nn": 10.5, "dqn": None, "random": 65.7},
    "random": {"mcts": 0.0, "alphabeta": 1.0, "heuristic": 0.0, "nn": 1.3, "dqn": 34.3, "random": None},
}


def _make_demo_agent(name: str, seed: int, **extra_kwargs) -> Agent:
    kwargs: dict[str, object] = {"seed": seed, **extra_kwargs}
    checkpoint_dir = {"nn": "level5_cnn", "dqn": "level6_dqn"}.get(name)
    if checkpoint_dir is not None and "checkpoint" not in kwargs:
        checkpoint = Path(__file__).resolve().parents[3] / "checkpoints" / checkpoint_dir / "final.pt"
        kwargs["checkpoint"] = checkpoint
    return make_agent(name, **kwargs)


def winning_cells(board, player: int) -> list[tuple[int, int]]:
    """Cac o (hang, cot) nam trong mot day `WIN_LENGTH` quan lien tiep cua `player`."""
    cells: set[tuple[int, int]] = set()
    for dr, dc in ((0, 1), (1, 0), (1, 1), (-1, 1)):
        for r in range(ROWS):
            for c in range(COLS):
                line = [(r + dr * k, c + dc * k) for k in range(WIN_LENGTH)]
                if all(
                    0 <= rr < ROWS and 0 <= cc < COLS and board[rr][cc] == player
                    for rr, cc in line
                ):
                    cells.update(line)
    return sorted(cells)


def landing_row(board, col: int) -> int | None:
    """Hang trong thap nhat cua cot `col`, hoac None neu cot da day."""
    if not (0 <= col < COLS):
        return None
    for r in range(ROWS):
        if board[r][col] == 0:
            return r
    return None


class GameController:
    """Trang thai mot van + dieu phoi luot di giua nguoi va tac tu (khong phu thuoc pygame)."""

    def __init__(
        self,
        names: dict[int, str],
        agent_factory: Callable[..., Agent] | None = None,
        game_factory: Callable[[], ConnectFourGame] = ConnectFour,
        seed: int | None = None,
        agent_kwargs: dict[int, dict[str, object]] | None = None,
    ) -> None:
        self.names = dict(names)
        self._agent_factory = agent_factory or _make_demo_agent
        self._game_factory = game_factory
        self._seed = seed
        self._agent_kwargs = {
            PLAYER_1: dict((agent_kwargs or {}).get(PLAYER_1, {})),
            PLAYER_2: dict((agent_kwargs or {}).get(PLAYER_2, {})),
        }
        self._lock = threading.Lock()
        self.new_game()

    # --- khoi tao van moi -------------------------------------------------
    def new_game(self) -> None:
        with self._lock:
            self._token = getattr(self, "_token", 0) + 1  # bo qua ket qua cua luong cu
            self._result: tuple | None = None
        self._thread: threading.Thread | None = None
        self.game = self._game_factory()
        self.agents: dict[int, Agent | None] = {PLAYER_1: None, PLAYER_2: None}
        self.last_ms: dict[int, float | None] = {PLAYER_1: None, PLAYER_2: None}
        self.last_stats: dict[int, SearchStats | None] = {PLAYER_1: None, PLAYER_2: None}
        self.last_col: int | None = None
        self.last_move: tuple[int, int, int] | None = None  # (row, col, player)
        self.error: str | None = None
        self.message: str = ""
        self.moved = False  # True ngay sau khi mot nuoc duoc ap dung (de GUI dat nhip)
        self.paused = False
        game_seed = randbits(63) if self._seed is None else self._seed
        for offset, player in enumerate((PLAYER_1, PLAYER_2)):
            name = self.names[player]
            if name == HUMAN:
                continue
            try:
                kwargs = self._agent_kwargs.get(player, {})
                agent = self._agent_factory(name, seed=game_seed + offset, **kwargs)
                agent.reset()
                self.agents[player] = agent
            except Exception as exc:  # tac tu chua cai dat / thieu checkpoint / thieu torch
                self.error = f"Không tạo được tác tử '{name}': {exc}"

    # --- truy van ---------------------------------------------------------
    @property
    def blocked(self) -> bool:
        return self.error is not None

    @property
    def thinking(self) -> bool:
        return self._thread is not None

    def is_human_turn(self) -> bool:
        return not self.game.is_terminal() and self.agents[self.game.current_player] is None and not self.blocked

    def is_ai_vs_ai(self) -> bool:
        return self.agents[PLAYER_1] is not None and self.agents[PLAYER_2] is not None

    def winning_cells(self) -> list[tuple[int, int]]:
        winner = self.game.winner()
        return [] if winner is None else winning_cells(self.game.board, winner)

    def label(self, player: int) -> str:
        name = self.names[player]
        title = AGENT_LABELS.get(name, (name, ""))[0]
        return f"{title} ({SYMBOL[player]})"

    def status(self) -> str:
        if self.blocked:
            return self.error or ""
        if self.game.is_terminal():
            winner = self.game.winner()
            return "Hòa! Bàn cờ đã đầy." if winner is None else f"{self.label(winner)} thắng!"
        if self.paused:
            return f"Đang tạm dừng · Lượt {self.label(self.game.current_player)}"
        who = self.label(self.game.current_player)
        return f"Lượt: {who}" + (" — đang nghĩ..." if self.thinking else "")

    # --- nuoc di cua nguoi & hoan tac -------------------------------------
    def human_move(self, col: int) -> bool:
        if not self.is_human_turn() or self.thinking:
            return False
        if not self.game.is_legal(col):
            self.message = f"Cột {col} đã đầy"
            return False
        self.message = ""
        row = landing_row(self.game.board, col)
        player = self.game.current_player
        self.last_col = col
        self.last_ms[player] = None
        self.last_stats[player] = None
        self.game.step(col)
        self.last_move = (row if row is not None else 0, col, player)
        self.moved = True
        return True

    def can_undo(self) -> bool:
        return len(self.game.moves_played()) > 0 and not self.blocked

    def undo(self) -> bool:
        """Hoan tac nuoc di. Neu dang choi voi AI thi lui ve luot gan nhat cua nguoi."""
        if not self.can_undo():
            return False
        with self._lock:
            self._token += 1
            self._result = None
        self._thread = None

        steps = 1
        # Neu nguoi dau voi AI va dang den luot nguoi (hoac van ket thuc sau nuoc AI), lui 2 nuoc neu du
        has_human = HUMAN in (self.names[PLAYER_1], self.names[PLAYER_2])
        if has_human and len(self.game.moves_played()) >= 2:
            last_mover = PLAYER_1 if len(self.game.moves_played()) % 2 == 1 else PLAYER_2
            if self.names[last_mover] != HUMAN:
                steps = 2

        for _ in range(steps):
            if len(self.game.moves_played()) > 0:
                self.game.undo()

        moves = list(self.game.moves_played())
        self.last_col = moves[-1] if moves else None
        self.last_move = None
        self.message = "Đã hoàn tác"
        self.moved = False
        return True

    # --- nuoc di cua tac tu -----------------------------------------------
    def update(self, block: bool = False, allow_start: bool = True) -> None:
        """Ap dung nuoc cua tac tu neu da xong; bat dau suy nghi neu den luot tac tu."""
        self.moved = False
        for _ in range(2):
            if self._thread is not None:
                if block:
                    self._thread.join()
                if not self._thread.is_alive():
                    self._thread = None
                    self._apply_result()
            if (
                self._thread is None
                and allow_start
                and not self.paused
                and not self.blocked
                and not self.game.is_terminal()
                and self.agents[self.game.current_player] is not None
            ):
                self._start_thinking()
                if block:
                    continue
            break

    def _start_thinking(self) -> None:
        player = self.game.current_player
        agent = self.agents[player]
        snapshot = self.game.clone()
        token = self._token

        def work() -> None:
            start = time.perf_counter()
            try:
                col = agent.choose(snapshot)
                stats = getattr(agent, "last_stats", None)
                outcome = (token, player, col, (time.perf_counter() - start) * 1000, stats, None)
            except Exception as exc:
                outcome = (token, player, None, 0.0, None, exc)
            with self._lock:
                if token == self._token:
                    self._result = outcome

        self._thread = threading.Thread(target=work, daemon=True)
        self._thread.start()

    def _apply_result(self) -> None:
        with self._lock:
            outcome, self._result = self._result, None
        if outcome is None:
            return
        token, player, col, ms, stats, exc = outcome
        if token != self._token or player != self.game.current_player:
            return
        if exc is not None:
            kind = "chưa được cài đặt" if isinstance(exc, NotImplementedError) else f"bị lỗi: {exc}"
            self.error = f"Tác tử '{self.names[player]}' {kind}"
            return
        if not self.game.is_legal(col):
            self.error = f"Tác tử '{self.names[player]}' trả về nước không hợp lệ: {col!r}"
            return
        col_i = int(col)
        row = landing_row(self.game.board, col_i)
        self.last_col = col_i
        self.last_ms[player] = ms
        self.last_stats[player] = stats
        self.game.step(col_i)
        self.last_move = (row if row is not None else 0, col_i, player)
        self.moved = True


# ======================================================================
# Phan ve (can pygame)
# ======================================================================
CELL = 86
BOARD_X = 36
BOARD_Y = 104
BOARD_W = COLS * CELL
BOARD_H = ROWS * CELL
PANEL_X = BOARD_X + BOARD_W + 32
PANEL_W = 360
WINDOW_W = PANEL_X + PANEL_W + 32
WINDOW_H = BOARD_Y + BOARD_H + 56

# Bang mau hien dai (Dark Slate + Royal Blue Board)
BG = (15, 23, 42)
SURFACE = (30, 41, 59)
SURFACE_ALT = (38, 51, 74)
BORDER = (51, 65, 85)
BOARD_COLOR = (29, 78, 216)
BOARD_SHADOW = (15, 39, 108)
BOARD_RIM = (59, 130, 246)
HOLE = (13, 20, 38)
COL_HOVER = (255, 255, 255, 18)

COLORS = {
    PLAYER_1: (239, 68, 68),
    PLAYER_2: (250, 204, 21),
}
DISC_DARK = {
    PLAYER_1: (153, 27, 27),
    PLAYER_2: (161, 98, 7),
}
DISC_LIGHT = {
    PLAYER_1: (252, 165, 165),
    PLAYER_2: (254, 240, 138),
}

TEXT = (241, 245, 249)
MUTED = (148, 163, 184)
ACCENT = (56, 189, 248)
GOOD = (74, 222, 128)
BAD = (248, 113, 113)
WARN = (251, 191, 36)
BUTTON = (51, 65, 85)
BUTTON_HOT = (71, 85, 105)
PRIMARY = (37, 99, 235)
PRIMARY_HOT = (59, 130, 246)


def _load_font(pg, size: int, bold: bool = False):
    candidates = [
        "sfprodisplay",
        "sfprotext",
        "helveticaneue",
        "arial",
        "inter",
        "roboto",
        "dejavusans",
        "notosans",
    ]
    matched = pg.font.match_font(",".join(candidates), bold=bold)
    if matched:
        return pg.font.Font(matched, size)
    return pg.font.Font(None, size)


class GuiApp:
    """Vong lap su kien + ve. Tach rieng `handle_event`/`update`/`draw` de test headless."""

    def __init__(
        self,
        agent_a: str = HUMAN,
        agent_b: str = "random",
        agent_factory: Callable[..., Agent] | None = None,
        seed: int | None = None,
    ) -> None:
        import pygame

        self.pg = pygame
        pygame.init()
        pygame.display.set_caption("Connect Four AI — Cấp 1–6 (UI Demo)")
        self.screen = pygame.display.set_mode((WINDOW_W, WINDOW_H))
        self.clock = pygame.time.Clock()

        self.font_title = _load_font(pygame, 34, bold=True)
        self.font_h2 = _load_font(pygame, 22, bold=True)
        self.font = _load_font(pygame, 18, bold=False)
        self.font_bold = _load_font(pygame, 18, bold=True)
        self.font_small = _load_font(pygame, 14, bold=False)
        self.font_tiny = _load_font(pygame, 12, bold=False)

        self.options = [HUMAN, "random", "heuristic", "alphabeta", "mcts", "nn", "dqn"]
        for name in sorted(AGENTS):
            if name not in self.options:
                self.options.append(name)
        for name in (agent_a, agent_b):
            if name not in self.options:
                if agent_factory is None:
                    raise ValueError(f"Tác tử không hợp lệ: {name!r}. Có sẵn: {self.options}")
                self.options.append(name)

        self.choice = {PLAYER_1: agent_a, PLAYER_2: agent_b}
        self.ab_depth = {PLAYER_1: 5, PLAYER_2: 5}
        self.mcts_sims = {PLAYER_1: 1000, PLAYER_2: 1000}
        self.speed_idx = 1  # "Vua" (0.35s)

        self.agent_factory = agent_factory
        self.seed = seed
        self.state = "menu"  # "menu" | "game" | "guide"
        self._prev_state = "menu"
        self.guide_tab = 0  # 0 = luat choi, 1 = tac tu, 2 = doi dau
        self.controller: GameController | None = None
        self.hover_col: int | None = None
        self.next_agent_time = 0.0
        self.running = True
        self.menu_rects: dict[str, object] = {}
        self.game_rects: dict[str, object] = {}
        self.guide_rects: dict[str, object] = {}

        # Trang thai hieu ung roi quan
        self._drop_anim: dict[str, float | int | bool] | None = None
        self._board_overlay = self._build_board_overlay()

    def _build_board_overlay(self):
        """Tao mat na ban co co lo trong suot de quan roi nam ben trong ban co."""
        pg = self.pg
        surf = pg.Surface((BOARD_W, BOARD_H), pg.SRCALPHA)
        pg.draw.rect(surf, (*BOARD_COLOR, 255), (0, 0, BOARD_W, BOARD_H), border_radius=16)
        pg.draw.rect(surf, (*BOARD_RIM, 120), (0, 0, BOARD_W, BOARD_H), width=2, border_radius=16)
        radius = CELL // 2 - 8
        for r in range(ROWS):
            for c in range(COLS):
                cx = c * CELL + CELL // 2
                cy = (ROWS - 1 - r) * CELL + CELL // 2
                # Vien lom nhe xung quanh lo
                pg.draw.circle(surf, (*BOARD_SHADOW, 255), (cx, cy), radius + 3)
                # Khoet lo trong suot
                pg.draw.circle(surf, (0, 0, 0, 0), (cx, cy), radius)
        return surf

    def _agent_gap(self) -> float:
        return AI_SPEED_PRESETS[self.speed_idx][1]

    def _build_agent_kwargs(self) -> dict[int, dict[str, object]]:
        out: dict[int, dict[str, object]] = {PLAYER_1: {}, PLAYER_2: {}}
        for p in (PLAYER_1, PLAYER_2):
            if self.choice[p] == "alphabeta":
                out[p]["depth"] = self.ab_depth[p]
            elif self.choice[p] == "mcts":
                out[p]["simulations"] = self.mcts_sims[p]
        return out

    # --- dieu khien -------------------------------------------------------
    def start_game(self) -> None:
        self.controller = GameController(
            self.choice,
            agent_factory=self.agent_factory,
            seed=self.seed,
            agent_kwargs=self._build_agent_kwargs(),
        )
        self._drop_anim = None
        self.state = "game"
        self.next_agent_time = time.time() + self._agent_gap()

    def swap_sides(self) -> None:
        self.choice[PLAYER_1], self.choice[PLAYER_2] = self.choice[PLAYER_2], self.choice[PLAYER_1]
        self.ab_depth[PLAYER_1], self.ab_depth[PLAYER_2] = self.ab_depth[PLAYER_2], self.ab_depth[PLAYER_1]
        self.mcts_sims[PLAYER_1], self.mcts_sims[PLAYER_2] = self.mcts_sims[PLAYER_2], self.mcts_sims[PLAYER_1]

    def cycle(self, player: int, step: int = 1) -> None:
        i = self.options.index(self.choice[player])
        self.choice[player] = self.options[(i + step) % len(self.options)]

    def _trigger_drop_anim(self, move: tuple[int, int, int] | None) -> None:
        if move is None:
            return
        row, col, player = move
        target_y = BOARD_Y + (ROWS - 1 - row) * CELL + CELL // 2
        self._drop_anim = {
            "row": row,
            "col": col,
            "player": player,
            "y": float(BOARD_Y - CELL // 2),
            "target_y": float(target_y),
            "vy": 0.0,
            "bounced": False,
        }

    def open_guide(self, tab: int | None = None) -> None:
        if self.state != "guide":
            self._prev_state = self.state
            self.state = "guide"
        if tab is not None:
            self.guide_tab = tab

    def close_guide(self) -> None:
        if self.state == "guide":
            self.state = self._prev_state

    def handle_event(self, event) -> None:
        pg = self.pg
        if event.type == pg.QUIT:
            self.running = False
        elif event.type == pg.KEYDOWN:
            if event.key == pg.K_ESCAPE:
                if self.state == "guide":
                    self.close_guide()
                else:
                    self.running = False
            elif event.key == pg.K_h:
                if self.state == "guide":
                    self.close_guide()
                else:
                    self.open_guide()
            elif self.state == "guide":
                if event.key in (pg.K_1, pg.K_2, pg.K_3):
                    self.guide_tab = event.key - pg.K_1
            elif self.state == "menu" and event.key in (pg.K_RETURN, pg.K_KP_ENTER):
                self.start_game()
            elif self.state == "game":
                if event.key == pg.K_r:
                    self.controller.new_game()
                    self._drop_anim = None
                    self.next_agent_time = time.time() + self._agent_gap()
                elif event.key == pg.K_m:
                    self._drop_anim = None
                    self.state = "menu"
                elif event.key == pg.K_z and self.controller.undo():
                    self._drop_anim = None
                    self.next_agent_time = time.time() + self._agent_gap()
                elif event.key == pg.K_SPACE and self.controller.is_ai_vs_ai():
                    self.controller.paused = not self.controller.paused
        elif event.type == pg.MOUSEMOTION and self.state == "game":
            self.hover_col = self._column_at(event.pos)
        elif event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
            if self.state == "menu":
                self._menu_click(event.pos)
            elif self.state == "guide":
                self._guide_click(event.pos)
            else:
                self._game_click(event.pos)

    def _column_at(self, pos: tuple[int, int]) -> int | None:
        x, y = pos
        if BOARD_X <= x < BOARD_X + BOARD_W and 0 <= y < BOARD_Y + BOARD_H:
            return (x - BOARD_X) // CELL
        return None

    def _menu_click(self, pos) -> None:
        if self.menu_rects.get("guide") and self.menu_rects["guide"].collidepoint(pos):
            self.open_guide(0)
            return
        if self.menu_rects.get("swap") and self.menu_rects["swap"].collidepoint(pos):
            self.swap_sides()
            return
        if self.menu_rects.get("start") and self.menu_rects["start"].collidepoint(pos):
            self.start_game()
            return
        for player in (PLAYER_1, PLAYER_2):
            for opt in self.options:
                rect = self.menu_rects.get(f"p{player}_{opt}")
                if rect and rect.collidepoint(pos):
                    self.choice[player] = opt
                    return
            for delta_key, delta in (("dec", -1), ("inc", 1)):
                rect = self.menu_rects.get(f"p{player}_param_{delta_key}")
                if rect and rect.collidepoint(pos):
                    if self.choice[player] == "alphabeta":
                        self.ab_depth[player] = max(1, min(8, self.ab_depth[player] + delta))
                    elif self.choice[player] == "mcts":
                        idx = MCTS_SIM_PRESETS.index(self.mcts_sims[player])
                        idx = max(0, min(len(MCTS_SIM_PRESETS) - 1, idx + delta))
                        self.mcts_sims[player] = MCTS_SIM_PRESETS[idx]
                    return

    def _guide_click(self, pos) -> None:
        if self.guide_rects.get("back") and self.guide_rects["back"].collidepoint(pos):
            self.close_guide()
            return
        for idx in range(3):
            rect = self.guide_rects.get(f"tab_{idx}")
            if rect and rect.collidepoint(pos):
                self.guide_tab = idx
                return

    def _game_click(self, pos) -> None:
        if self.game_rects.get("guide") and self.game_rects["guide"].collidepoint(pos):
            self.open_guide()
        elif self.game_rects.get("new") and self.game_rects["new"].collidepoint(pos):
            self.controller.new_game()
            self._drop_anim = None
            self.next_agent_time = time.time() + self._agent_gap()
        elif self.game_rects.get("undo") and self.game_rects["undo"].collidepoint(pos):
            if self.controller.undo():
                self._drop_anim = None
                self.next_agent_time = time.time() + self._agent_gap()
        elif self.game_rects.get("menu") and self.game_rects["menu"].collidepoint(pos):
            self._drop_anim = None
            self.state = "menu"
        elif self.game_rects.get("pause") and self.game_rects["pause"].collidepoint(pos):
            self.controller.paused = not self.controller.paused
        else:
            for idx in range(len(AI_SPEED_PRESETS)):
                rect = self.game_rects.get(f"speed_{idx}")
                if rect and rect.collidepoint(pos):
                    self.speed_idx = idx
                    return
            col = self._column_at(pos)
            if col is not None and self.controller.human_move(col):
                self._trigger_drop_anim(self.controller.last_move)
                self.next_agent_time = time.time() + self._agent_gap()

    def update(self) -> None:
        if self.state != "game":
            return
        if self._drop_anim is not None:
            anim = self._drop_anim
            anim["vy"] = float(anim["vy"]) + 3.2
            anim["y"] = float(anim["y"]) + float(anim["vy"])
            if float(anim["y"]) >= float(anim["target_y"]):
                anim["y"] = float(anim["target_y"])
                if not anim["bounced"] and float(anim["vy"]) > 10.0:
                    anim["vy"] = -float(anim["vy"]) * 0.25
                    anim["bounced"] = True
                else:
                    self._drop_anim = None

        allow_start = (self._drop_anim is None) and (time.time() >= self.next_agent_time)
        self.controller.update(allow_start=allow_start)
        if self.controller.moved:
            self._trigger_drop_anim(self.controller.last_move)
            self.next_agent_time = time.time() + self._agent_gap()

    # --- tro giup ve -------------------------------------------------------
    def _text(self, text: str, pos, font=None, color=TEXT) -> None:
        self.screen.blit((font or self.font).render(text, True, color), pos)

    def _wrap_text(self, text: str, font, max_w: int) -> list[str]:
        words = text.split()
        if not words:
            return []
        lines: list[str] = []
        current = words[0]
        for word in words[1:]:
            candidate = f"{current} {word}"
            if font.size(candidate)[0] <= max_w:
                current = candidate
            else:
                lines.append(current)
                current = word
        lines.append(current)
        return lines

    def _card(self, rect, fill=SURFACE, border=BORDER, radius: int = 14) -> None:
        pg = self.pg
        r = pg.Rect(rect)
        pg.draw.rect(self.screen, fill, r, border_radius=radius)
        pg.draw.rect(self.screen, border, r, width=1, border_radius=radius)

    def _button(
        self,
        key: str,
        store: dict,
        rect,
        label: str,
        *,
        primary: bool = False,
        active: bool = False,
        disabled: bool = False,
        font=None,
    ) -> None:
        pg = self.pg
        r = pg.Rect(rect)
        store[key] = r
        hot = (not disabled) and r.collidepoint(pg.mouse.get_pos())
        if disabled:
            fill, border_col, txt_col = (30, 38, 54), (45, 55, 72), (100, 116, 139)
        elif primary:
            fill = PRIMARY_HOT if hot else PRIMARY
            border_col, txt_col = (96, 165, 250), TEXT
        elif active:
            fill = (30, 58, 138)
            border_col, txt_col = ACCENT, TEXT
        else:
            fill = BUTTON_HOT if hot else BUTTON
            border_col, txt_col = (71, 85, 105), TEXT
        pg.draw.rect(self.screen, fill, r, border_radius=10)
        pg.draw.rect(self.screen, border_col, r, width=1, border_radius=10)
        surf = (font or self.font).render(label, True, txt_col)
        self.screen.blit(surf, surf.get_rect(center=r.center))

    def _draw_disc(self, cx: int, cy: int, radius: int, player: int, alpha: int = 255) -> None:
        pg = self.pg
        if alpha < 255:
            ghost = pg.Surface((radius * 2 + 4, radius * 2 + 4), pg.SRCALPHA)
            center = (radius + 2, radius + 2)
            pg.draw.circle(ghost, (*COLORS[player], alpha), center, radius)
            pg.draw.circle(ghost, (*DISC_LIGHT[player], min(255, alpha + 30)), center, radius, width=2)
            self.screen.blit(ghost, (cx - radius - 2, cy - radius - 2))
            return

        pg.draw.circle(self.screen, DISC_DARK[player], (cx, cy), radius)
        pg.draw.circle(self.screen, COLORS[player], (cx, cy), radius - 3)
        pg.draw.circle(self.screen, DISC_LIGHT[player], (cx - radius // 4, cy - radius // 4), max(4, radius // 5))

    # --- ve man hinh ------------------------------------------------------
    def draw(self) -> None:
        self.screen.fill(BG)
        if self.state == "menu":
            self._draw_menu()
        elif self.state == "guide":
            self._draw_guide()
        else:
            self._draw_game()
        self.pg.display.flip()

    def _draw_menu(self) -> None:
        self.menu_rects.clear()
        self._text("Connect Four AI — Cấp 1–6", (44, 28), self.font_title)
        self._text(
            "Chọn người chơi hoặc tác tử AI cho từng bên, tinh chỉnh tham số rồi nhấn Bắt đầu.",
            (44, 72),
            self.font_small,
            MUTED,
        )

        card_w = 436
        card_h = 446
        card_y = 112
        positions = {PLAYER_1: 44, PLAYER_2: WINDOW_W - 44 - card_w}

        for player in (PLAYER_1, PLAYER_2):
            cx = positions[player]
            self._card((cx, card_y, card_w, card_h))
            self._draw_disc(cx + 30, card_y + 32, 14, player)
            side_name = "Bên X · Đi trước" if player == PLAYER_1 else "Bên O · Đi sau"
            self._text(side_name, (cx + 56, card_y + 20), self.font_h2)

            # Danh sach pill 7 lua chon (Human + 6 cap AI)
            for idx, opt in enumerate(self.options):
                title, desc = AGENT_LABELS.get(opt, (opt, ""))
                pill_y = card_y + 64 + idx * 44
                pill_rect = self.pg.Rect(cx + 18, pill_y, card_w - 36, 38)
                self.menu_rects[f"p{player}_{opt}"] = pill_rect
                selected = self.choice[player] == opt
                hot = pill_rect.collidepoint(self.pg.mouse.get_pos())
                fill = (30, 58, 138) if selected else (SURFACE_ALT if hot else (22, 31, 48))
                border = ACCENT if selected else BORDER
                self.pg.draw.rect(self.screen, fill, pill_rect, border_radius=9)
                self.pg.draw.rect(self.screen, border, pill_rect, width=1, border_radius=9)
                self._text(title, (pill_rect.x + 12, pill_rect.y + 9), self.font_bold if selected else self.font)
                desc_surf = self.font_tiny.render(desc, True, ACCENT if selected else MUTED)
                self.screen.blit(desc_surf, (pill_rect.right - desc_surf.get_width() - 12, pill_rect.y + 12))

            # Tham so nhanh cho Alpha-Beta / MCTS
            param_y = card_y + 382
            chosen = self.choice[player]
            if chosen in ("alphabeta", "mcts"):
                label = f"Độ sâu (depth): {self.ab_depth[player]}" if chosen == "alphabeta" else f"Mô phỏng: {self.mcts_sims[player]}"
                self._text(label, (cx + 22, param_y + 8), self.font_small, TEXT)
                self._button(f"p{player}_param_dec", self.menu_rects, (cx + card_w - 110, param_y, 40, 34), "−")
                self._button(f"p{player}_param_inc", self.menu_rects, (cx + card_w - 62, param_y, 40, 34), "+")
            else:
                self._text("Không cần tham số bổ sung", (cx + 22, param_y + 8), self.font_tiny, MUTED)

        # Nut doi ben o giua 2 card
        mid_x = WINDOW_W // 2 - 44
        self._button("swap", self.menu_rects, (mid_x, card_y + 190, 88, 44), "⇄ Đổi", font=self.font_small)

        # Nut Bat dau & Huong dan
        self._button(
            "guide",
            self.menu_rects,
            (WINDOW_W // 2 - 280, card_y + card_h + 26, 250, 52),
            "Luật chơi & Tác tử (H)",
            font=self.font_bold,
        )
        self._button(
            "start",
            self.menu_rects,
            (WINDOW_W // 2 + 10, card_y + card_h + 26, 270, 52),
            "Bắt đầu ván đấu (Enter)",
            primary=True,
            font=self.font_bold,
        )
        hint = "Phím tắt trong ván: R = ván mới · Z = hoàn tác · Space = tạm dừng AI · H = hướng dẫn · M = menu · Esc = thoát"
        hint_surf = self.font_tiny.render(hint, True, MUTED)
        self.screen.blit(hint_surf, (WINDOW_W // 2 - hint_surf.get_width() // 2, WINDOW_H - 34))

    def _draw_game(self) -> None:
        pg, ctl = self.pg, self.controller
        self.game_rects.clear()
        board = ctl.game.board
        win_cells = set(ctl.winning_cells())
        now = time.time()

        # Tieu de & trang thai phia tren ban co
        self._text("Connect Four AI", (BOARD_X, 20), self.font_h2)
        self._button("guide", self.game_rects, (BOARD_X + BOARD_W - 148, 18, 148, 32), "Hướng dẫn (H)", font=self.font_tiny)
        status_color = BAD if ctl.blocked else (GOOD if ctl.game.is_terminal() else (WARN if ctl.paused else ACCENT))
        status_text = ctl.status()
        if ctl.thinking and not ctl.paused:
            dots = "." * (int(now * 3) % 4)
            status_text = f"Lượt: {ctl.label(ctl.game.current_player)} — đang nghĩ{dots}"
        self._text(status_text, (BOARD_X, 50), self.font, status_color)

        # Do bong ban co
        pg.draw.rect(self.screen, (8, 12, 24), (BOARD_X + 6, BOARD_Y + 8, BOARD_W, BOARD_H), border_radius=16)
        pg.draw.rect(self.screen, HOLE, (BOARD_X, BOARD_Y, BOARD_W, BOARD_H), border_radius=16)

        # Highlight cot dang tro + ghost piece
        if self.hover_col is not None and ctl.is_human_turn() and ctl.game.is_legal(self.hover_col):
            col_surf = pg.Surface((CELL, BOARD_H), pg.SRCALPHA)
            col_surf.fill(COL_HOVER)
            self.screen.blit(col_surf, (BOARD_X + self.hover_col * CELL, BOARD_Y))

            cx = BOARD_X + self.hover_col * CELL + CELL // 2
            # Quan bay phia tren cot
            self._draw_disc(cx, BOARD_Y - CELL // 2 + 8, CELL // 2 - 10, ctl.game.current_player)
            # Ghost piece o o se roi xuong
            lrow = landing_row(board, self.hover_col)
            if lrow is not None:
                gy = BOARD_Y + (ROWS - 1 - lrow) * CELL + CELL // 2
                self._draw_disc(cx, gy, CELL // 2 - 9, ctl.game.current_player, alpha=70)

        # Ve cac quan co da dat (tru quan dang roi trong animation)
        anim = self._drop_anim
        for r in range(ROWS):
            for c in range(COLS):
                piece = int(board[r][c])
                if piece == 0:
                    continue
                if anim is not None and (r, c) == (anim["row"], anim["col"]):
                    continue
                cx = BOARD_X + c * CELL + CELL // 2
                cy = BOARD_Y + (ROWS - 1 - r) * CELL + CELL // 2
                self._draw_disc(cx, cy, CELL // 2 - 9, piece)

        # Ve quan dang roi (phia sau mat na ban co)
        if anim is not None:
            acx = BOARD_X + int(anim["col"]) * CELL + CELL // 2
            acy = int(anim["y"])
            self._draw_disc(acx, acy, CELL // 2 - 9, int(anim["player"]))

        # Mat na ban co 3D co lo trong suot
        self.screen.blit(self._board_overlay, (BOARD_X, BOARD_Y))

        # Highlight nuoc di gan nhat & 4 quan thang
        if win_cells:
            pulse = 0.5 + 0.5 * math.sin(now * 6.0)
            ring_col = (255, 255, 255)
            # Ve duong noi qua cac o thang (theo thu tu toa do)
            pts = [
                (BOARD_X + c * CELL + CELL // 2, BOARD_Y + (ROWS - 1 - r) * CELL + CELL // 2)
                for r, c in sorted(win_cells)
            ]
            if len(pts) >= 2:
                pg.draw.line(self.screen, (255, 255, 255), pts[0], pts[-1], width=4)
            for r, c in win_cells:
                cx = BOARD_X + c * CELL + CELL // 2
                cy = BOARD_Y + (ROWS - 1 - r) * CELL + CELL // 2
                pg.draw.circle(self.screen, ring_col, (cx, cy), CELL // 2 - 6, width=3 + int(pulse * 2))
        elif ctl.last_col is not None and anim is None:
            heights = [sum(1 for r in range(ROWS) if board[r][c]) for c in range(COLS)]
            lrow = heights[ctl.last_col] - 1
            if lrow >= 0:
                cx = BOARD_X + ctl.last_col * CELL + CELL // 2
                cy = BOARD_Y + (ROWS - 1 - lrow) * CELL + CELL // 2
                pg.draw.circle(self.screen, (255, 255, 255), (cx, cy), 8, width=2)

        # Chi so cot 0..6
        for c in range(COLS):
            col_color = TEXT if (self.hover_col == c and ctl.is_human_turn()) else MUTED
            lbl = self.font_small.render(str(c), True, col_color)
            self.screen.blit(lbl, (BOARD_X + c * CELL + CELL // 2 - lbl.get_width() // 2, BOARD_Y + BOARD_H + 14))

        # --- Bang thong tin ben phai ---
        self._draw_side_panel(ctl)

    def _draw_side_panel(self, ctl: GameController) -> None:
        pg = self.pg
        # 1. Card 2 nguoi choi
        for i, player in enumerate((PLAYER_1, PLAYER_2)):
            cy = 24 + i * 98
            active = (not ctl.game.is_terminal()) and (ctl.game.current_player == player)
            self._card((PANEL_X, cy, PANEL_W, 86), border=ACCENT if active else BORDER)
            self._draw_disc(PANEL_X + 26, cy + 28, 12, player)
            self._text(ctl.label(player), (PANEL_X + 48, cy + 16), self.font_bold)

            if ctl.names[player] == HUMAN:
                info = "Chờ chọn cột" if active else "Người chơi"
            else:
                ms = ctl.last_ms[player]
                stats = ctl.last_stats[player]
                ms_txt = "—" if ms is None else f"{ms:.1f} ms"
                extra = ""
                if stats is not None and getattr(stats, "nodes", 0):
                    extra = f" · {stats.nodes:,} nút"
                info = f"Nước gần nhất: {ms_txt}{extra}"
            self._text(info, (PANEL_X + 48, cy + 46), self.font_small, MUTED)

        # 2. Card dieu khien
        ctrl_y = 224
        ctrl_h = 190 if ctl.is_ai_vs_ai() else 140
        self._card((PANEL_X, ctrl_y, PANEL_W, ctrl_h))
        self._text("Điều khiển", (PANEL_X + 16, ctrl_y + 12), self.font_bold)

        bw = (PANEL_W - 44) // 3
        self._button("new", self.game_rects, (PANEL_X + 14, ctrl_y + 44, bw, 38), "Ván mới", font=self.font_small)
        self._button(
            "undo",
            self.game_rects,
            (PANEL_X + 22 + bw, ctrl_y + 44, bw, 38),
            "Hoàn tác",
            disabled=not ctl.can_undo(),
            font=self.font_small,
        )
        self._button("menu", self.game_rects, (PANEL_X + 30 + bw * 2, ctrl_y + 44, bw, 38), "Chọn lại", font=self.font_small)

        # Toc do AI
        self._text("Nhịp AI:", (PANEL_X + 16, ctrl_y + 98), self.font_small, MUTED)
        for idx, (lbl, _) in enumerate(AI_SPEED_PRESETS):
            sx = PANEL_X + 86 + idx * 86
            self._button(
                f"speed_{idx}",
                self.game_rects,
                (sx, ctrl_y + 92, 78, 30),
                lbl,
                active=(self.speed_idx == idx),
                font=self.font_tiny,
            )

        if ctl.is_ai_vs_ai():
            pause_lbl = "Tiếp tục (Space)" if ctl.paused else "Tạm dừng (Space)"
            self._button(
                "pause",
                self.game_rects,
                (PANEL_X + 14, ctrl_y + 136, PANEL_W - 28, 38),
                pause_lbl,
                primary=ctl.paused,
                font=self.font_small,
            )

        # 3. Card lich su nuoc di
        hist_y = ctrl_y + ctrl_h + 14
        hist_h = WINDOW_H - hist_y - 24
        self._card((PANEL_X, hist_y, PANEL_W, hist_h))
        moves = list(ctl.game.moves_played())
        self._text(f"Lịch sử nước đi ({len(moves)})", (PANEL_X + 16, hist_y + 12), self.font_bold)
        if ctl.message:
            self._text(ctl.message, (PANEL_X + PANEL_W - 110, hist_y + 14), self.font_tiny, WARN)

        if not moves:
            self._text("Chưa có nước nào.", (PANEL_X + 16, hist_y + 46), self.font_small, MUTED)
        else:
            # Hien thi toi da 24 nuoc gan nhat dang pill
            start_idx = max(0, len(moves) - 24)
            cols_per_row = 4
            pill_w = (PANEL_W - 44) // cols_per_row
            for k, col in enumerate(moves[start_idx:]):
                move_no = start_idx + k + 1
                who = PLAYER_1 if move_no % 2 == 1 else PLAYER_2
                rx = PANEL_X + 14 + (k % cols_per_row) * (pill_w + 4)
                ry = hist_y + 44 + (k // cols_per_row) * 30
                if ry + 24 > hist_y + hist_h - 8:
                    break
                pill = pg.Rect(rx, ry, pill_w, 24)
                pg.draw.rect(self.screen, SURFACE_ALT, pill, border_radius=6)
                pg.draw.circle(self.screen, COLORS[who], (rx + 10, ry + 12), 4)
                self._text(f"{move_no}:{col}", (rx + 18, ry + 4), self.font_tiny, TEXT)

    # --- man hinh huong dan & tac tu ---------------------------------------
    def _draw_guide(self) -> None:
        self.guide_rects.clear()
        self._text("Hướng dẫn & Phân tích Tác tử", (44, 24), self.font_title)
        self._button("back", self.guide_rects, (WINDOW_W - 174, 24, 130, 40), "← Quay lại", font=self.font_small)

        tabs = ("1. Luật chơi & Phím tắt", "2. Giới thiệu 6 Tác tử", "3. Sức mạnh & Đối đầu")
        tab_w = (WINDOW_W - 88 - 24) // 3
        for idx, lbl in enumerate(tabs):
            tx = 44 + idx * (tab_w + 12)
            self._button(
                f"tab_{idx}",
                self.guide_rects,
                (tx, 78, tab_w, 40),
                lbl,
                active=(self.guide_tab == idx),
                font=self.font_small,
            )

        if self.guide_tab == 0:
            self._draw_guide_rules()
        elif self.guide_tab == 1:
            self._draw_guide_agents()
        else:
            self._draw_guide_h2h()

    def _draw_guide_rules(self) -> None:
        pg = self.pg
        # Card trai: Luat choi co ban + Phim tat
        card_x, card_y, card_w, card_h = 44, 136, 560, 496
        self._card((card_x, card_y, card_w, card_h))
        self._text("Luật chơi Connect Four (7×6)", (66, 154), self.font_h2, ACCENT)

        rules = (
            ("Bàn cờ tiêu chuẩn:", "7 cột (0–6) × 6 hàng, dành cho 2 bên X (Đỏ) và O (Vàng)."),
            ("Lượt đi:", "X luôn đi trước. Mỗi lượt thả 1 quân vào cột chưa đầy."),
            ("Trọng lực:", "Quân rơi thẳng xuống ô trống thấp nhất của cột đó."),
            ("Điều kiện thắng:", "Bên nào nối được 4 quân cùng màu liên tiếp theo hàng ngang, hàng dọc hoặc đường chéo sẽ thắng ngay."),
            ("Hòa cờ:", "Khi cả 42 ô đã đầy mà chưa bên nào có 4 quân liên tiếp."),
        )
        label_x = 66
        body_x = 242
        body_max_w = (card_x + card_w - 22) - body_x
        y = 194
        for title, body in rules:
            pg.draw.circle(self.screen, ACCENT, (label_x + 4, y + 10), 3)
            self._text(title, (label_x + 14, y), self.font_small, TEXT)
            lines = self._wrap_text(body, self.font_small, body_max_w)
            for idx, line in enumerate(lines):
                self._text(line, (body_x, y + idx * 20), self.font_small, MUTED)
            y += max(1, len(lines)) * 20 + 8

        # Duong ke ngan cach
        div_y = max(y + 4, 386)
        pg.draw.line(self.screen, BORDER, (66, div_y), (card_x + card_w - 22, div_y), width=1)

        self._text("Thao tác & Phím tắt", (66, div_y + 12), self.font_h2, ACCENT)
        shortcuts = (
            ("Click / Hover", "Xem trước vị trí rơi (ghost) và thả quân vào cột"),
            ("R", "Bắt đầu ván mới với cấu hình hiện tại"),
            ("Z", "Hoàn tác nước đi (lùi về lượt của bạn khi đấu AI)"),
            ("Space", "Tạm dừng / Tiếp tục khi xem Máy vs Máy"),
            ("H", "Mở hoặc đóng màn hình Hướng dẫn này"),
            ("M / Esc", "Về màn hình chọn (M) hoặc thoát/quay lại (Esc)"),
        )
        sy = div_y + 48
        for key_txt, desc in shortcuts:
            pill = pg.Rect(66, sy, 136, 24)
            pg.draw.rect(self.screen, SURFACE_ALT, pill, border_radius=6)
            key_surf = self.font_tiny.render(key_txt, True, ACCENT)
            self.screen.blit(key_surf, key_surf.get_rect(center=pill.center))
            self._text(desc, (214, sy + 4), self.font_tiny, TEXT)
            sy += 29

        # Card phai: Minh hoa 3 kieu thang (Ngang, Doc, Cheo)
        self._card((624, 136, 394, 496))
        self._text("Minh họa 4 quân thắng", (646, 156), self.font_h2, ACCENT)
        demos = (
            ("Hàng ngang", [(0, 0), (0, 1), (0, 2), (0, 3)], PLAYER_1),
            ("Hàng dọc", [(0, 2), (1, 2), (2, 2), (3, 2)], PLAYER_2),
            ("Đường chéo", [(0, 0), (1, 1), (2, 2), (3, 3)], PLAYER_1),
        )
        for idx, (label, cells, winner) in enumerate(demos):
            by = 198 + idx * 144
            self._text(label, (646, by), self.font_bold, TEXT)
            mini_x, mini_y = 646, by + 26
            mini_cell = 26
            pg.draw.rect(self.screen, BOARD_COLOR, (mini_x, mini_y, 5 * mini_cell, 4 * mini_cell), border_radius=8)
            win_set = set(cells)
            support = {(0, 1): PLAYER_2, (0, 2): PLAYER_1, (1, 2): PLAYER_2,
                       (0, 3): PLAYER_1, (1, 3): PLAYER_2, (2, 3): PLAYER_2,
                       (0, 4): PLAYER_2} if idx == 2 else {}
            for r in range(4):
                for c in range(5):
                    cx = mini_x + c * mini_cell + mini_cell // 2
                    cy = mini_y + (3 - r) * mini_cell + mini_cell // 2
                    if (r, c) in win_set:
                        self._draw_disc(cx, cy, 9, winner)
                        pg.draw.circle(self.screen, TEXT, (cx, cy), 11, width=2)
                    elif (r, c) in support:
                        self._draw_disc(cx, cy, 9, support[r, c])
                    else:
                        pg.draw.circle(self.screen, HOLE, (cx, cy), 9)
            note = "4 quân nối liền nhau" if idx < 2 else "Chéo lên hoặc chéo xuống"
            self._text(note, (mini_x + 148, mini_y + 42), self.font_small, MUTED)

    def _draw_guide_agents(self) -> None:
        cw, ch = 478, 154
        for idx, info in enumerate(AGENT_GUIDE):
            col = idx % 2
            row = idx // 2
            cx = 44 + col * (cw + 18)
            cy = 136 + row * (ch + 14)
            self._card((cx, cy, cw, ch))
            self._text(info["title"], (cx + 16, cy + 12), self.font_bold, ACCENT)
            for l_idx, line in enumerate(self._wrap_text(info["method"], self.font_tiny, cw - 32)[:2]):
                self._text(line, (cx + 16, cy + 38 + l_idx * 16), self.font_tiny, TEXT)
            self._text("Điểm mạnh:", (cx + 16, cy + 78), self.font_tiny, GOOD)
            for l_idx, line in enumerate(self._wrap_text(info["strength"], self.font_tiny, cw - 112)[:2]):
                self._text(line, (cx + 96, cy + 78 + l_idx * 16), self.font_tiny, MUTED)
            self._text("Điểm yếu:", (cx + 16, cy + 114), self.font_tiny, BAD)
            for l_idx, line in enumerate(self._wrap_text(info["weakness"], self.font_tiny, cw - 112)[:2]):
                self._text(line, (cx + 96, cy + 114 + l_idx * 16), self.font_tiny, MUTED)

    def _draw_guide_h2h(self) -> None:
        pg = self.pg
        # Card trai: Xep hang tong (3.000 van)
        self._card((44, 136, 360, 496))
        self._text("Xếp hạng tổng (3.000 ván)", (62, 154), self.font_h2, ACCENT)
        self._text("Điểm đối kháng trung bình (Thắng=1, Hòa=0.5)", (62, 184), self.font_tiny, MUTED)

        for idx, key in enumerate(H2H_ORDER):
            pct = H2H_OVERALL[key]
            y = 224 + idx * 64
            self._text(f"#{idx + 1}  {H2H_SHORT[key]}", (62, y), self.font_bold, TEXT)
            self._text(f"{pct:.1f}%", (336, y), self.font_bold, ACCENT if pct >= 70 else TEXT)
            bar_bg = pg.Rect(62, y + 26, 322, 14)
            pg.draw.rect(self.screen, HOLE, bar_bg, border_radius=7)
            fill_w = max(6, int(322 * pct / 100.0))
            bar_col = GOOD if pct >= 75 else (ACCENT if pct >= 50 else (WARN if pct >= 15 else BAD))
            pg.draw.rect(self.screen, bar_col, (62, y + 26, fill_w, 14), border_radius=7)

        # Card phai: Ma tran doi dau 6x6
        self._card((420, 136, 598, 496))
        self._text("Ma trận đối đầu trực tiếp (%)", (438, 154), self.font_h2, ACCENT)
        self._text("Điểm của hàng khi gặp cột (200 ván mỗi cặp, có đổi bên)", (438, 184), self.font_tiny, MUTED)

        start_x, start_y = 516, 238
        cell_w, cell_h = 78, 54
        for c_idx, col_key in enumerate(H2H_ORDER):
            lbl = self.font_tiny.render(H2H_SHORT[col_key], True, MUTED)
            self.screen.blit(lbl, (start_x + c_idx * cell_w + cell_w // 2 - lbl.get_width() // 2, start_y - 22))

        for r_idx, row_key in enumerate(H2H_ORDER):
            ry = start_y + r_idx * cell_h
            self._text(H2H_SHORT[row_key], (436, ry + 18), self.font_tiny, TEXT)
            for c_idx, col_key in enumerate(H2H_ORDER):
                rx = start_x + c_idx * cell_w
                val = H2H_MATRIX[row_key][col_key]
                rect = pg.Rect(rx + 2, ry + 2, cell_w - 4, cell_h - 4)
                if val is None:
                    pg.draw.rect(self.screen, (22, 31, 48), rect, border_radius=6)
                    txt = self.font_tiny.render("—", True, MUTED)
                else:
                    if val >= 75:
                        bg_col = (22, 101, 52)
                    elif val >= 50:
                        bg_col = (30, 64, 175)
                    elif val >= 20:
                        bg_col = (146, 64, 14)
                    else:
                        bg_col = (127, 29, 29)
                    pg.draw.rect(self.screen, bg_col, rect, border_radius=6)
                    txt = self.font_tiny.render(f"{val:.1f}%", True, TEXT)
                self.screen.blit(txt, txt.get_rect(center=rect.center))

        self._text(
            "Nguồn: giải mặc định, trước bản sửa Alpha-Beta.",
            (438, 594),
            self.font_tiny,
            MUTED,
        )

    # --- vong lap ---------------------------------------------------------
    def run(self) -> None:
        while self.running:
            for event in self.pg.event.get():
                self.handle_event(event)
            self.update()
            self.draw()
            self.clock.tick(60)
        self.pg.quit()


def run_gui(
    agent_a: str = HUMAN,
    agent_b: str = "random",
    start: bool = False,
    *,
    seed: int | None = None,
) -> None:
    """Mo cua so pygame. Goi tu `python -m connect_four.ui.gui`."""
    try:
        import pygame  # noqa: F401
    except ImportError as exc:
        raise SystemExit("Cần cài pygame trước: pip install pygame") from exc
    app = GuiApp(agent_a, agent_b, seed=seed)
    if start:
        app.start_game()
    app.run()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Giao diện pygame Connect Four (UI Demo)")
    p.add_argument("--a", default=HUMAN, help=f"Bên X (đi trước): {HUMAN} hoặc {sorted(AGENTS)}")
    p.add_argument("--b", default="random", help="Bên O (đi sau)")
    p.add_argument("--start", action="store_true", help="Vào thẳng ván, bỏ qua màn hình chọn")
    p.add_argument("--seed", type=int, help="Seed cố định để lặp lại ván; mặc định mỗi ván một seed ngẫu nhiên")
    args = p.parse_args(argv)
    if args.seed is not None and not 0 <= args.seed < 2**63:
        p.error("--seed phải nằm trong khoảng 0 đến 2^63 - 1")
    run_gui(args.a, args.b, args.start, seed=args.seed)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
