import igraph as ig
import matplotlib.pyplot as plt

import persistencia

# ---------------------------------------------------------------------------
# DADOS
# ---------------------------------------------------------------------------

PAISES = persistencia.carregar_paises()  # carrega os países de arquivos/paises.json
CODIGOS = [p["codigo"] for p in PAISES]  # códigos ISO dos países (ex: "BR", "TU")
CONEXOES = persistencia.carregar_conexoes()  # carrega as arestas de arquivos/conexoes.json


# ---------------------------------------------------------------------------
# COORDENADAS DOS PAÍSES (latitude, longitude das capitais) PARA O MAPA WEB
# ---------------------------------------------------------------------------
COORDENADAS_PAISES = {
    "BR": (-15.79, -47.88),
    "US": ( 38.90, -77.04),
    "CA": ( 45.42, -75.70),
    "PT": ( 38.72,  -9.14),
    "ES": ( 40.42,  -3.70),
    "EE": ( 59.44,  24.75),
    "FR": ( 48.86,   2.35),
    "IT": ( 41.90,  12.50),
    "DE": ( 52.52,  13.40),
    "GB": ( 51.51,  -0.13),
    "UK": ( 51.51,  -0.13),
    "TR": ( 39.93,  32.86),
    "TU": ( 39.93,  32.86),
    "JP": ( 35.68, 139.69),
    "KH": ( 11.56, 104.92),
    "CN": ( 39.90, 116.40),
    "KR": ( 37.57, 126.98),
    "IN": ( 28.61,  77.21),
    "AR": (-34.60, -58.38),
    "CL": (-33.45, -70.67),
    "CO": (  4.71, -74.07),
    "MX": ( 19.43, -99.13),
    "AU": (-35.28, 149.13),
    "ZA": (-25.75,  28.19),
    "EG": ( 30.04,  31.24),
}

COORDENADAS_REGIAO_PADRAO = {
    "América do Sul": (-15.0, -55.0),
    "América do Norte": (40.0, -95.0),
    "América Central": (15.0, -85.0),
    "Europa": (48.0, 10.0),
    "Ásia": (30.0, 100.0),
    "África": (5.0, 20.0),
    "Oceania": (-25.0, 135.0),
}


def obter_coordenadas(codigo, regiao=""):
    """Retorna (lat, lon) de um país pelo código ISO ou posição aproximada da região."""
    codigo_upper = (codigo or "").upper()
    if codigo_upper in COORDENADAS_PAISES:
        return COORDENADAS_PAISES[codigo_upper]
    base_lat, base_lon = COORDENADAS_REGIAO_PADRAO.get(regiao, (15.0, 0.0))
    # Pequeno deslocamento determinístico pelo código para não sobrepor marcadores
    desloc = ((sum(ord(c) for c in codigo_upper) % 9) - 4) * 1.8
    return (round(base_lat + desloc, 2), round(base_lon - desloc, 2))


def criar_grafo(paises=None, conexoes=None):
    """Cria o grafo não direcionado da rede a partir da lista de países e conexões."""
    lista_paises = paises if paises is not None else persistencia.carregar_paises()
    lista_conexoes = conexoes if conexoes is not None else persistencia.carregar_conexoes()
    codigos = [p["codigo"] for p in lista_paises]

    grafo = ig.Graph(directed=False)
    grafo.add_vertices(codigos)
    grafo.vs["pais"] = [p["pais"] for p in lista_paises]
    grafo.vs["regiao"] = [p.get("regiao", "") for p in lista_paises]
    grafo.vs["operadora"] = [p.get("operadora", "") for p in lista_paises]
    grafo.vs["tecnologia"] = [p.get("tecnologia", "") for p in lista_paises]

    existentes = set(codigos)
    validas = [
        c for c in lista_conexoes
        if c["origem"] in existentes and c["destino"] in existentes
    ]
    ignoradas = len(lista_conexoes) - len(validas)
    if ignoradas:
        print(f"Aviso: {ignoradas} conexão(ões) ignorada(s) por país não cadastrado.")

    grafo.add_edges([(c["origem"], c["destino"]) for c in validas])
    grafo.es["peso"] = [c["latencia"] for c in validas]
    return grafo


