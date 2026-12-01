"""Testes automatizados da Etapa 3: Grafo (igraph), BFS, DFS, Dijkstra,
Ranking de Conectividade, Gerenciamento de Conexões e Consulta Final Integrada.
"""

from types import SimpleNamespace
import pytest

import app as app_module
import persistencia
import rotas_bahia_igraph as grafo_rede
from b_tree import ArvoreB
from tabela_hash import TabelaHash


PAISES_TESTE = [
    {"codigo": "BR", "pais": "Brasil", "regiao": "América do Sul", "operadora": "VivoSIM", "tecnologia": "5G"},
    {"codigo": "PT", "pais": "Portugal", "regiao": "Europa", "operadora": "MEO", "tecnologia": "5G"},
    {"codigo": "FR", "pais": "França", "regiao": "Europa", "operadora": "Orange", "tecnologia": "5G"},
    {"codigo": "IT", "pais": "Itália", "regiao": "Europa", "operadora": "TIM", "tecnologia": "5G"},
    {"codigo": "US", "pais": "Estados Unidos", "regiao": "América do Norte", "operadora": "T-Mobile", "tecnologia": "5G"},
]

CONEXOES_TESTE = [
    {"origem": "BR", "destino": "PT", "latencia": 110},
    {"origem": "PT", "destino": "FR", "latencia": 25},
    {"origem": "FR", "destino": "IT", "latencia": 20},
    {"origem": "BR", "destino": "US", "latencia": 120},
    {"origem": "US", "destino": "FR", "latencia": 80},
    {"origem": "BR", "destino": "IT", "latencia": 300},  # rota direta cara; ótima é BR->PT->FR->IT (155 ms)
]


def test_criar_grafo_filtra_paises_inexistentes():
    """Conexões com países fora da Tabela Hash devem ser ignoradas sem erro."""
    conexoes_com_invalido = CONEXOES_TESTE + [{"origem": "BR", "destino": "XX", "latencia": 50}]
    g = grafo_rede.criar_grafo(paises=PAISES_TESTE, conexoes=conexoes_com_invalido)

    assert g.vcount() == 5
    assert g.ecount() == 6
    assert g.is_connected() is True


def test_dijkstra_escolhe_rota_de_menor_latencia():
    """Dijkstra deve preferir BR -> PT -> FR -> IT (155 ms) em vez da aresta direta BR -> IT (300 ms)."""
    g = grafo_rede.criar_grafo(paises=PAISES_TESTE, conexoes=CONEXOES_TESTE)
    res = grafo_rede.calcular_rota_dijkstra(g, "BR", "IT")

    assert res["encontrada"] is True
    assert res["codigos"] == ["BR", "PT", "FR", "IT"]
    assert res["nomes"] == ["Brasil", "Portugal", "França", "Itália"]
    assert res["latencia_total"] == 155


def test_dijkstra_destino_inexistente_ou_igual():
    """Dijkstra retorna encontrada=False quando origem == destino ou código inválido."""
    g = grafo_rede.criar_grafo(paises=PAISES_TESTE, conexoes=CONEXOES_TESTE)

    assert grafo_rede.calcular_rota_dijkstra(g, "BR", "BR")["encontrada"] is False
    assert grafo_rede.calcular_rota_dijkstra(g, "BR", "ZZ")["encontrada"] is False


def test_bfs_retorna_ordem_e_camadas_por_saltos():
    """BFS a partir de BR deve visitar todos os 5 países e agrupar corretamente por nível de saltos."""
    g = grafo_rede.criar_grafo(paises=PAISES_TESTE, conexoes=CONEXOES_TESTE)
    res = grafo_rede.executar_bfs(g, "BR")

    assert res["encontrada"] is True
    assert res["algoritmo"] == "BFS"
    assert res["codigos"][0] == "BR"
    assert set(res["codigos"]) == {"BR", "PT", "FR", "IT", "US"}
    assert res["camadas"][0] == {"nivel": 0, "codigos": ["BR"]}
    assert set(res["camadas"][1]["codigos"]) == {"PT", "US", "IT"}
    assert len(res["arestas_arvore"]) == 4


def test_dfs_percorre_todos_os_vertices_e_gera_arvore_valida():
    """DFS a partir de BR usando grafo.dfs(vid) deve alcançar os 5 países e gerar V-1 arestas válidas."""
    g = grafo_rede.criar_grafo(paises=PAISES_TESTE, conexoes=CONEXOES_TESTE)
    res = grafo_rede.executar_dfs(g, "BR")

    assert res["encontrada"] is True
    assert res["algoritmo"] == "DFS"
    assert res["codigos"][0] == "BR"
    assert set(res["codigos"]) == {"BR", "PT", "FR", "IT", "US"}
    assert len(res["arestas_arvore"]) == 4

    # Cada aresta da árvore DFS deve existir no grafo original
    pares_grafo = {frozenset([c["origem"], c["destino"]]) for c in CONEXOES_TESTE}
    for a, b in res["arestas_arvore"]:
        assert frozenset([a, b]) in pares_grafo


