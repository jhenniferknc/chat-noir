# Chat Noir com Minimax

Bem vindo(a)! Este projeto foi desenvolvido como parte da disciplina de **Inteligência Artificial** e implementa o jogo **Chat Noir** (também conhecido como "Circle the Cat"), utilizando o **algoritmo Minimax** para a tomada de decisões da inteligência artificial.

## Sobre o jogo

O Chat Noir é um jogo de tabuleiro em que:

* O jogador controla uma série de **bloqueios (cercas)** que podem ser colocados em células hexagonais.
* A inteligência artificial controla o **gato**, que tenta escapar para as bordas do tabuleiro.
* O objetivo do jogador é **impedir que o gato fuja**, bloqueando seus caminhos.
* O objetivo da IA é **encontrar a saída mais rápida**, utilizando estratégias de busca.

## Algoritmo Minimax

O **algoritmo Minimax** com **poda alfa-beta** é usado para a tomada de decisões do gato:

* **Maximizador:** o gato, que escolhe entre as até 6 casas vizinhas.
* **Minimizador:** o jogador. Como testar as 121 casas seria caro demais, o Minimax considera só os *gargalos*: casas por onde passa a maior parte dos caminhos mínimos do gato até a borda, além das vizinhas do gato.
* **Aprofundamento iterativo:** a busca roda com profundidade 2, 4, 6... até acabar o tempo de pensamento, e usa o resultado da última profundidade completa.

### Função de avaliação

* **Distância até a borda** calculada por BFS, respeitando as cercas (e não em linha reta).
* **Distância de fuga garantida:** `fuga(c) = 1 + segundo menor fuga(vizinho)`. Como o jogador fecha uma saída por rodada, o gato precisa de **duas** boas opções; se esse valor é finito, o gato escapa mesmo que o jogador sempre bloqueie a melhor saída.
* Número de vizinhos livres e de saídas que reduzem a distância.

### Estrutura básica do algoritmo

1. Verifica se o estado é terminal (gato na borda ou gato sem caminho até a borda).
2. Avalia o estado do tabuleiro.
3. Alterna entre os papéis de **maximizador (gato)** e **minimizador (jogador)**.
4. Retorna o movimento que maximiza a chance de fuga do gato.

## Níveis de dificuldade

| Nível   | Cercas iniciais | IA do gato |
|---------|-----------------|------------|
| Fácil   | 14–18 | Segue o caminho mais curto, mas às vezes se distrai |
| Médio   | 10–13 | Heurística de fuga garantida (1 jogada à frente) |
| Difícil | 8–10  | Minimax α-β, até 4 plies, 1,2 s para pensar |
| Insano  | 6–8   | Minimax α-β, até 6 plies, 2,5 s para pensar |

## Interface

* Tela inicial com escolha de dificuldade e estatísticas (vitórias, derrotas e recorde de menos cercas), salvas em `~/.chat_noir_stats.json`.
* Gato animado: pula entre as casas, balança o rabo, pisca, segue o mouse com os olhos e mostra um balão enquanto "pensa".
* Cercas com animação de entrada, partículas, prévia ao passar o mouse, confetes na vitória e tremor de tela na derrota.
* Efeitos sonoros gerados pelo próprio código, sem arquivos externos.
* O rodapé mostra os dados da busca: profundidade atingida, nós visitados e tempo.

## Tecnologias utilizadas

* **Python 3**
* **Pygame** → interface gráfica e desenho do tabuleiro
* **Minimax com poda alfa-beta** e aprofundamento iterativo → decisão da IA

## Como executar

1. Clone este repositório:

   ```bash
   git clone https://github.com/jhenniferknc/chat-noir.git
   cd chat-noir
   ```
2. Instale as dependências:

   ```bash
   pip install -r requirements.txt
   ```
3. Execute o jogo:

   ```bash
   python ChatNoir.py
   ```

## Controles

| Ação | Comando |
|------|---------|
| Colocar cerca | Clique em um hexágono vazio |
| Mostrar a rota de fuga e as casas vizinhas do gato (dica) | `H` |
| Desfazer jogada (só Fácil e Médio) | `Z` |
| Reiniciar partida | `R` |
| Ligar/desligar som | `M` |
| Escolher dificuldade no menu | `1` a `4` |
| Voltar ao menu / sair | `Esc` |

O jogo termina quando o **gato alcança a borda** (as casas azuis), e aí ele foge, ou quando fica **encurralado**, sem nenhum caminho até a borda.

## Objetivo acadêmico

Este projeto tem como finalidade **compreender na prática a aplicação do algoritmo Minimax** em jogos de tabuleiro, além de demonstrar como a **IA pode tomar decisões estratégicas** em cenários de adversidade.

---

🖤 **Obrigada por visitar este repositório!**