def calcular_rota_dijkstra(grafo, origem, destino):
    """
    Calcula a rota de menor latência entre origem e destino usando Dijkstra no igraph.
    Retorna um dicionário com {codigos, nomes, latencia_total, encontrada}.
    """
    existentes = set(grafo.vs["name"]) if grafo.vcount() else set()
    if origem not in existentes or destino not in existentes or origem == destino:
        return {"codigos": [], "nomes": [], "latencia_total": None, "encontrada": False}

    caminho = grafo.get_shortest_paths(
        origem, to=destino, weights="peso", output="vpath", algorithm="dijkstra"
    )[0]
    if not caminho:
        return {"codigos": [], "nomes": [], "latencia_total": None, "encontrada": False}

    latencia = grafo.distances(
        source=origem, target=destino, weights="peso", algorithm="dijkstra"
    )[0][0]
    if latencia == float("inf"):
        return {"codigos": [], "nomes": [], "latencia_total": None, "encontrada": False}

    return {
        "codigos": [grafo.vs[i]["name"] for i in caminho],
        "nomes": [grafo.vs[i]["pais"] for i in caminho],
        "latencia_total": int(latencia) if float(latencia).is_integer() else round(latencia, 2),
        "encontrada": True,
    }


def executar_bfs(grafo, origem):
    """
    Executa a Busca em Largura (Breadth-First Search — BFS) com grafo.bfs(vid) do igraph.
    Retorna a ordem de visitação, camadas (distância em saltos) e arestas da árvore BFS.
    """
    existentes = set(grafo.vs["name"]) if grafo.vcount() else set()
    if origem not in existentes:
        return {"algoritmo": "BFS", "origem": origem, "codigos": [], "nomes": [], "camadas": [], "arestas_arvore": [], "encontrada": False}

    vid = grafo.vs.find(name=origem).index
    ordem_indices, inicio_camadas, pais = grafo.bfs(vid)

    # Filtra índices válidos (em grafos desconexos o igraph pode preencher com -1 ou parar antes)
    visitados = [i for i in ordem_indices if i >= 0]

    # Agrupa os países por camada (nível de saltos a partir da origem)
    camadas = []
    for nivel in range(len(inicio_camadas) - 1):
        fatia = ordem_indices[inicio_camadas[nivel]:inicio_camadas[nivel + 1]]
        cods_nivel = [grafo.vs[i]["name"] for i in fatia if i >= 0]
        if cods_nivel:
            camadas.append({"nivel": nivel, "codigos": cods_nivel})

    # Arestas que formam a árvore de busca em largura (pai -> filho)
    arestas_arvore = []
    for filho_idx in visitados:
        pai_idx = pais[filho_idx]
        if pai_idx >= 0 and filho_idx != vid:
            arestas_arvore.append([grafo.vs[pai_idx]["name"], grafo.vs[filho_idx]["name"]])

    return {
        "algoritmo": "BFS",
        "origem": origem,
        "codigos": [grafo.vs[i]["name"] for i in visitados],
        "nomes": [grafo.vs[i]["pais"] for i in visitados],
        "camadas": camadas,
        "arestas_arvore": arestas_arvore,
        "total_alcancados": len(visitados),
        "total_vertices": grafo.vcount(),
        "encontrada": True,
    }


def executar_dfs(grafo, origem):
    """
    Executa a Busca em Profundidade (Depth-First Search — DFS) com grafo.dfs(vid) do igraph.
    Retorna a ordem de visitação em profundidade e as arestas da árvore DFS.
    """
    existentes = set(grafo.vs["name"]) if grafo.vcount() else set()
    if origem not in existentes:
        return {"algoritmo": "DFS", "origem": origem, "codigos": [], "nomes": [], "arestas_arvore": [], "encontrada": False}

    # Nota: grafo.dfs() no python-igraph exige o índice inteiro do vértice (vid)
    # e retorna (ordem_indices, pais_na_MESMA_ordem_de_visita) — diferente do bfs(),
    # cujo vetor `pais` é indexado pelo ID do vértice!
    vid = grafo.vs.find(name=origem).index
    ordem_indices, pais = grafo.dfs(vid)

    visitados = []
    arestas_arvore = []
    for pos, filho_idx in enumerate(ordem_indices):
        if filho_idx < 0:
            continue
        visitados.append(filho_idx)
        pai_idx = pais[pos]
        if pai_idx >= 0 and filho_idx != vid:
            arestas_arvore.append([grafo.vs[pai_idx]["name"], grafo.vs[filho_idx]["name"]])

    return {
        "algoritmo": "DFS",
        "origem": origem,
        "codigos": [grafo.vs[i]["name"] for i in visitados],
        "nomes": [grafo.vs[i]["pais"] for i in visitados],
        "arestas_arvore": arestas_arvore,
        "total_alcancados": len(visitados),
        "total_vertices": grafo.vcount(),
        "encontrada": True,
    }


