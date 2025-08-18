import pygame
import sys
import math
import random

class ChatNoir:
    def __init__(self, size=11):
        self.size = size
        self.board = [" " for _ in range(self.size * self.size)]
        self.human_player = "O"  #cerca
        self.ia_player = "X"     #gato
        self.current_player = self.human_player

        center = (self.size // 2) * self.size + (self.size // 2)
        self.cat_position = center
        
        num_block = 10
        block = random.sample(
            [i for i in range(self.size*self.size) if i != self.cat_position], num_block
            )
        
        for b in block:
            self.board[b] = self.human_player

    def make_move(self, pos, player):
        if self.board[pos] == " " and pos != self.cat_position:
            self.board[pos] = player
            return True
        return False

    def move_cat(self, new_position):
        self.cat_position = new_position

    def switch_player(self):
        self.current_player = (
            self.ia_player if self.current_player == self.human_player else self.human_player
        )

    def get_cat_moves(self):
        moves = []
        row, col = self.cat_position // self.size, self.cat_position % self.size
        directions = [(-1,0), (0,-1), (0,1), (1,0)] if row % 2 == 0 else \
                     [(-1,0), (0,-1), (0,1), (1,0)]
        
        for dr, dc in directions:
            nr, nc = row + dr, col + dc
            if 0 <= nr < self.size and 0 <= nc < self.size:
                pos = nr * self.size + nc
                if self.board[pos] == " ":
                    moves.append(pos)
        return moves

    def check_winner(self):
        row, col = self.cat_position // self.size, self.cat_position % self.size
        if row == 0 or row == self.size - 1 or col == 0 or col == self.size - 1:
            return self.ia_player
        if not self.get_cat_moves():
            return self.human_player
        return None

    def evaluate_board(self):
        row, col = self.cat_position // self.size, self.cat_position % self.size
        #dist_to_edge = min(row, col, self.size - 1 - row, self.size - 1 - col)
        #return 10 - dist_to_edge
        dist_to_edge = [ row, self.size - 1 - row, col, self.size - 1 - col ]
        return 10 - min(dist_to_edge) + random.uniform(-0.5, 0.5)

    def minimax(self, depth, alpha, beta, is_maximizing):
        winner = self.check_winner()
        if winner == self.ia_player:
            return 1000
        if winner == self.human_player:
            return -1000
        if depth == 0:
            return self.evaluate_board()

        if is_maximizing:
            max_eval = -math.inf
            original_pos = self.cat_position
            for move in self.get_cat_moves():
                self.move_cat(move)
                evaluation = self.minimax(depth - 1, alpha, beta, False)
                self.move_cat(original_pos)
                max_eval = max(max_eval, evaluation)
                alpha = max(alpha, evaluation)
                if beta <= alpha:
                    break
            return max_eval
        else:
            min_eval = math.inf
            possible_human_moves = [pos for pos, val in enumerate(self.board) if val == " "]
            for move in possible_human_moves:
                if move == self.cat_position:
                    continue
                self.board[move] = self.human_player
                evaluation = self.minimax(depth - 1, alpha, beta, True)
                self.board[move] = " "
                min_eval = min(min_eval, evaluation)
                beta = min(beta, evaluation)
                if beta <= alpha:
                    break
            return min_eval

    def get_best_move(self):
        best_score = -math.inf
        best_move = None
        MAX_DEPTH = 3
        original_pos = self.cat_position

        for move in self.get_cat_moves():
            self.move_cat(move)
            score = self.minimax(MAX_DEPTH, -math.inf, math.inf, False)
            self.move_cat(original_pos)

            if score > best_score:
                best_score = score
                best_move = move

        if best_move is None and self.get_cat_moves():
            best_move = self.get_cat_moves()[0]
        return best_move


BOARD_SIZE = 11
WINDOW_SIZE = 800
WHITE = (255, 255, 255)
GRAY = (200, 200, 200)
FENCE_COLOR = (70, 70, 70)
RED = (220, 50, 50)

def calcular_cell_size(window_size, board_size):
    width = math.sqrt(3)*board_size
    heigh = 1.5*board_size
    cell_x = window_size/width
    cell_y = window_size/heigh
    return int(min(cell_x, cell_y))

CELL_SIZE = calcular_cell_size(WINDOW_SIZE, BOARD_SIZE)

def hex_to_pixel(row, col, size):
    x = col * math.sqrt(3) * size + (math.sqrt(3)/2 * size if row % 2 else 0)
    y = row * (3/2 * size)
    return int(x + 50), int(y + 50)  #margem

def draw_hex(screen, color, center, size, width=0):
    points = []
    for i in range(6):
        angle = math.radians(60 * i - 30)
        x = center[0] + size * math.cos(angle)
        y = center[1] + size * math.sin(angle)
        points.append((x, y))
    pygame.draw.polygon(screen, color, points, width)

def draw_board(screen, game):
    screen.fill(WHITE)
    for row in range(game.size):
        for col in range(game.size):
            pos = row * game.size + col
            center = hex_to_pixel(row, col, CELL_SIZE)
            if pos == game.cat_position:
                draw_hex(screen, GRAY, center, CELL_SIZE, 0)
                pygame.draw.circle(screen, RED, center, CELL_SIZE//2)
            elif game.board[pos] == game.human_player:
                draw_hex(screen, FENCE_COLOR, center, CELL_SIZE, 0)
            else:
                draw_hex(screen, GRAY, center, CELL_SIZE, 1)

def pixel_to_hex(x, y, game):
    for row in range(game.size):
        for col in range(game.size):
            pos = row * game.size + col
            center = hex_to_pixel(row, col, CELL_SIZE)
            dx, dy = x - center[0], y - center[1]
            if math.hypot(dx, dy) < CELL_SIZE * 0.9:  #clique no hexágono
                return pos
    return None

def main():
    pygame.init()
    screen = pygame.display.set_mode((800, 800))
    pygame.display.set_caption("Chat Noir (Hexágonos)")
    game = ChatNoir(size=BOARD_SIZE)

    running = True
    game_over = False
    winner = None

    while running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False

            if event.type == pygame.MOUSEBUTTONDOWN and not game_over and game.current_player == game.human_player:
                pos = pixel_to_hex(*event.pos, game)
                if pos is not None and game.make_move(pos, game.human_player):
                    winner = game.check_winner()
                    if winner:
                        game_over = True
                    else:
                        game.switch_player()

        if not game_over and game.current_player == game.ia_player:
            pygame.display.set_caption("IA (Gato) pensando...")
            best_move = game.get_best_move()
            if best_move is not None:
                game.move_cat(best_move)
            winner = game.check_winner()
            if winner:
                game_over = True
            else:
                game.switch_player()
            pygame.display.set_caption("Chat Noir (Hexágonos)")

        draw_board(screen, game)
        pygame.display.flip()

        if game_over and winner:
            print(f"Fim de jogo! Vencedor: {winner} ({'Gato' if winner == game.ia_player else 'Cerca'})")
            pygame.time.wait(3000)
            running = False

    pygame.quit()
    sys.exit()

if __name__ == "__main__":
    main()
