"""XOX ve Sudoku kuralları."""

import secrets

from database.store import Denied

rng = secrets.SystemRandom()


def xox(game, text):
    """XOX hamlesini oyun tahtasına uygula."""
    n = 5 if game["kind"] == "xox5" else 3
    length = 4 if n == 5 else 3
    cells = game.setdefault("cells", [""] * (n * n))

    def wins(mark):
        """Tahtada kazandıran dizilimi denetle."""
        for j in range(n * n):
            for dx, dy in ((1, 0), (0, 1), (1, 1), (-1, 1)):
                if all(
                    0 <= j % n + k * dx < n
                    and j // n + k * dy < n
                    and cells[j + k * (dy * n + dx)] == mark
                    for k in range(length)
                ):
                    return True
        return False

    result = None
    prompt = f"Sen X, bot O. {length} işareti yan yana, dikey veya çapraz sırala."
    if text:
        if text not in map(str, range(1, n * n + 1)) or cells[int(text) - 1]:
            raise Denied("Boş bir kare seç.")
        cells[int(text) - 1] = "X"
        if wins("X"):
            result = True
        elif "" in cells:
            choices = [j for j, v in enumerate(cells) if not v]
            rng.shuffle(choices)
            choice = choices[0]
            for j in choices:
                cells[j] = "O"
                if wins("O"):
                    choice = j
                    break
                cells[j] = ""
            cells[choice] = "O"
            if wins("O"):
                result = False
        if result is None and "" not in cells:
            prompt = "Berabere. Yeni tahta açıldı, tekrar ücret alınmadı."
            cells[:] = [""] * (n * n)
    board = [f"{v:>2}" if v else f"{j + 1:02}" for j, v in enumerate(cells)]
    return prompt + "\n```\n" + "\n".join(
        " ".join(board[k : k + n]) for k in range(0, n * n, n)
    ) + "\n```", result


def sudoku_start(difficulty):
    """Sudoku başlangıç tablosunu oluştur."""

    def order():
        """Üçlü blokları bozmadan satır veya sütun sırasını karıştır."""
        return [3 * b + i for b in rng.sample(range(3), 3) for i in rng.sample(range(3), 3)]

    digits = rng.sample("123456789", 9)
    rows, cols = order(), order()
    solved = [digits[(3 * r + r // 3 + c) % 9] for r in rows for c in cols]
    cells = solved.copy()
    # Silme sırası tersten izlendiğinde her boşluğun tek bir zorunlu cevabı vardır.
    missing = {"kolay": 24, "orta": 36, "zor": 48}[difficulty]
    for k in rng.sample(range(81), 81):
        r, c = divmod(k, 9)
        peers = set(
            cells[r * 9 : r * 9 + 9]
            + cells[c::9]
            + [cells[(r // 3 * 3 + i) * 9 + c // 3 * 3 + j] for i in range(3) for j in range(3)]
        )
        if len(peers - {""}) == 9:
            cells[k] = ""
            missing -= 1
        if not missing:
            break
    return {"solution": solved, "cells": cells, "errors": 0}


def sudoku(game, text):
    """Sudoku hamlesini değerlendir."""
    cells = game["cells"]
    if text:
        pick = text.replace(" ", "")
        if len(pick) != 3 or any(c not in "123456789" for c in pick):
            raise Denied("Satır, sütun ve rakamı yaz. Örneğin 2 3 7.")
        k = (int(pick[0]) - 1) * 9 + int(pick[1]) - 1
        if cells[k]:
            raise Denied("Bu kare dolu.")
        if game["solution"][k] == pick[2]:
            cells[k] = pick[2]
        else:
            game["errors"] += 1
    lines = ["    123 456 789"]
    for r in range(9):
        if r and r % 3 == 0:
            lines.append("    ---+---+---")
        row = "".join(v or "·" for v in cells[r * 9 : r * 9 + 9])
        lines.append(f"{r + 1}   {row[:3]}|{row[3:6]}|{row[6:]}")
    status = False if game["errors"] >= 3 else True if "" not in cells else None
    return "Satır, sütun, rakam • /hamle seçim:2 3 7\nHata {} / 3\n```\n".format(
        game["errors"]
    ) + "\n".join(lines) + "\n```", status
