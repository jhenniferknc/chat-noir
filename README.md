# Chat Noir com Minimax

Bem vindo(a)! Este projeto foi desenvolvido como parte da disciplina de **Inteligência Artificial** e implementa o jogo **Chat Noir** (também conhecido como "Circle the Cat"), utilizando o **algoritmo Minimax** para a tomada de decisões da inteligência artificial.

## Sobre o jogo

O Chat Noir é um jogo de tabuleiro em que:

* O jogador controla uma série de **bloqueios (cercas)** que podem ser colocados em células hexagonais.
* A inteligência artificial controla o **gato**, que tenta escapar para as bordas do tabuleiro.
* O objetivo do jogador é **impedir que o gato fuja**, bloqueando seus caminhos.
* O objetivo da IA é **encontrar a saída mais rápida**, utilizando estratégias de busca.

## Algoritmo Minimax

O **algoritmo Minimax** foi implementado para a tomada de decisões da IA:

* A cada jogada, o algoritmo simula possíveis cenários futuros, atribuindo valores de utilidade para estados do jogo.
* A função de avaliação considera:

  * Distância até a borda do tabuleiro.
  * Bloqueios próximos ao gato.
* O Minimax foi otimizado com **poda alfa-beta**, reduzindo o número de nós explorados.

### Estrutura básica do algoritmo:

1. Verifica se o estado atual é terminal (gato preso ou gato escapou).
2. Avalia o estado do tabuleiro.
3. Alterna entre os papéis de **maximizador (IA)** e **minimizador (jogador)**.
4. Retorna o movimento que maximiza a chance de vitória da IA.

## Tecnologias utilizadas

* **Python 3**
* **Pygame** → interface gráfica e desenho do tabuleiro
* **Minimax com poda alfa-beta** → decisão da IA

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

## Exemplo de uso

* O jogador clica em um **hexágono vazio** para colocar uma cerca.
* A IA calcula a melhor jogada usando o **Minimax**.
* O jogo prossegue até que o **gato escape** ou seja **preso**.

## Objetivo acadêmico

Este projeto tem como finalidade **compreender na prática a aplicação do algoritmo Minimax** em jogos de tabuleiro, além de demonstrar como a **IA pode tomar decisões estratégicas** em cenários de adversidade.

---

🖤 **Obrigada por visitar este repositório!**
