#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Chat Noir — cerque o gato preto antes que ele fuja!

O jogador coloca cercas em um tabuleiro hexagonal 11x11 e o gato (IA) tenta
alcançar a borda. A IA usa Minimax com poda alfa-beta, aprofundamento
iterativo com limite de tempo e uma função de avaliação baseada em
"rotas de fuga garantidas" (ver ChatNoir.mapa_fuga).

Controles:
    Clique ........ coloca uma cerca
    H ............. mostra/oculta a rota de fuga do gato (dica)
    Z ............. desfaz a última jogada (Fácil e Médio)
    R ............. reinicia a partida
    M ............. liga/desliga o som
    Esc ........... volta ao menu
"""

import json
import math
import os
import random
import sys
import threading
import time
from array import array
from collections import deque

import pygame
import pygame.gfxdraw

# =============================================================================
#  LÓGICA DO JOGO + IA
# =============================================================================

INF = 10 ** 6
HUMANO = "cerca"
GATO = "gato"
VITORIA = 10000.0

DIFICULDADES = [
    {
        "id": "facil", "nome": "Fácil", "cor": (110, 210, 140),
        "desc": "Gato distraído e muitas cercas iniciais",
        "blocos": (14, 18), "modo": "guloso", "erro": 0.35,
        "prof": 0, "largura": 0, "tempo": 0.0, "desfazer": True,
    },
    {
        "id": "medio", "nome": "Médio", "cor": (110, 180, 240),
        "desc": "Gato esperto: procura sempre duas saídas",
        "blocos": (10, 13), "modo": "heuristica", "erro": 0.0,
        "prof": 0, "largura": 0, "tempo": 0.0, "desfazer": True,
    },
    {
        "id": "dificil", "nome": "Difícil", "cor": (250, 180, 80),
        "desc": "Minimax com poda alfa-beta, poucas cercas",
        "blocos": (8, 10), "modo": "minimax", "erro": 0.0,
        "prof": 4, "largura": 8, "tempo": 1.2, "desfazer": False,
    },
    {
        "id": "insano", "nome": "Insano", "cor": (240, 90, 110),
        "desc": "Minimax profundo e quase nenhuma ajuda",
        "blocos": (6, 8), "modo": "minimax", "erro": 0.0,
        "prof": 6, "largura": 10, "tempo": 2.5, "desfazer": False,
    },
]


class TempoEsgotado(Exception):
    """Interrompe a busca quando o tempo de pensamento da IA acaba."""


class ChatNoir:
    """Estado do jogo e IA do gato (independente da interface gráfica)."""

    def __init__(self, size=11, dificuldade=None, rng=None):
        self.size = size
        self.n = size * size
        self.cfg = dificuldade or DIFICULDADES[2]
        self.rng = rng or random.Random()

        self.vizinhos = [self._calc_vizinhos(i) for i in range(self.n)]
        self.borda = [self._eh_borda(i) for i in range(self.n)]
        self.celulas_borda = [i for i in range(self.n) if self.borda[i]]

        self.gato = (size // 2) * size + size // 2
        self.vez = HUMANO
        self.vencedor = None
        self.cercas = 0
        self.historico = []  # pilha de (cerca colocada, posição do gato antes)

        # estatísticas da última busca (exibidas na interface)
        self.nos = 0
        self.profundidade = 0
        self.tempo_busca = 0.0
        self._prazo = None

        self.bloqueado = [False] * self.n
        self.iniciais = []
        self._gerar_bloqueios()

    # ------------------------------------------------------------ tabuleiro --
    def _calc_vizinhos(self, i):
        """Vizinhos hexagonais em layout 'odd-r' (linhas ímpares deslocadas)."""
        r, c = divmod(i, self.size)
        if r % 2 == 0:
            deltas = ((-1, -1), (-1, 0), (0, -1), (0, 1), (1, -1), (1, 0))
        else:
            deltas = ((-1, 0), (-1, 1), (0, -1), (0, 1), (1, 0), (1, 1))
        out = []
        for dr, dc in deltas:
            nr, nc = r + dr, c + dc
            if 0 <= nr < self.size and 0 <= nc < self.size:
                out.append(nr * self.size + nc)
        return tuple(out)

    def _eh_borda(self, i):
        r, c = divmod(i, self.size)
        return r in (0, self.size - 1) or c in (0, self.size - 1)

    def _gerar_bloqueios(self):
        lo, hi = self.cfg["blocos"]
        proibidas = {self.gato, *self.vizinhos[self.gato]}
        livres = [i for i in range(self.n) if i not in proibidas]
        for _ in range(200):
            escolha = self.rng.sample(livres, self.rng.randint(lo, hi))
            bloq = [False] * self.n
            for b in escolha:
                bloq[b] = True
            if self.distancias_borda(bloq)[0][self.gato] < INF:
                break
        self.bloqueado = bloq
        self.iniciais = escolha

    def movimentos_gato(self, gato=None, bloq=None):
        gato = self.gato if gato is None else gato
        bloq = self.bloqueado if bloq is None else bloq
        return [v for v in self.vizinhos[gato] if not bloq[v]]

    # ---------------------------------------------------------------- buscas --
    def distancias_borda(self, bloq):
        """BFS multi-origem a partir da borda. Retorna (dist, ordem de visita)."""
        dist = [INF] * self.n
        q = deque()
        for b in self.celulas_borda:
            if not bloq[b]:
                dist[b] = 0
                q.append(b)
        ordem = []
        viz = self.vizinhos
        while q:
            u = q.popleft()
            ordem.append(u)
            du = dist[u] + 1
            for v in viz[u]:
                if dist[v] == INF and not bloq[v]:
                    dist[v] = du
                    q.append(v)
        return dist, ordem

    def mapa_fuga(self, bloq):
        """
        "Distância de fuga garantida": fuga(c) = 1 + 2º menor fuga(vizinho).

        Como o jogador fecha uma saída por rodada, o gato precisa de pelo
        menos DUAS boas opções. Se fuga(c) é finito, o gato escapa de c mesmo
        que o jogador sempre bloqueie a melhor saída adjacente.
        Calculado em O(n) com uma BFS que só "fecha" uma célula quando o
        segundo vizinho é finalizado.
        """
        fuga = [INF] * self.n
        cont = [0] * self.n
        q = deque()
        for b in self.celulas_borda:
            if not bloq[b]:
                fuga[b] = 0
                q.append(b)
        viz = self.vizinhos
        while q:
            u = q.popleft()
            fu = fuga[u] + 1
            for v in viz[u]:
                if fuga[v] == INF and not bloq[v]:
                    cont[v] += 1
                    if cont[v] == 2:
                        fuga[v] = fu
                        q.append(v)
        return fuga

    def bfs_de(self, origem, bloq):
        dist = [INF] * self.n
        dist[origem] = 0
        q = deque([origem])
        ordem = []
        viz = self.vizinhos
        while q:
            u = q.popleft()
            ordem.append(u)
            du = dist[u] + 1
            for v in viz[u]:
                if dist[v] == INF and not bloq[v]:
                    dist[v] = du
                    q.append(v)
        return dist, ordem

    def area_acessivel(self, origem, bloq):
        return len(self.bfs_de(origem, bloq)[1])

    def gato_cercado(self):
        return self.distancias_borda(self.bloqueado)[0][self.gato] >= INF

    def rota_fuga(self):
        """Um caminho mínimo do gato até a borda (usado na dica)."""
        dist, _ = self.distancias_borda(self.bloqueado)
        atual = self.gato
        if dist[atual] >= INF:
            return []
        rota = [atual]
        while dist[atual] > 0:
            atual = min(self.vizinhos[atual], key=lambda v: dist[v])
            rota.append(atual)
        return rota

    # -------------------------------------------------------------- avaliação --
    def avaliar(self, gato, bloq, dist=None):
        """Avaliação do ponto de vista do gato (maior = melhor para o gato)."""
        if self.borda[gato]:
            return VITORIA
        if dist is None:
            dist, _ = self.distancias_borda(bloq)
        d = dist[gato]
        if d >= INF:
            return -VITORIA + self.area_acessivel(gato, bloq)
        fuga = self.mapa_fuga(bloq)
        f = min(fuga[gato], 20)
        livres = saidas = 0
        for v in self.vizinhos[gato]:
            if not bloq[v]:
                livres += 1
                if dist[v] < d:
                    saidas += 1
        return -14.0 * f - 5.0 * d + 1.5 * livres + 4.0 * saidas

    def candidatos_cerca(self, gato, bloq, dist, ordem_borda, limite):
        """
        Jogadas do jogador consideradas pelo Minimax (o tabuleiro inteiro seria
        caro demais). Prioriza "gargalos": células por onde passa grande parte
        dos caminhos mínimos do gato até a borda, mais as vizinhas do gato.
        """
        d = dist[gato]
        dg, ordem_gato = self.bfs_de(gato, bloq)
        viz = self.vizinhos

        # nº de caminhos mínimos gato -> c
        cg = [0] * self.n
        cg[gato] = 1
        for u in ordem_gato:
            if dg[u] >= d:
                break
            nu = dg[u] + 1
            for v in viz[u]:
                if dg[v] == nu:
                    cg[v] += cg[u]
        # nº de caminhos mínimos c -> borda
        cb = [0] * self.n
        for u in ordem_borda:
            if dist[u] == 0:
                cb[u] = 1
            else:
                alvo = dist[u] - 1
                cb[u] = sum(cb[v] for v in viz[u] if dist[v] == alvo)

        total = cb[gato] or 1
        pontos = {}
        for c in ordem_gato[1:]:
            if dg[c] > d:
                break
            if dg[c] + dist[c] == d:
                pontos[c] = cg[c] * cb[c] / total + 0.3 / dg[c]
        for v in viz[gato]:
            if not bloq[v]:
                pontos[v] = pontos.get(v, 0.0) + 0.25
        ordenados = sorted(pontos, key=lambda c: -pontos[c])
        return ordenados[:limite]

    # ---------------------------------------------------------------- minimax --
    def _tick(self):
        self.nos += 1
        if self._prazo is not None and (self.nos & 127) == 0:
            if time.perf_counter() > self._prazo:
                raise TempoEsgotado

    def _max(self, gato, bloq, prof, alfa, beta, ply):
        """Vez do gato (maximizador)."""
        self._tick()
        dist, _ = self.distancias_borda(bloq)
        if dist[gato] >= INF:
            return -VITORIA + self.area_acessivel(gato, bloq) + ply
        movs = [v for v in self.vizinhos[gato] if not bloq[v]]
        for v in movs:
            if self.borda[v]:
                return VITORIA - ply - 1
        if prof == 0:
            return self.avaliar(gato, bloq, dist)
        movs.sort(key=lambda v: dist[v])
        melhor = -math.inf
        for m in movs:
            val = self._min(m, bloq, prof - 1, alfa, beta, ply + 1)
            if val > melhor:
                melhor = val
            if melhor > alfa:
                alfa = melhor
            if alfa >= beta:
                break
        return melhor

    def _min(self, gato, bloq, prof, alfa, beta, ply):
        """Vez do jogador (minimizador): coloca uma cerca."""
        self._tick()
        if self.borda[gato]:
            return VITORIA - ply
        dist, ordem = self.distancias_borda(bloq)
        if dist[gato] >= INF:
            return -VITORIA + self.area_acessivel(gato, bloq) + ply
        if prof == 0:
            return self.avaliar(gato, bloq, dist)
        melhor = math.inf
        for c in self.candidatos_cerca(gato, bloq, dist, ordem, self.cfg["largura"]):
            bloq[c] = True
            try:
                val = self._max(gato, bloq, prof - 1, alfa, beta, ply + 1)
            finally:
                bloq[c] = False
            if val < melhor:
                melhor = val
            if melhor < beta:
                beta = melhor
            if alfa >= beta:
                break
        return melhor

    def _melhor_minimax(self, movs):
        bloq = list(self.bloqueado)
        dist, _ = self.distancias_borda(bloq)
        ordem = sorted(movs, key=lambda v: (dist[v], self.rng.random()))
        melhor = ordem[0]
        prazo = time.perf_counter() + self.cfg["tempo"]

        # aprofundamento iterativo: 2, 4, 6... plies enquanto houver tempo
        for prof in range(2, self.cfg["prof"] + 1, 2):
            self._prazo = None if prof == 2 else prazo
            try:
                notas = {}
                alfa, melhor_val, escolhido = -math.inf, -math.inf, None
                for m in ordem:
                    val = self._min(m, bloq, prof - 1, alfa, math.inf, 1)
                    val += self.rng.uniform(0, 0.01)  # desempate variado
                    notas[m] = val
                    if val > melhor_val:
                        melhor_val, escolhido = val, m
                    alfa = max(alfa, melhor_val)
            except TempoEsgotado:
                break
            melhor = escolhido
            self.profundidade = prof
            ordem.sort(key=lambda v: -notas[v])
            if abs(melhor_val) >= VITORIA - 100:  # resultado já decidido
                break
        self._prazo = None
        return melhor

    def escolher_movimento_gato(self):
        """Decide a jogada do gato de acordo com a dificuldade."""
        inicio = time.perf_counter()
        self.nos = 0
        self.profundidade = 0
        movs = self.movimentos_gato()
        if not movs:
            return None
        for v in movs:  # saída imediata: o gato nunca desperdiça
            if self.borda[v]:
                self.tempo_busca = time.perf_counter() - inicio
                return v

        modo = self.cfg["modo"]
        if self.rng.random() < self.cfg["erro"]:
            escolha = self.rng.choice(movs)
        elif modo == "guloso":
            dist, _ = self.distancias_borda(self.bloqueado)
            escolha = min(movs, key=lambda v: (dist[v], self.rng.random()))
        elif modo == "heuristica":
            self.profundidade = 1
            escolha = max(movs, key=lambda v: self.avaliar(v, self.bloqueado)
                          + self.rng.random() * 0.1)
        else:
            escolha = self._melhor_minimax(movs)
        self.tempo_busca = time.perf_counter() - inicio
        return escolha

    # ----------------------------------------------------------------- ações --
    def colocar_cerca(self, pos):
        if (self.vencedor or self.vez != HUMANO or self.bloqueado[pos]
                or pos == self.gato):
            return False
        self.bloqueado[pos] = True
        self.historico.append((pos, self.gato))
        self.cercas += 1
        if self.gato_cercado():
            self.vencedor = HUMANO
        else:
            self.vez = GATO
        return True

    def mover_gato(self, pos):
        self.gato = pos
        if self.borda[pos]:
            self.vencedor = GATO
        elif self.gato_cercado():
            self.vencedor = HUMANO
        self.vez = HUMANO

    def desfazer(self):
        if not self.historico:
            return False
        pos, gato_antes = self.historico.pop()
        self.bloqueado[pos] = False
        self.gato = gato_antes
        self.cercas -= 1
        self.vencedor = None
        self.vez = HUMANO
        return True


# =============================================================================
#  INTERFACE (pygame)
# =============================================================================

LARGURA, ALTURA = 1000, 860
TOPO, RODAPE = 96, 52
FPS = 60
BOARD_SIZE = 11
ARQ_STATS = os.path.join(os.path.expanduser("~"), ".chat_noir_stats.json")

COR = {
    "fundo_topo": (12, 12, 30), "fundo_base": (46, 24, 66),
    "celula": (68, 146, 126), "celula_luz": (120, 200, 170),
    "celula_lado": (28, 66, 64), "borda": (70, 120, 160),
    "borda_luz": (120, 170, 210), "borda_lado": (30, 50, 80),
    "hover": (150, 226, 196),
    "madeira": (128, 80, 44), "madeira_topo": (166, 108, 62),
    "estaca": (244, 226, 192), "estaca_sombra": (96, 58, 30),
    "texto": (238, 234, 252), "texto_suave": (168, 160, 204),
    "ouro": (255, 206, 84), "vermelho": (240, 92, 104), "verde": (110, 222, 150),
    "painel": (26, 22, 46), "painel_borda": (104, 86, 170),
}


# ----------------------------------------------------------------- utilitários
def lerp(a, b, t):
    return a + (b - a) * t


def mistura(c1, c2, t):
    return tuple(int(lerp(a, b, t)) for a, b in zip(c1, c2))


def ease_out_back(t):
    c1 = 1.70158
    return 1 + (c1 + 1) * (t - 1) ** 3 + c1 * (t - 1) ** 2


def ease_in_out(t):
    return t * t * (3 - 2 * t)


def hex_pontos(cx, cy, r):
    return [(cx + r * math.cos(math.radians(60 * i - 30)),
             cy + r * math.sin(math.radians(60 * i - 30))) for i in range(6)]


def poligono(surf, cor, pts):
    ip = [(int(round(x)), int(round(y))) for x, y in pts]
    pygame.gfxdraw.filled_polygon(surf, ip, cor)
    pygame.gfxdraw.aapolygon(surf, ip, cor)


def circulo(surf, cor, x, y, r):
    r = max(1, int(r))
    pygame.gfxdraw.filled_circle(surf, int(x), int(y), r, cor)
    pygame.gfxdraw.aacircle(surf, int(x), int(y), r, cor)


def elipse(surf, cor, x, y, rx, ry):
    rx, ry = max(1, int(rx)), max(1, int(ry))
    pygame.gfxdraw.filled_ellipse(surf, int(x), int(y), rx, ry, cor)
    pygame.gfxdraw.aaellipse(surf, int(x), int(y), rx, ry, cor)


_cache_brilho = {}


def brilho(raio, cor):
    """Superfície com gradiente radial (halo), em cache."""
    chave = (int(raio), cor)
    if chave not in _cache_brilho:
        r = int(raio)
        s = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
        for i in range(r, 0, -1):
            a = int(cor[3] * (1 - i / r) ** 2) if len(cor) == 4 else int(90 * (1 - i / r) ** 2)
            pygame.draw.circle(s, (*cor[:3], a), (r, r), i)
        _cache_brilho[chave] = s
    return _cache_brilho[chave]


def texto(surf, fonte, s, cor, pos, ancora="topleft", sombra=True):
    img = fonte.render(s, True, cor)
    r = img.get_rect(**{ancora: pos})
    if sombra:
        sh = fonte.render(s, True, (0, 0, 0))
        sh.set_alpha(110)
        surf.blit(sh, r.move(2, 2))
    surf.blit(img, r)
    return r


def carregar_stats():
    try:
        with open(ARQ_STATS, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def salvar_stats(stats):
    try:
        with open(ARQ_STATS, "w", encoding="utf-8") as f:
            json.dump(stats, f, indent=2)
    except OSError:
        pass


# ------------------------------------------------------------------------ sons
class Sons:
    """Efeitos sonoros sintetizados na hora (sem arquivos externos)."""

    def __init__(self):
        self.ativo = True
        self.ok = False
        self.sons = {}
        try:
            pygame.mixer.init(22050, -16, 1, 512)
            freq, _, canais = pygame.mixer.get_init()
            self.freq, self.canais = freq, canais
            self.sons = {
                "cerca": self._gerar([(260, 90, 0.11, 0.55)], ruido=0.35),
                "pulo": self._gerar([(320, 520, 0.07, 0.18)]),
                "miau": self._gerar([(480, 820, 0.12, 0.3), (820, 520, 0.28, 0.3)],
                                    vibrato=True, continuo=True),
                "vitoria": self._gerar([(523, 523, 0.11, 0.3), (659, 659, 0.11, 0.3),
                                        (784, 784, 0.11, 0.3), (1046, 1046, 0.32, 0.3)]),
                "derrota": self._gerar([(440, 330, 0.22, 0.3), (330, 180, 0.45, 0.3)]),
                "clique": self._gerar([(900, 700, 0.04, 0.2)]),
                "erro": self._gerar([(160, 140, 0.09, 0.3)]),
            }
            self.ok = True
        except Exception:  # sem dispositivo de áudio: segue em silêncio
            self.ok = False

    def _gerar(self, segmentos, ruido=0.0, vibrato=False, continuo=False):
        buf = array("h")
        fase = 0.0
        rnd = random.Random(7)
        total = sum(int(self.freq * s[2]) for s in segmentos)
        k = 0
        for f0, f1, dur, vol in segmentos:
            n = int(self.freq * dur)
            for i in range(n):
                t = i / n
                f = f0 + (f1 - f0) * t
                if vibrato:
                    f *= 1 + 0.03 * math.sin(k / self.freq * 2 * math.pi * 7)
                fase += 2 * math.pi * f / self.freq
                if continuo:
                    tt = k / total
                    env = min(1.0, k / (0.02 * self.freq)) * (1 - tt) ** 0.8
                else:
                    env = min(1.0, i / (0.005 * self.freq)) * (1 - t) ** 1.6
                v = math.sin(fase) * (1 - ruido) + (rnd.uniform(-1, 1) * ruido)
                amostra = int(32000 * vol * env * v)
                for _ in range(self.canais):
                    buf.append(amostra)
                k += 1
        return pygame.mixer.Sound(buffer=buf.tobytes())

    def tocar(self, nome):
        if self.ok and self.ativo and nome in self.sons:
            self.sons[nome].play()


# ------------------------------------------------------------------ partículas
class Particula:
    __slots__ = ("x", "y", "vx", "vy", "vida", "vida_max", "cor", "tam", "grav", "rot", "vrot", "forma")

    def __init__(self, x, y, vx, vy, vida, cor, tam, grav=600.0, forma="circulo"):
        self.x, self.y, self.vx, self.vy = x, y, vx, vy
        self.vida = self.vida_max = vida
        self.cor, self.tam, self.grav, self.forma = cor, tam, grav, forma
        self.rot = random.uniform(0, math.pi)
        self.vrot = random.uniform(-8, 8)

    def atualizar(self, dt):
        self.vy += self.grav * dt
        self.vx *= 0.99
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.rot += self.vrot * dt
        self.vida -= dt
        return self.vida > 0

    def desenhar(self, surf):
        k = max(0.0, self.vida / self.vida_max)
        a = int(255 * min(1.0, k * 1.6))
        if self.forma == "confete":
            w, h = self.tam, self.tam * 0.5 * abs(math.cos(self.rot))
            c, s = math.cos(self.rot * 0.7), math.sin(self.rot * 0.7)
            pts = [(self.x + dx * c - dy * s, self.y + dx * s + dy * c)
                   for dx, dy in ((-w, -h), (w, -h), (w, h), (-w, h))]
            poligono(surf, (*self.cor, a), pts)
        else:
            circulo(surf, (*self.cor, a), self.x, self.y, self.tam * (0.4 + 0.6 * k))


# ----------------------------------------------------------------------- botão
class Botao:
    def __init__(self, rect, rotulo, acao, tecla=""):
        self.rect = pygame.Rect(rect)
        self.rotulo, self.acao, self.tecla = rotulo, acao, tecla
        self.h = 0.0
        self.ativo = True

    def atualizar(self, dt, mouse):
        alvo = 1.0 if (self.ativo and self.rect.collidepoint(mouse)) else 0.0
        self.h += (alvo - self.h) * min(1.0, dt * 14)

    def desenhar(self, surf, fonte, fonte_p, cor=(104, 86, 170)):
        r = self.rect.inflate(int(6 * self.h), int(4 * self.h))
        base = mistura((40, 34, 70), cor, 0.25 + 0.45 * self.h) if self.ativo else (40, 38, 52)
        s = pygame.Surface(r.size, pygame.SRCALPHA)
        pygame.draw.rect(s, (*base, 235), s.get_rect(), border_radius=12)
        pygame.draw.rect(s, (*mistura(cor, (255, 255, 255), 0.3 * self.h), 255 if self.ativo else 70),
                         s.get_rect(), 2, border_radius=12)
        surf.blit(s, r)
        cor_txt = COR["texto"] if self.ativo else (110, 106, 130)
        if self.tecla:
            texto(surf, fonte, self.rotulo, cor_txt, (r.centerx, r.centery - 7), "center", False)
            texto(surf, fonte_p, self.tecla, COR["texto_suave"] if self.ativo else (90, 88, 110),
                  (r.centerx, r.centery + 12), "center", False)
        else:
            texto(surf, fonte, self.rotulo, cor_txt, r.center, "center", False)

    def clicou(self, pos):
        return self.ativo and self.rect.collidepoint(pos)


# ------------------------------------------------------------------- o gato 🐈‍⬛
def desenhar_gato(surf, x, y, s, t, olhar=(0.0, 0.0), lado=1, estado="normal", piscar=False):
    """Gato preto vetorial. s ~ raio da célula; lado = 1 (direita) / -1."""
    preto = (18, 16, 26)
    contorno = (86, 78, 124)
    rosa = (236, 140, 172)
    amarelo = (255, 214, 74)

    elipse(surf, (0, 0, 0, 90), x, y + s * 0.64, s * 0.6, s * 0.15)

    # cauda balançando
    bx, by = x - lado * s * 0.36, y + s * 0.45
    pts = []
    for i in range(12):
        k = i / 11
        onda = math.sin(t * 2.6 - k * 2.8) * s * 0.16 * k
        px = bx - lado * (s * 0.42 * math.sin(k * 1.9)) + lado * onda
        py = by - s * 0.95 * k * k + abs(onda) * 0.3
        pts.append((px, py))
    for px, py in pts:
        circulo(surf, contorno, px, py, s * 0.1 + 1.5)
    for i, (px, py) in enumerate(pts):
        circulo(surf, preto, px, py, s * (0.1 - 0.02 * i / 11))

    # corpo e patas
    elipse(surf, contorno, x, y + s * 0.28, s * 0.46 + 2, s * 0.36 + 2)
    elipse(surf, preto, x, y + s * 0.28, s * 0.46, s * 0.36)
    for dx in (-0.17, 0.17):
        elipse(surf, contorno, x + dx * s, y + s * 0.6, s * 0.13 + 1.5, s * 0.08 + 1.5)
        elipse(surf, preto, x + dx * s, y + s * 0.6, s * 0.13, s * 0.08)

    # cabeça
    hx, hy = x + lado * s * 0.05, y - s * 0.2
    queda = 0.14 if estado == "triste" else 0.0
    for sx in (-1, 1):
        base1 = (hx + sx * s * 0.34, hy - s * 0.1)
        ponta = (hx + sx * s * (0.27 + queda * 1.6), hy - s * (0.58 - queda * 1.4))
        base2 = (hx + sx * s * 0.05, hy - s * 0.33)
        poligono(surf, preto, [base1, ponta, base2])
        pygame.gfxdraw.aapolygon(surf, [(int(a), int(b)) for a, b in (base1, ponta, base2)], contorno)
        cx_, cy_ = [(base1[j] + ponta[j] + base2[j]) / 3 for j in (0, 1)]
        interno = [(cx_ + (p[0] - cx_) * 0.5, cy_ + (p[1] - cy_) * 0.5 + s * 0.03)
                   for p in (base1, ponta, base2)]
        poligono(surf, rosa, interno)
    circulo(surf, contorno, hx, hy, s * 0.38 + 2)
    circulo(surf, preto, hx, hy, s * 0.38)

    # olhos
    ox, oy = olhar
    for sx in (-1, 1):
        ex, ey = hx + sx * s * 0.15, hy - s * 0.03
        if estado == "feliz":
            pygame.draw.lines(surf, amarelo, False, [(ex - s * 0.09, ey + s * 0.03),
                                                     (ex, ey - s * 0.06),
                                                     (ex + s * 0.09, ey + s * 0.03)], 3)
            continue
        surf.blit(brilho(s * 0.22, (255, 214, 74, 70)), (ex - s * 0.22, ey - s * 0.22))
        if piscar:
            pygame.draw.line(surf, amarelo, (ex - s * 0.09, ey), (ex + s * 0.09, ey), 2)
            continue
        ry = s * (0.065 if estado == "triste" else 0.12)
        ey2 = ey + (s * 0.04 if estado == "triste" else 0)
        elipse(surf, amarelo, ex, ey2, s * 0.1, ry)
        elipse(surf, (10, 10, 14), ex + ox * s * 0.04, ey2 + oy * s * 0.03,
               s * 0.035, max(1.0, ry * 0.78))
        circulo(surf, (255, 255, 255), ex - s * 0.03, ey2 - ry * 0.45, max(1.0, s * 0.025))
        if estado == "triste":
            pygame.draw.line(surf, contorno, (ex - sx * s * 0.1, ey - s * 0.12),
                             (ex + sx * s * 0.08, ey - s * 0.07), 2)

    # focinho e bigodes
    nx, ny = hx, hy + s * 0.12
    poligono(surf, rosa, [(nx - s * 0.045, ny - s * 0.025), (nx + s * 0.045, ny - s * 0.025),
                          (nx, ny + s * 0.03)])
    for sx in (-1, 1):
        for k in (-1, 0, 1):
            pygame.draw.aaline(surf, (170, 166, 196), (nx + sx * s * 0.1, ny + s * 0.02),
                               (nx + sx * s * 0.5, ny + s * (0.0 + k * 0.07)))

    # balão de pensamento
    if estado == "pensando":
        bx, by = hx + s * 0.55, hy - s * 0.75
        circulo(surf, (240, 236, 255), hx + s * 0.3, hy - s * 0.42, s * 0.05)
        circulo(surf, (240, 236, 255), hx + s * 0.4, hy - s * 0.55, s * 0.08)
        r = pygame.Rect(0, 0, s * 1.05, s * 0.56)
        r.center = (bx + s * 0.25, by - s * 0.1)
        pygame.draw.rect(surf, (240, 236, 255), r, border_radius=int(s * 0.24))
        for i in range(3):
            fase = (t * 3 - i * 0.35) % 1.0
            dy = -abs(math.sin(fase * math.pi)) * s * 0.06
            circulo(surf, (60, 50, 100), r.centerx + (i - 1) * s * 0.26, r.centery + dy, s * 0.07)


# ----------------------------------------------------------------- aplicação --
class App:
    def __init__(self):
        pygame.mixer.pre_init(22050, -16, 1, 512)
        pygame.init()
        self.tela = pygame.display.set_mode((LARGURA, ALTURA))
        pygame.display.set_caption("Chat Noir — Cerque o gato!")
        self.relogio = pygame.time.Clock()
        self.sons = Sons()
        self.stats = carregar_stats()

        nomes = "dejavusans,verdana,arial,freesans"
        self.f_titulo = pygame.font.SysFont(nomes, 60, bold=True)
        self.f_grande = pygame.font.SysFont(nomes, 36, bold=True)
        self.f_media = pygame.font.SysFont(nomes, 22, bold=True)
        self.f_texto = pygame.font.SysFont(nomes, 18)
        self.f_peq = pygame.font.SysFont(nomes, 13)

        self.fundo = self._criar_fundo()
        rnd = random.Random(3)
        self.estrelas = [(rnd.uniform(0, LARGURA), rnd.uniform(0, ALTURA * 0.9),
                          rnd.uniform(0.6, 1.8), rnd.uniform(0, math.tau)) for _ in range(110)]
        self.vagalumes = [[rnd.uniform(0, LARGURA), rnd.uniform(0, ALTURA),
                           rnd.uniform(0, math.tau)] for _ in range(14)]

        self._layout()
        self._icone()

        self.t = 0.0
        self.cena = "menu"
        self.particulas = []
        self.tremor = 0.0
        self.mouse = (0, 0)
        self.prox_piscar = 2.0
        self.piscando = 0.0
        self.jogo = None
        self.dif = DIFICULDADES[2]

        self.botoes_menu = []
        for i, d in enumerate(DIFICULDADES):
            b = Botao((LARGURA // 2 - 260, 372 + i * 88, 520, 74), d["nome"], d)
            self.botoes_menu.append(b)

        x0 = LARGURA - 4 * 112 - 16
        self.botoes_hud = {
            "dica": Botao((x0, 20, 104, 56), "Dica", "dica", "H"),
            "desfazer": Botao((x0 + 112, 20, 104, 56), "Desfazer", "desfazer", "Z"),
            "reiniciar": Botao((x0 + 224, 20, 104, 56), "Reiniciar", "reiniciar", "R"),
            "menu": Botao((x0 + 336, 20, 104, 56), "Menu", "menu", "Esc"),
        }
        self.botoes_fim = {
            "denovo": Botao((0, 0, 160, 50), "Jogar de novo", "reiniciar"),
            "desfazer": Botao((0, 0, 160, 50), "Desfazer", "desfazer"),
            "menu": Botao((0, 0, 160, 50), "Menu", "menu"),
        }

    # -------------------------------------------------------------- preparo --
    def _criar_fundo(self):
        s = pygame.Surface((LARGURA, ALTURA))
        for y in range(ALTURA):
            pygame.draw.line(s, mistura(COR["fundo_topo"], COR["fundo_base"], y / ALTURA),
                             (0, y), (LARGURA, y))
        # lua
        lx, ly = LARGURA - 120, 170
        s.blit(brilho(170, (200, 190, 255, 60)), (lx - 170, ly - 170))
        pygame.draw.circle(s, (236, 232, 214), (lx, ly), 46)
        pygame.draw.circle(s, mistura(COR["fundo_topo"], COR["fundo_base"], ly / ALTURA),
                           (lx + 20, ly - 12), 42)
        # silhueta de telhados
        rnd = random.Random(11)
        x = 0
        cor_tel = (16, 12, 30)
        while x < LARGURA:
            w = rnd.randint(60, 140)
            h = rnd.randint(40, 110)
            pygame.draw.rect(s, cor_tel, (x, ALTURA - h, w, h))
            pygame.draw.polygon(s, cor_tel, [(x - 6, ALTURA - h), (x + w // 2, ALTURA - h - rnd.randint(20, 50)),
                                             (x + w + 6, ALTURA - h)])
            for _ in range(rnd.randint(0, 3)):
                jx = x + rnd.randint(8, max(9, w - 18))
                jy = ALTURA - h + rnd.randint(10, max(11, h - 20))
                pygame.draw.rect(s, (90, 76, 40) if rnd.random() < 0.6 else (40, 34, 60), (jx, jy, 9, 12))
            x += w
        return s

    def _layout(self):
        sq3 = math.sqrt(3)
        n = BOARD_SIZE
        aw, ah = LARGURA - 60, ALTURA - TOPO - RODAPE - 20
        self.R = min(aw / (sq3 * (n + 0.5)), ah / (1.5 * (n - 1) + 2))
        bw, bh = sq3 * self.R * (n + 0.5), self.R * (1.5 * (n - 1) + 2)
        ox = 30 + (aw - bw) / 2 + sq3 * self.R / 2
        oy = TOPO + 10 + (ah - bh) / 2 + self.R
        self.centros = []
        for i in range(n * n):
            r, c = divmod(i, n)
            self.centros.append((ox + c * sq3 * self.R + (sq3 * self.R / 2 if r % 2 else 0),
                                 oy + r * 1.5 * self.R))
        self.centro_tab = (ox + bw / 2 - sq3 * self.R / 2, oy + bh / 2 - self.R)

    def _icone(self):
        ic = pygame.Surface((64, 64), pygame.SRCALPHA)
        desenhar_gato(ic, 32, 34, 40, 0.0)
        pygame.display.set_icon(ic)

    # ---------------------------------------------------------------- partida --
    def novo_jogo(self, dif=None):
        self.dif = dif or self.dif
        self.jogo = ChatNoir(BOARD_SIZE, self.dif)
        self.cena = "jogo"
        self.estado = "humano"
        self.dica = False
        self.ia_resultado = None
        self.ia_inicio = 0.0
        self.fim_t = 0.0
        self.registrado = False
        self.msg = ("Sua vez", "Clique para colocar uma cerca")
        # cercas iniciais surgem em cascata
        self.anim_cerca = {}
        ordem = sorted(self.jogo.iniciais,
                       key=lambda i: math.dist(self.centros[i], self.centro_tab))
        for k, i in enumerate(ordem):
            self.anim_cerca[i] = self.t + 0.15 + k * 0.05
        self.gato_xy = list(self.centros[self.jogo.gato])
        self.anim_gato = None
        self.lado = 1
        self.particulas.clear()

    def _clique_celula(self, pos):
        best, bd = None, self.R
        for i, (cx, cy) in enumerate(self.centros):
            d = math.hypot(pos[0] - cx, pos[1] - cy)
            if d < bd:
                best, bd = i, d
        return best

    def _celula_jogavel(self, i):
        return (i is not None and self.estado == "humano" and not self.jogo.bloqueado[i]
                and i != self.jogo.gato)

    def colocar(self, i):
        if not self._celula_jogavel(i):
            if i is not None and self.estado == "humano":
                self.sons.tocar("erro")
                self.tremor = max(self.tremor, 0.12)
            return
        self.jogo.colocar_cerca(i)
        self.anim_cerca[i] = self.t
        self.sons.tocar("cerca")
        cx, cy = self.centros[i]
        for _ in range(16):
            a = random.uniform(0, math.tau)
            v = random.uniform(60, 220)
            self.particulas.append(Particula(cx, cy, math.cos(a) * v, math.sin(a) * v - 120,
                                             random.uniform(0.35, 0.7),
                                             random.choice([COR["madeira_topo"], COR["estaca"], (200, 170, 120)]),
                                             random.uniform(2, 4.5)))
        if self.jogo.vencedor == HUMANO:
            self._terminar()
        else:
            self._iniciar_ia()

    def _iniciar_ia(self):
        self.estado = "ia"
        self.ia_inicio = self.t
        self.ia_resultado = None
        self.msg = ("Gato pensando", "")
        jogo = self.jogo

        def trabalho():
            mov = jogo.escolher_movimento_gato()
            self.ia_resultado = (jogo, mov)

        threading.Thread(target=trabalho, daemon=True).start()

    def _aplicar_ia(self, mov):
        j = self.jogo
        de = self.centros[j.gato]
        j.mover_gato(mov)
        para = self.centros[mov]
        self.lado = 1 if para[0] >= de[0] else -1
        self.anim_gato = (de, para, self.t, 0.3)
        self.estado = "anim"
        self.sons.tocar("pulo")

    def _terminar(self):
        j = self.jogo
        self.estado = "fim"
        self.fim_t = self.t
        st = self.stats.setdefault(self.dif["id"], {"vitorias": 0, "derrotas": 0, "melhor": None})
        if not self.registrado:
            self.registrado = True
            if j.vencedor == HUMANO:
                st["vitorias"] += 1
                if st["melhor"] is None or j.cercas < st["melhor"]:
                    st["melhor"] = j.cercas
                    self.recorde = True
                else:
                    self.recorde = False
            else:
                st["derrotas"] += 1
                self.recorde = False
            salvar_stats(self.stats)
        if j.vencedor == HUMANO:
            self.sons.tocar("vitoria")
            self.msg = ("Gato encurralado!", "Você venceu a partida")
            for _ in range(140):
                self.particulas.append(Particula(
                    random.uniform(0, LARGURA), random.uniform(-200, -10),
                    random.uniform(-60, 60), random.uniform(50, 200), random.uniform(2.0, 3.5),
                    random.choice([COR["ouro"], COR["verde"], (120, 180, 255), COR["vermelho"], (230, 140, 255)]),
                    random.uniform(5, 9), grav=140, forma="confete"))
        else:
            self.sons.tocar("miau")
            self.sons.tocar("derrota")
            self.msg = ("O gato escapou!", "Tente de novo")
            self.tremor = 0.45

    def desfazer(self):
        if (self.jogo and self.dif["desfazer"] and self.estado in ("humano", "fim")
                and self.jogo.desfazer()):
            # cada partida conta uma única vez nas estatísticas (o 1º resultado)
            self.estado = "humano"
            self.anim_gato = None
            self.gato_xy = list(self.centros[self.jogo.gato])
            self.msg = ("Jogada desfeita", "Sua vez de novo")
            self.sons.tocar("clique")

    def acao(self, nome):
        if nome == "dica":
            self.dica = not self.dica
            self.sons.tocar("clique")
        elif nome == "desfazer":
            self.desfazer()
        elif nome == "reiniciar":
            self.sons.tocar("clique")
            self.novo_jogo()
        elif nome == "menu":
            self.sons.tocar("clique")
            self.cena = "menu"
            self.particulas.clear()

    # ------------------------------------------------------------- eventos --
    def eventos(self):
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                return False
            if ev.type == pygame.MOUSEMOTION:
                self.mouse = ev.pos
            if ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_m:
                    self.sons.ativo = not self.sons.ativo
                elif self.cena == "menu":
                    if ev.key == pygame.K_ESCAPE:
                        return False
                    if pygame.K_1 <= ev.key <= pygame.K_4:
                        self.sons.tocar("clique")
                        self.novo_jogo(DIFICULDADES[ev.key - pygame.K_1])
                else:
                    teclas = {pygame.K_h: "dica", pygame.K_z: "desfazer",
                              pygame.K_r: "reiniciar", pygame.K_ESCAPE: "menu"}
                    if ev.key in teclas:
                        self.acao(teclas[ev.key])
            if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                if self.cena == "menu":
                    for b in self.botoes_menu:
                        if b.clicou(ev.pos):
                            self.sons.tocar("clique")
                            self.novo_jogo(b.acao)
                            break
                elif self.estado == "fim":
                    if self.t - self.fim_t > 0.6:
                        for b in self.botoes_fim.values():
                            if b.clicou(ev.pos):
                                self.acao(b.acao)
                                break
                else:
                    for b in self.botoes_hud.values():
                        if b.clicou(ev.pos):
                            self.acao(b.acao)
                            break
                    else:
                        self.colocar(self._clique_celula(ev.pos))
        return True

    # ----------------------------------------------------------- atualização --
    def atualizar(self, dt):
        self.t += dt
        self.tremor = max(0.0, self.tremor - dt)
        self.particulas = [p for p in self.particulas if p.atualizar(dt)]
        for v in self.vagalumes:
            v[2] += dt * 0.6
            v[0] += math.cos(v[2] * 1.3) * 12 * dt
            v[1] += math.sin(v[2]) * 9 * dt

        # piscar do gato
        self.prox_piscar -= dt
        if self.prox_piscar <= 0:
            self.piscando = 0.14
            self.prox_piscar = random.uniform(1.8, 4.5)
        self.piscando = max(0.0, self.piscando - dt)

        if self.cena == "menu":
            for b in self.botoes_menu:
                b.atualizar(dt, self.mouse)
            return

        j = self.jogo
        self.botoes_hud["desfazer"].ativo = (self.dif["desfazer"] and bool(j.historico)
                                             and self.estado in ("humano", "fim"))
        for b in self.botoes_hud.values():
            b.atualizar(dt, self.mouse)
        self.botoes_fim["desfazer"].ativo = self.dif["desfazer"] and bool(j.historico)
        for b in self.botoes_fim.values():
            b.atualizar(dt, self.mouse)

        if self.estado == "ia" and self.ia_resultado is not None:
            if self.t - self.ia_inicio >= 0.45:
                jogo, mov = self.ia_resultado
                self.ia_resultado = None
                if jogo is j:
                    if mov is None:
                        j.vencedor = HUMANO
                        self._terminar()
                    else:
                        self._aplicar_ia(mov)

        if self.anim_gato:
            de, para, t0, dur = self.anim_gato
            k = min(1.0, (self.t - t0) / dur)
            e = ease_in_out(k)
            self.gato_xy = [lerp(de[0], para[0], e),
                            lerp(de[1], para[1], e) - math.sin(k * math.pi) * self.R * 0.45]
            if k >= 1.0:
                self.anim_gato = None
                if self.estado == "anim":
                    if j.vencedor == GATO:
                        # o gato dispara para fora do tabuleiro
                        cx, cy = self.centro_tab
                        dx, dy = para[0] - cx, para[1] - cy
                        n = math.hypot(dx, dy) or 1
                        fora = (para[0] + dx / n * self.R * 5, para[1] + dy / n * self.R * 5)
                        self.anim_gato = (para, fora, self.t, 0.55)
                        self.estado = "fuga"
                        for _ in range(20):
                            self.particulas.append(Particula(
                                para[0], para[1] + self.R * 0.5, random.uniform(-90, 90),
                                random.uniform(-160, -40), random.uniform(0.4, 0.8),
                                (150, 140, 170), random.uniform(3, 6), grav=300))
                    elif j.vencedor == HUMANO:
                        self._terminar()
                    else:
                        self.estado = "humano"
                        d = j.distancias_borda(j.bloqueado)[0][j.gato]
                        if d <= 1:
                            self.msg = ("Cuidado!", "O gato está a 1 passo da borda")
                        elif len(j.historico) % 3 == 0:
                            self.msg = ("Sua vez", "Dica: não deixe o gato ter duas saídas")
                        else:
                            self.msg = ("Sua vez", "Clique para colocar uma cerca")
                elif self.estado == "fuga":
                    self._terminar()

    # ------------------------------------------------------------- desenho --
    def desenhar_fundo(self, surf):
        surf.blit(self.fundo, (0, 0))
        for x, y, r, f in self.estrelas:
            a = 0.5 + 0.5 * math.sin(self.t * 1.7 + f)
            circulo(surf, (230, 226, 255, int(60 + 160 * a)), x, y, r)
        for x, y, f in self.vagalumes:
            a = 0.5 + 0.5 * math.sin(self.t * 2.3 + f * 3)
            surf.blit(brilho(14, (255, 230, 120, int(40 + 90 * a))), (x - 14, y - 14))
            circulo(surf, (255, 240, 170, int(120 + 120 * a)), x, y, 1.6)

    def desenhar_menu(self, surf):
        self.desenhar_fundo(surf)
        cx = LARGURA // 2
        # título com brilho pulsante
        pulso = 0.5 + 0.5 * math.sin(self.t * 2)
        surf.blit(brilho(220, (150, 110, 255, int(50 + 40 * pulso))), (cx - 220, 100 - 220))
        for dx, dy in ((-3, 0), (3, 0), (0, -3), (0, 3)):
            img = self.f_titulo.render("Chat Noir", True, (120, 80, 220))
            img.set_alpha(110)
            surf.blit(img, img.get_rect(center=(cx + dx, 92 + dy)))
        texto(surf, self.f_titulo, "Chat Noir", COR["texto"], (cx, 92), "center")
        texto(surf, self.f_texto, "Cerque o gato preto antes que ele fuja do tabuleiro!",
              COR["texto_suave"], (cx, 146), "center")

        # gato gigante olhando para o mouse
        gx, gy = cx, 262 + math.sin(self.t * 2) * 4
        olhar = self._olhar(gx, gy)
        desenhar_gato(surf, gx, gy, 92, self.t, olhar, 1, "normal", self.piscando > 0)

        for i, (b, d) in enumerate(zip(self.botoes_menu, DIFICULDADES)):
            r = b.rect.inflate(int(10 * b.h), int(6 * b.h))
            s = pygame.Surface(r.size, pygame.SRCALPHA)
            pygame.draw.rect(s, (*mistura(COR["painel"], d["cor"], 0.12 + 0.2 * b.h), 230),
                             s.get_rect(), border_radius=16)
            pygame.draw.rect(s, (*d["cor"], 140 + int(115 * b.h)), s.get_rect(), 2, border_radius=16)
            surf.blit(s, r)
            if b.h > 0.05:
                surf.blit(brilho(60, (*d["cor"], int(80 * b.h))), (r.x - 40, r.centery - 60))
            circulo(surf, d["cor"], r.x + 34, r.centery, 15)
            texto(surf, self.f_media, str(i + 1), (20, 18, 30), (r.x + 34, r.centery), "center", False)
            texto(surf, self.f_media, d["nome"], COR["texto"], (r.x + 64, r.y + 12))
            texto(surf, self.f_peq, d["desc"], COR["texto_suave"], (r.x + 64, r.y + 44), sombra=False)
            st = self.stats.get(d["id"])
            if st:
                linha1 = f"{st['vitorias']}V · {st['derrotas']}D"
                linha2 = f"recorde: {st['melhor']} cercas" if st["melhor"] is not None else "sem vitórias"
                texto(surf, self.f_texto, linha1, COR["texto"], (r.right - 18, r.y + 14), "topright", False)
                texto(surf, self.f_peq, linha2, COR["ouro"], (r.right - 18, r.y + 44), "topright", False)
            else:
                texto(surf, self.f_peq, "nunca jogado", COR["texto_suave"], (r.right - 18, r.centery),
                      "midright", False)

        som = "ligado" if self.sons.ativo else "desligado"
        if not self.sons.ok:
            som = "indisponível"
        texto(surf, self.f_peq, f"Escolha a dificuldade (1–4)   ·   Som: {som} (M)   ·   Esc para sair",
              COR["texto_suave"], (cx, ALTURA - 26), "center")

    def _olhar(self, gx, gy):
        dx, dy = self.mouse[0] - gx, self.mouse[1] - gy
        n = math.hypot(dx, dy) or 1
        k = min(1.0, n / 200)
        return (dx / n * k, dy / n * k)

    def desenhar_tabuleiro(self, surf, ox, oy):
        j = self.jogo
        R = self.R
        hover = self._clique_celula(self.mouse)
        jogavel = self._celula_jogavel(hover)
        rota = set(j.rota_fuga()) if self.dica and self.estado == "humano" else set()
        viz_gato = set(j.vizinhos[j.gato]) if self.dica else set()

        for i, (cx, cy) in enumerate(self.centros):
            cx += ox
            cy += oy
            t0 = self.anim_cerca.get(i)
            if j.bloqueado[i] and (t0 is None or self.t >= t0):
                continue  # cercas são desenhadas depois (ficam "por cima")
            borda = j.borda[i]
            topo = COR["borda"] if borda else COR["celula"]
            lado = COR["borda_lado"] if borda else COR["celula_lado"]
            luz = COR["borda_luz"] if borda else COR["celula_luz"]
            onda = 0.5 + 0.5 * math.sin(self.t * 1.5 + cx * 0.02 + cy * 0.015)
            topo = mistura(topo, luz, 0.08 * onda)
            eleva = 0
            if i == hover and jogavel:
                topo = mistura(topo, COR["hover"], 0.55)
                eleva = 3
            poligono(surf, (6, 6, 18, 110), hex_pontos(cx, cy + 6, R * 0.94))
            poligono(surf, lado, hex_pontos(cx, cy + 3, R * 0.93))
            poligono(surf, topo, hex_pontos(cx, cy - eleva, R * 0.93))
            poligono(surf, (*luz, 50), hex_pontos(cx, cy - 2 - eleva, R * 0.62))
            if i in viz_gato:
                pts = [(int(x), int(y)) for x, y in hex_pontos(cx, cy - eleva, R * 0.86)]
                pygame.draw.polygon(surf, (255, 130, 130), pts, 2)
            if i in rota and i != j.gato:
                a = 0.5 + 0.5 * math.sin(self.t * 6 - len(rota) * 0.1)
                circulo(surf, (*COR["ouro"], int(140 + 110 * a)), cx, cy, R * 0.16)
            if i == hover and jogavel:
                pygame.gfxdraw.aapolygon(surf, [(int(x), int(y)) for x, y in hex_pontos(cx, cy - eleva, R * 0.93)],
                                         (255, 255, 255))
                self._desenhar_cerca(surf, cx, cy - eleva, 0.75, fantasma=True)

        # cercas ordenadas por linha para sobreposição correta
        for i in range(j.n):
            if not j.bloqueado[i]:
                continue
            t0 = self.anim_cerca.get(i)
            if t0 is not None and self.t < t0:
                continue
            k = 1.0 if t0 is None else min(1.0, (self.t - t0) / 0.35)
            cx, cy = self.centros[i]
            self._desenhar_cerca(surf, cx + ox, cy + oy, max(0.05, ease_out_back(k)))

    def _desenhar_cerca(self, surf, cx, cy, escala, fantasma=False):
        R = self.R * 0.93 * escala
        h = 8 * escala
        if fantasma:
            a = int(110 + 50 * math.sin(self.t * 6))
            cor_estaca = (*COR["estaca"], a)
            cor_sombra = (*COR["estaca_sombra"], a)
        else:
            poligono(surf, (6, 6, 18, 120), hex_pontos(cx, cy + 6, R))
            poligono(surf, COR["madeira"], hex_pontos(cx, cy + 3, R))
            poligono(surf, COR["madeira_topo"], hex_pontos(cx, cy + 3 - h, R))
            poligono(surf, (*COR["estaca"], 35), hex_pontos(cx, cy + 1 - h, R * 0.7))
            cor_estaca, cor_sombra = COR["estaca"], COR["estaca_sombra"]
        topo = cy + 3 - h
        # trilhos
        for dy in (-0.12, 0.24):
            rr = pygame.Rect(0, 0, R * 1.12, max(2, R * 0.12))
            rr.center = (cx, topo + dy * R)
            pygame.draw.rect(surf, cor_sombra, rr.move(0, 2), border_radius=2)
            pygame.draw.rect(surf, cor_estaca, rr, border_radius=2)
        # estacas pontudas
        for dx in (-0.36, 0.0, 0.36):
            px = cx + dx * R
            w = R * 0.11
            pts = [(px - w, topo + R * 0.42), (px - w, topo - R * 0.3), (px, topo - R * 0.46),
                   (px + w, topo - R * 0.3), (px + w, topo + R * 0.42)]
            poligono(surf, cor_sombra, [(x + 1.5, y + 2) for x, y in pts])
            poligono(surf, cor_estaca, pts)

    def desenhar_hud(self, surf):
        j = self.jogo
        barra = pygame.Surface((LARGURA, TOPO), pygame.SRCALPHA)
        barra.fill((10, 8, 22, 170))
        pygame.draw.line(barra, (*COR["painel_borda"], 120), (0, TOPO - 1), (LARGURA, TOPO - 1), 2)
        surf.blit(barra, (0, 0))
        texto(surf, self.f_grande, "Chat Noir", COR["texto"], (24, 12))
        chip = pygame.Rect(26, 62, 0, 24)
        img = self.f_peq.render(self.dif["nome"].upper(), True, (20, 18, 30))
        chip.width = img.get_width() + 20
        pygame.draw.rect(surf, self.dif["cor"], chip, border_radius=12)
        surf.blit(img, img.get_rect(center=chip.center))
        texto(surf, self.f_texto, f"Cercas: {j.cercas}", COR["texto_suave"], (chip.right + 14, 63))

        # status central
        if self.estado == "ia":
            cor = COR["ouro"]
        elif self.estado == "fim" or self.estado == "fuga":
            cor = COR["verde"] if j.vencedor == HUMANO else COR["vermelho"]
        else:
            cor = COR["texto"]
        titulo, detalhe = self.msg
        if self.estado == "ia":
            titulo = "Gato pensando" + "." * (1 + int(self.t * 3) % 3)
            detalhe = ("Minimax explorando as jogadas" if self.dif["modo"] == "minimax"
                       else "Procurando a saída")
        if titulo == "Cuidado!":
            cor = mistura(COR["vermelho"], COR["ouro"], 0.5 + 0.5 * math.sin(self.t * 8))
        texto(surf, self.f_media, titulo, cor, (252, 22))
        texto(surf, self.f_peq, detalhe, COR["texto_suave"], (253, 56), sombra=False)

        for nome, b in self.botoes_hud.items():
            b.desenhar(surf, self.f_texto, self.f_peq,
                       COR["ouro"] if (nome == "dica" and self.dica) else COR["painel_borda"])

        # rodapé com informações da IA
        y = ALTURA - RODAPE + 16
        if self.dif["modo"] == "minimax":
            if j.profundidade:
                info = (f"IA Minimax α-β · profundidade {j.profundidade} · {j.nos:,} nós · "
                        f"{j.tempo_busca:.2f}s").replace(",", ".")
            else:
                info = "IA Minimax α-β · aprofundamento iterativo com limite de tempo"
        elif self.dif["modo"] == "heuristica":
            info = "IA heurística · avalia rotas de fuga garantidas"
        else:
            info = "IA gulosa · segue o caminho mais curto (às vezes se distrai)"
        texto(surf, self.f_peq, info, COR["texto_suave"], (24, y))
        som = "ligado" if self.sons.ativo else "desligado"
        texto(surf, self.f_peq, f"Som: {som} (M)", COR["texto_suave"], (LARGURA - 24, y), "topright")

    def desenhar_fim(self, surf):
        j = self.jogo
        k = min(1.0, (self.t - self.fim_t) / 0.5)
        e = ease_in_out(k)
        veu = pygame.Surface((LARGURA, ALTURA), pygame.SRCALPHA)
        veu.fill((6, 4, 16, int(150 * e)))
        surf.blit(veu, (0, 0))

        w, h = 520, 300
        painel = pygame.Rect(0, 0, w, h)
        painel.center = (LARGURA // 2, ALTURA // 2 + int((1 - ease_out_back(k)) * 120))
        venceu = j.vencedor == HUMANO
        cor = COR["verde"] if venceu else COR["vermelho"]
        surf.blit(brilho(300, (*cor, int(60 * e))), (painel.centerx - 300, painel.centery - 300))
        s = pygame.Surface(painel.size, pygame.SRCALPHA)
        pygame.draw.rect(s, (*COR["painel"], int(240 * e)), s.get_rect(), border_radius=22)
        pygame.draw.rect(s, (*cor, int(255 * e)), s.get_rect(), 3, border_radius=22)
        surf.blit(s, painel)
        if k < 0.3:
            return

        titulo = "Você venceu!" if venceu else "O gato escapou!"
        texto(surf, self.f_grande, titulo, cor, (painel.centerx, painel.y + 46), "center")
        if venceu:
            l1 = f"Gato encurralado com {j.cercas} cercas."
            l2 = "Novo recorde!" if getattr(self, "recorde", False) else ""
        else:
            l1 = f"Ele fugiu depois de {j.cercas} cercas."
            l2 = ("Use Desfazer (Z) para tentar outra jogada." if self.dif["desfazer"]
                  else "Lembre-se: pense duas saídas à frente.")
        texto(surf, self.f_texto, l1, COR["texto"], (painel.centerx, painel.y + 96), "center")
        if l2:
            texto(surf, self.f_texto, l2, COR["ouro"], (painel.centerx, painel.y + 124), "center")
        st = self.stats.get(self.dif["id"], {})
        texto(surf, self.f_peq,
              f"{self.dif['nome']}: {st.get('vitorias', 0)} vitórias · {st.get('derrotas', 0)} derrotas",
              COR["texto_suave"], (painel.centerx, painel.y + 158), "center", False)

        y = painel.bottom - 80
        visiveis = [b for n, b in self.botoes_fim.items() if n != "desfazer" or self.dif["desfazer"]]
        total = len(visiveis) * 176 - 16
        x = painel.centerx - total // 2
        for b in visiveis:
            b.rect.topleft = (x, y)
            b.desenhar(surf, self.f_texto, self.f_peq, cor)
            x += 176

    def desenhar_jogo(self, surf):
        self.desenhar_fundo(surf)
        ox = oy = 0
        if self.tremor > 0:
            amp = 10 * self.tremor
            ox, oy = random.uniform(-amp, amp), random.uniform(-amp, amp)
        self.desenhar_tabuleiro(surf, ox, oy)

        j = self.jogo
        if self.estado == "ia":
            estado = "pensando"
        elif j.vencedor == HUMANO:
            estado = "triste"
        elif j.vencedor == GATO:
            estado = "feliz"
        else:
            estado = "normal"
        gx, gy = self.gato_xy[0] + ox, self.gato_xy[1] + oy
        if estado == "normal" and j.distancias_borda(j.bloqueado)[0][j.gato] <= 2:
            surf.blit(brilho(self.R * 1.4, (240, 90, 104, 70)), (gx - self.R * 1.4, gy - self.R * 1.4))
        desenhar_gato(surf, gx, gy - self.R * 0.15, self.R * 0.95, self.t, self._olhar(gx, gy),
                      self.lado, estado, self.piscando > 0 and estado == "normal")

        self.desenhar_hud(surf)
        if self.estado == "fim":
            self.desenhar_fim(surf)
        for p in self.particulas:
            p.desenhar(surf)

    # ------------------------------------------------------------- laço --
    def rodar(self):
        rodando = True
        while rodando:
            dt = min(self.relogio.tick(FPS) / 1000.0, 0.05)
            rodando = self.eventos()
            self.atualizar(dt)
            if self.cena == "menu":
                self.desenhar_menu(self.tela)
                for p in self.particulas:
                    p.desenhar(self.tela)
            else:
                self.desenhar_jogo(self.tela)
            pygame.display.flip()
        pygame.quit()


def main():
    App().rodar()
    sys.exit()


if __name__ == "__main__":
    main()