def test_ranking_conectividade_ordena_por_grau_e_latencia_media():
    """Ranking deve colocar os nós com mais conexões e menor latência média no topo."""
    g = grafo_rede.criar_grafo(paises=PAISES_TESTE, conexoes=CONEXOES_TESTE)
    ranking = grafo_rede.calcular_ranking_conectividade(g)

    assert len(ranking) == 5
    # FR e BR têm grau 3; FR tem latência média menor ((135 + 25 + 20 + 80)/4 = 65.0 ms) que BR
    assert ranking[0]["codigo"] == "FR"
    assert ranking[0]["conexoes_diretas"] == 3
    assert ranking[0]["latencia_media"] == 65.0
    assert ranking[0]["posicao"] == 1
    assert ranking[0]["classificacao"] == "Hub Central"


def test_persistencia_conexoes_criar_atualizar_remover(tmp_path):
    """salvar_ou_atualizar_conexao trata o grafo como não direcionado (BR-US == US-BR)."""
    arq = str(tmp_path / "conexoes_teste.json")

    assert persistencia.salvar_ou_atualizar_conexao("BR", "US", 120, caminho=arq) == "criada"
    assert persistencia.salvar_ou_atualizar_conexao("US", "BR", 95, caminho=arq) == "atualizada"

    lista = persistencia.carregar_conexoes(caminho=arq)
    assert len(lista) == 1
    assert lista[0]["latencia"] == 95

    assert persistencia.remover_conexao_par("BR", "US", caminho=arq) is True
    assert persistencia.carregar_conexoes(caminho=arq) == []


@pytest.fixture
def ctx_etapa3(monkeypatch, tmp_path):
    """Contexto Flask isolado com Árvore B, Tabela Hash e conexoes.json temporário."""
    arvore = ArvoreB(ordem=3)
    arvore.carregar([
        {
            "id": 10100,
            "nome": "Maria Silva",
            "email": "maria@email.com",
            "esim": "ESIM-83921",
            "pacote": 102,
            "status": "ativo",
        }
    ])

    tabela = TabelaHash()
    for p in PAISES_TESTE:
        tabela.inserir(p["codigo"], p)

    arq_conexoes = str(tmp_path / "conexoes.json")
    persistencia.salvar_conexoes(list(CONEXOES_TESTE), caminho=arq_conexoes)

    monkeypatch.setattr(app_module, "arvore_clientes", arvore)
    monkeypatch.setattr(app_module, "tabela", tabela)
    monkeypatch.setattr(persistencia, "CAMINHO_CONEXOES", arq_conexoes)
    app_module.app.config["TESTING"] = True

    return SimpleNamespace(client=app_module.app.test_client(), arq_conexoes=arq_conexoes)


def test_consulta_final_integrada_arvore_hash_grafo(ctx_etapa3):
    """Consulta integrada (/clientes/consultar) une Árvore B + Tabela Hash + rota Dijkstra no Grafo."""
    resp = ctx_etapa3.client.post(
        "/clientes/consultar",
        data={"id_cliente": "10100", "codigo_origem": "BR", "codigo_pais": "IT"},
    )
    html = resp.get_data(as_text=True)

    assert resp.status_code == 200
    assert "Maria Silva" in html
    assert "Europa Plus" in html
    assert "Itália" in html
    assert "Brasil → Portugal → França → Itália" in html
    assert "155 ms" in html


def test_rotas_mapa_apis_e_ranking(ctx_etapa3):
    """Rotas /mapa, /api/grafo/rota, /api/grafo/busca e /estatisticas respondem com os dados do grafo."""
    r_mapa = ctx_etapa3.client.get("/mapa?origem=BR&destino=IT")
    assert r_mapa.status_code == 200
    html_mapa = r_mapa.get_data(as_text=True)
    assert "Ranking de Países por Conectividade da Rede" in html_mapa

    r_dij = ctx_etapa3.client.get("/api/grafo/rota?origem=BR&destino=IT").get_json()
    assert r_dij["encontrada"] is True
    assert r_dij["codigos"] == ["BR", "PT", "FR", "IT"]
    assert r_dij["latencia_total"] == 155

    r_bfs = ctx_etapa3.client.get("/api/grafo/busca?algoritmo=bfs&origem=BR").get_json()
    assert r_bfs["encontrada"] is True
    assert r_bfs["algoritmo"] == "BFS"

    r_dfs = ctx_etapa3.client.get("/api/grafo/busca?algoritmo=dfs&origem=BR").get_json()
    assert r_dfs["encontrada"] is True
    assert r_dfs["algoritmo"] == "DFS"


def test_rota_gerenciar_conexoes_adicionar_e_remover(ctx_etapa3):
    """A página /conexoes permite cadastrar, atualizar e remover conexões via POST."""
    r_get = ctx_etapa3.client.get("/conexoes")
    assert r_get.status_code == 200
    assert "Grafo Conexo" in r_get.get_data(as_text=True)

    # Adiciona nova conexão PT <-> IT (30 ms)
    r_add = ctx_etapa3.client.post(
        "/conexoes",
        data={"origem": "PT", "destino": "IT", "latencia": "30"},
        follow_redirects=True,
    )
    assert r_add.status_code == 200
    assert "adicionada com sucesso" in r_add.get_data(as_text=True)

    # Remove a conexão PT <-> IT
    r_rem = ctx_etapa3.client.post(
        "/conexoes/remover",
        data={"origem": "PT", "destino": "IT"},
        follow_redirects=True,
    )
    assert r_rem.status_code == 200
    assert "removida" in r_rem.get_data(as_text=True)