def calcular_ranking_conectividade(grafo):
    """
    Diferencial da Equipe — Ranking de Países por Conectividade da Rede.
    Avalia cada país por:
      1. Número de conexões diretas (grau do vértice — grafo.degree())
      2. Latência média até os demais países alcançáveis, calculada com Dijkstra
         (grafo.distances(weights='peso', algorithm='dijkstra'))
    Ordena pelos mais bem conectados (maior nº de conexões diretas e menor latência média).
    """
    n = grafo.vcount()
    if n == 0:
        return []

    graus = grafo.degree()
    matriz_distancias = grafo.distances(weights="peso", algorithm="dijkstra")

    ranking = []
    for idx, v in enumerate(grafo.vs):
        distancias_validas = [
            d for j, d in enumerate(matriz_distancias[idx])
            if j != idx and d < float("inf")
        ]
        if distancias_validas:
            latencia_media = round(sum(distancias_validas) / len(distancias_validas), 1)
            latencia_maxima = round(max(distancias_validas), 1)
        else:
            latencia_media = None
            latencia_maxima = None

        ranking.append({
            "codigo": v["name"],
            "pais": v["pais"],
            "regiao": v["regiao"] if "regiao" in v.attributes() else "",
            "conexoes_diretas": graus[idx],
            "alcancaveis": len(distancias_validas),
            "total_outros": max(0, n - 1),
            "latencia_media": latencia_media,
            "latencia_maxima": latencia_maxima,
        })

    # Ordenação: mais conexões diretas (desc), menor latência média (asc), mais alcançáveis (desc), código (asc)
    ranking.sort(
        key=lambda item: (
            -item["conexoes_diretas"],
            item["latencia_media"] if item["latencia_media"] is not None else float("inf"),
            -item["alcancaveis"],
            item["codigo"],
        )
    )

    total = len(ranking)
    for pos, item in enumerate(ranking, start=1):
        item["posicao"] = pos
        if item["conexoes_diretas"] == 0 or item["latencia_media"] is None:
            item["classificacao"] = "Isolado"
        elif pos == 1 or (pos <= max(2, total // 3) and item["conexoes_diretas"] >= 3):
            item["classificacao"] = "Hub Central"
        elif pos > total - max(2, total // 3):
            item["classificacao"] = "Periférico"
        else:
            item["classificacao"] = "Intermediário"

    return ranking


def exportar_dados_mapa(paises=None, conexoes=None):
    """
    Monta o dicionário {vertices, arestas} no formato esperado por static/js/mapa.js,
    usando o grafo igraph como fonte de verdade.
    """
    grafo = criar_grafo(paises=paises, conexoes=conexoes)
    vertices = []
    for v in grafo.vs:
        lat, lon = obter_coordenadas(v["name"], v["regiao"])
        vertices.append({
            "codigo": v["name"],
            "nome": v["pais"],
            "regiao": v["regiao"],
            "operadora": v["operadora"],
            "tecnologia": v["tecnologia"],
            "lat": lat,
            "lon": lon,
        })

    arestas = [
        {
            "origem": grafo.vs[e.source]["name"],
            "destino": grafo.vs[e.target]["name"],
            "latencia": e["peso"],
        }
        for e in grafo.es
    ]
    return {"vertices": vertices, "arestas": arestas}, grafo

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
        print("2 - Busca em Largura (BFS - igraph)")
        print("3 - Busca em Profundidade (DFS - igraph)")
        print("4 - Ranking de Conectividade da Rede (Diferencial)")
        print("5 - Visualizar rede completa")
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
            origem = escolher_pais(PAISES, "PAÍS DE ORIGEM PARA BFS")
            res = executar_bfs(grafo, origem)
            print("\n" + "=" * 50)
            print(f"BUSCA EM LARGURA (BFS) A PARTIR DE {origem}")
            print("=" * 50)
            print("Ordem de visita:", " → ".join(res["codigos"]))
            for c in res["camadas"]:
                print(f"  Nível {c['nivel']} ({c['nivel']} salto(s)): {', '.join(c['codigos'])}")
        elif opcao == "3":
            origem = escolher_pais(PAISES, "PAÍS DE ORIGEM PARA DFS")
            res = executar_dfs(grafo, origem)
            print("\n" + "=" * 50)
            print(f"BUSCA EM PROFUNDIDADE (DFS) A PARTIR DE {origem}")
            print("=" * 50)
            print("Ordem de visita:", " → ".join(res["codigos"]))
        elif opcao == "4":
            ranking = calcular_ranking_conectividade(grafo)
            print("\n" + "=" * 65)
            print("RANKING DE PAÍSES POR CONECTIVIDADE DA REDE")
            print("=" * 65)
            for item in ranking:
                med = f"{item['latencia_media']} ms" if item["latencia_media"] is not None else "∞"
                print(
                    f"{item['posicao']:2d}º - {item['codigo']} ({item['pais']:<15}) | "
                    f"Conexões: {item['conexoes_diretas']} | Latência média: {med:<8} | {item['classificacao']}"
                )
        elif opcao == "5":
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
