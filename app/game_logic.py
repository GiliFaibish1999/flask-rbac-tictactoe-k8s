import random

USER = "X"
COMPUTER = "O"
EMPTY = " "
WIN_LINES = [
    (0, 1, 2), (3, 4, 5), (6, 7, 8),
    (0, 3, 6), (1, 4, 7), (2, 5, 8),
    (0, 4, 8), (2, 4, 6),
]


def empty_board():
    return [EMPTY] * 9


def board_to_state(board):
    return "".join("0" if cell == EMPTY else cell for cell in board)


def state_to_board(state):
    return [EMPTY if ch == "0" else ch for ch in state]


def available_moves(board):
    return [i for i, cell in enumerate(board) if cell == EMPTY]


def winner(board):
    for a, b, c in WIN_LINES:
        if board[a] != EMPTY and board[a] == board[b] == board[c]:
            return board[a]
    if not available_moves(board):
        return "TIE"
    return None


def make_move(board, position, marker):
    if position not in range(9):
        raise ValueError("Position must be between 0 and 8.")
    if board[position] != EMPTY:
        raise ValueError("That square is already occupied.")
    board[position] = marker
    return board


def computer_move(board, difficulty):
    difficulty = difficulty.lower()
    moves = available_moves(board)
    if not moves:
        return None

    if difficulty == "easy":
        return random.choice(moves)

    if difficulty == "medium":
        return _winning_or_blocking_move(board) or random.choice(moves)

    if difficulty == "hard":
        return _winning_or_blocking_move(board) or _preferred_move(board) or random.choice(moves)

    if difficulty == "expert":
        _, move = _minimax(board, COMPUTER)
        return move if move is not None else random.choice(moves)

    return random.choice(moves)


def _winning_or_blocking_move(board):
    for marker in (COMPUTER, USER):
        for move in available_moves(board):
            clone = board.copy()
            clone[move] = marker
            if winner(clone) == marker:
                return move
    return None


def _preferred_move(board):
    if board[4] == EMPTY:
        return 4
    corners = [i for i in (0, 2, 6, 8) if board[i] == EMPTY]
    if corners:
        return random.choice(corners)
    edges = [i for i in (1, 3, 5, 7) if board[i] == EMPTY]
    if edges:
        return random.choice(edges)
    return None


def _score_terminal(result, depth):
    if result == COMPUTER:
        return 10 - depth
    if result == USER:
        return depth - 10
    return 0


def _minimax(board, marker, depth=0):
    result = winner(board)
    if result:
        return _score_terminal(result, depth), None

    best_move = None
    if marker == COMPUTER:
        best_score = -999
        next_marker = USER
        comparator = max
    else:
        best_score = 999
        next_marker = COMPUTER
        comparator = min

    for move in available_moves(board):
        clone = board.copy()
        clone[move] = marker
        score, _ = _minimax(clone, next_marker, depth + 1)
        new_score = comparator(best_score, score)
        if new_score != best_score:
            best_score = new_score
            best_move = move

    return best_score, best_move
