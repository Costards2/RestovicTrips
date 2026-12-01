import igraph as ig
import matplotlib.pyplot as plt

import persistencia

# ---------------------------------------------------------------------------
# DADOS
# ---------------------------------------------------------------------------

PAISES = persistencia.carregar_paises()  # carrega os países de arquivos/paises.json
CODIGOS = [p["codigo"] for p in PAISES]  # códigos ISO dos países (ex: "BR", "TU")
CONEXOES = persistencia.carregar_conexoes()  # carrega as arestas de arquivos/conexoes.json


def criar_grafo():
    grafo = ig.Graph(directed=False)
    grafo.add_vertices(CODIGOS)
    grafo.vs["pais"] = [p["pais"] for p in PAISES]
    grafo.vs["regiao"] = [p["regiao"] for p in PAISES]

    existentes = set(CODIGOS)
    validas = [
        c for c in CONEXOES
        if c["origem"] in existentes and c["destino"] in existentes
    ]
    ignoradas = len(CONEXOES) - len(validas)
    if ignoradas:
        print(f"Aviso: {ignoradas} conexão(ões) ignorada(s) por país não cadastrado.")

    grafo.add_edges([(c["origem"], c["destino"]) for c in validas])
    grafo.es["peso"] = [c["latencia"] for c in validas]
    return grafo

# ---------------------------------------------------------------------------
# PALETA R-MOBILE (mesmas variáveis CSS de static/css/rmobile.css)
# ---------------------------------------------------------------------------
COR_FUNDO = "#f8f6ff"        # --bs-secondary-bg (lavanda suave)
COR_PRIMARIA = "#5e03fc"     # --rm-brand-600 (roxo principal da rota)
COR_BORDA = "#5002d6"        # --rm-brand-700
COR_VERTICE = "#ece5ff"      # --rm-brand-100 (interior de vértice padrão)
COR_TEXTO_ESCURO = "#22015c" # --rm-brand-950
COR_ARESTA = "#cbd5e1"       # cinza claro discreto para conexões fora da rota
COR_LABEL_ARESTA = "#131415" # --bs-secondary


def desenhar_grafo(grafo, layout, caminho=None, titulo="Rede R-Mobile"):
    caminho = caminho or []
    vertices_rota = set(caminho)
    arestas_rota = {
        grafo.get_eid(caminho[i], caminho[i + 1])
        for i in range(len(caminho) - 1)
    }

    cores_arestas = [
        COR_PRIMARIA if i in arestas_rota else COR_ARESTA
        for i in range(grafo.ecount())
    ]
    larguras = [
        2.0 if i in arestas_rota else 1.0
        for i in range(grafo.ecount())
    ]
    cores_vertices = [
        COR_PRIMARIA if i in vertices_rota else COR_VERTICE
        for i in range(grafo.vcount())
    ]
    cores_borda_vertices = [
        COR_TEXTO_ESCURO if i in vertices_rota else COR_PRIMARIA
        for i in range(grafo.vcount())
    ]
    mapa_cor_texto = {
        grafo.vs[i]["name"]: ("#ffffff" if i in vertices_rota else COR_TEXTO_ESCURO)
        for i in range(grafo.vcount())
    }

    fig, ax = plt.subplots(figsize=(13, 8), facecolor=COR_FUNDO)
    ax.set_facecolor(COR_FUNDO)

    ig.plot(
        grafo,
        target=ax,
        layout=layout,
        vertex_label=grafo.vs["name"],
        vertex_label_dist=0,
        vertex_label_color=COR_TEXTO_ESCURO,
        vertex_label_size=11,
        vertex_size=55,
        vertex_color=cores_vertices,
        vertex_frame_color=cores_borda_vertices,
        vertex_frame_width=2.0,
        edge_color=cores_arestas,
        edge_width=larguras,
        edge_label=[f"{p} ms" for p in grafo.es["peso"]],
        edge_label_size=8.5,
        edge_label_color=COR_LABEL_ARESTA,
    )

    from matplotlib.text import Text
    for txt in ax.findobj(Text):
        conteudo = txt.get_text()
        if conteudo in mapa_cor_texto:
            txt.set_fontweight("bold")
            txt.set_color(mapa_cor_texto[conteudo])
            txt.set_ha("center")
            txt.set_va("center")
        elif conteudo.endswith(" ms"):
            txt.set_bbox({
                "boxstyle": "round,pad=0.25",
                "facecolor": COR_FUNDO,
                "edgecolor": "none",
                "alpha": 0.85,
            })
    ax.axis("off")
    ax.set_title(titulo, fontsize=15, fontweight="bold", color=COR_TEXTO_ESCURO, pad=16)
    plt.tight_layout()
    plt.show()
    plt.close(fig)


# ---------------------------------------------------------------------------
# MENU
# ---------------------------------------------------------------------------

def escolher_pais(paises, mensagem):
    """Mostra os países numerados e devolve o CÓDIGO escolhido."""
    while True:
        print(f"\n{mensagem}")
        # CORREÇÃO 5: antes imprimia o dicionário inteiro; agora "BR - Brasil".
        for numero, p in enumerate(paises, start=1):
            print(f"{numero:2d} - {p['codigo']} - {p['pais']}")

        entrada = input("\nDigite o número do país: ").strip()
        if not entrada.isdigit():
            print("Digite um número válido.")
            continue

        numero = int(entrada)
        if 1 <= numero <= len(paises):
            return paises[numero - 1]["codigo"]
        print("Opção inválida. Tente novamente.")


def calcular_menor_caminho(grafo, layout, origem, destino):
    caminho = grafo.get_shortest_paths(
        origem, to=destino, weights="peso", output="vpath", algorithm="dijkstra",
    )[0]

    if not caminho:
        print("\nNão existe rota entre os países escolhidos.")
        return

    latencia = grafo.distances(
        source=origem, target=destino, weights="peso", algorithm="dijkstra",
    )[0][0]

    nomes = [grafo.vs[i]["pais"] for i in caminho]
    print("\n" + "=" * 50)
    print("ROTA DE MENOR LATÊNCIA")
    print("=" * 50)
    print("Origem:", origem)
    print("Destino:", destino)
    print("Rota:", " → ".join(nomes))
    print(f"Latência total: {latencia:g} ms (valores didáticos)")

    desenhar_grafo(grafo, layout, caminho=caminho, titulo=f"Menor latência: {origem} → {destino}")


def menu_principal():
    grafo = criar_grafo()
    layout = grafo.layout("fr")

    while True:
        print("\n" + "=" * 50)
        print("REDE INTERNACIONAL R-MOBILE")
        print("=" * 50)
        print("1 - Consultar rota de menor latência (Dijkstra)")
        print("2 - Visualizar rede completa")
        print("0 - Sair")

        opcao = input("\nEscolha uma opção: ").strip()

        if opcao == "1":
            origem = escolher_pais(PAISES, "PAÍS DE ORIGEM")
            destino = escolher_pais(PAISES, "PAÍS DE DESTINO")
            if origem == destino:
                print("\nOrigem e destino são iguais. Escolha países diferentes.")
                continue
            calcular_menor_caminho(grafo, layout, origem, destino)
        elif opcao == "2":
            desenhar_grafo(grafo, layout)
        elif opcao == "0":
            print("\nPrograma encerrado.")
            break
        else:
            print("\nOpção inválida. Tente novamente.")


if __name__ == "__main__":
    try:
        menu_principal()
    except (KeyboardInterrupt, EOFError):
        print("\nPrograma encerrado.")
