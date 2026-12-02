from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from tabela_hash import TabelaHash
from b_tree import ArvoreB
from indice_clientes import IndiceClientesHibrido
import persistencia
import rotas_globalEsim_igraph as grafo_rede
import os

app = Flask(__name__)
app.secret_key = os.getenv('SECRET_KEY', 'chave_secreta_padrao_segura')

tabela = TabelaHash()
dados_iniciais = persistencia.carregar_dados()
for p in dados_iniciais:
    tabela.inserir(p['codigo'], p)

arvore_clientes = IndiceClientesHibrido(persistencia.CAMINHO_CLIENTES, ordem=5)

def carregar_clientes_na_arvore(arvore=None):
    """Carrega os clientes a partir do arquivo JSON na Árvore B de forma idempotente."""
    alvo = arvore if arvore is not None else arvore_clientes
    if hasattr(alvo, "indexar"):
        persistencia.carregar_clientes(caminho=alvo.caminho_json)
        alvo.indexar()
    else:
        clientes = persistencia.carregar_clientes()
        alvo.carregar(clientes)
    return alvo

carregar_clientes_na_arvore(arvore_clientes)

pacotes = persistencia.carregar_pacotes()
mapa_pacotes = persistencia.obter_mapa_pacotes()

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/cadastro', methods=['GET', 'POST'])
def cadastro():
    if request.method == 'POST':
        codigo = request.form.get('codigo').strip().upper()
        dados = {
            "codigo": codigo,
            "pais": request.form.get('pais').strip(),
            "regiao": request.form.get('regiao').strip(),
            "operadora": request.form.get('operadora').strip(),
            "tecnologia": request.form.get('tecnologia').strip()
        }
        if tabela.inserir(codigo, dados):
            persistencia.salvar_dados(tabela)
            flash('País cadastrado com sucesso!', 'success')
            return redirect(url_for('paises'))
        else:
            flash('Erro: Código já cadastrado.', 'danger')
    return render_template('cadastro.html')

@app.route('/consulta', methods=['GET', 'POST'])
def consulta():
    resultado = None
    if request.method == 'POST':
        codigo = request.form.get('codigo').strip()
        resultado = tabela.buscar(codigo)
        if not resultado:
            flash('País não encontrado ou sem cobertura.', 'danger')
    return render_template('consulta.html', resultado=resultado)

@app.route('/paises')
def paises():
    lista = tabela.listar_todos()
    return render_template('paises.html', paises=lista)

@app.route('/editar/<codigo>', methods=['GET', 'POST'])
def editar(codigo):
    pais = tabela.buscar(codigo)
    if not pais:
        flash('País não encontrado.', 'danger')
        return redirect(url_for('paises'))
        
    if request.method == 'POST':
        novos_dados = {
            "pais": request.form.get('pais').strip(),
            "regiao": request.form.get('regiao').strip(),
            "operadora": request.form.get('operadora').strip(),
            "tecnologia": request.form.get('tecnologia').strip()
        }
        if tabela.alterar(codigo, novos_dados):
            persistencia.salvar_dados(tabela)
            flash('Dados atualizados com sucesso!', 'success')
        else:
            flash('Erro ao atualizar.', 'danger')
        return redirect(url_for('paises'))
        
    return render_template('editar.html', pais=pais)

@app.route('/remover/<codigo>', methods=['POST'])
def remover(codigo):
    if tabela.remover(codigo):
        persistencia.salvar_dados(tabela)
        flash('País removido com sucesso!', 'success')
    else:
        flash('Erro ao remover o país.', 'danger')
    return redirect(url_for('paises'))

def _comparar_graus_arvore_b(ordens=(2, 3, 5)):
    """Compara altura, divisões e custo de busca da Árvore B para diferentes ordens."""
    clientes = arvore_clientes.listar_ordem()
    id_amostra = clientes[len(clientes) // 2]["id"] if clientes else None
    comparacao = []

    for ordem in ordens:
        arv = ArvoreB(ordem=ordem)
        arv.carregar(clientes)
        if id_amostra is not None:
            arv.buscar(id_amostra)
        est = arv.estatisticas()
        comparacao.append({
            "ordem": ordem,
            "total_registros": est["total_registros"],
            "altura": est["altura"],
            "divisoes": est["divisoes"],
            "comparacoes_busca": est["ultima_busca"]["comparacoes"],
            "paginas_visitadas": est["ultima_busca"]["paginas_visitadas"],
        })

    return comparacao

@app.route('/mapa', methods=['GET', 'POST'])
def mapa():
    """Página do mapa da rede (Etapa 3) integrada ao grafo igraph e Tabela Hash."""
    paises_cadastrados = tabela.listar_todos()
    dados_rede, grafo = grafo_rede.exportar_dados_mapa(paises=paises_cadastrados)

    origem = (request.values.get('origem') or '').strip().upper()
    destino = (request.values.get('destino') or '').strip().upper()
    resultado_rota = None

    if origem and destino:
        if origem == destino:
            flash('Origem e destino são iguais. Escolha países diferentes.', 'warning')
        else:
            resultado_rota = grafo_rede.calcular_rota_dijkstra(grafo, origem, destino)
            if not resultado_rota['encontrada']:
                flash('Não existe rota conectando os países selecionados.', 'warning')

    return render_template(
        'mapa.html',
        paises=paises_cadastrados,
        dados_rede=dados_rede,
        origem_selecionada=origem,
        destino_selecionado=destino,
        resultado_rota=resultado_rota,
        ranking_conectividade=grafo_rede.calcular_ranking_conectividade(grafo),
    )


@app.route('/api/grafo/rota')
def api_grafo_rota():
    """Endpoint JSON para cálculo de menor caminho (Dijkstra) sem recarregar a página."""
    origem = (request.args.get('origem') or '').strip().upper()
    destino = (request.args.get('destino') or '').strip().upper()
    paises_cadastrados = tabela.listar_todos()
    _, grafo = grafo_rede.exportar_dados_mapa(paises=paises_cadastrados)
    return jsonify(grafo_rede.calcular_rota_dijkstra(grafo, origem, destino))


@app.route('/api/grafo/busca')
def api_grafo_busca():
    """Endpoint JSON para Busca em Largura (BFS) e Busca em Profundidade (DFS) com igraph."""
    algoritmo = (request.args.get('algoritmo') or 'bfs').strip().lower()
    origem = (request.args.get('origem') or '').strip().upper()
    paises_cadastrados = tabela.listar_todos()
    _, grafo = grafo_rede.exportar_dados_mapa(paises=paises_cadastrados)
    if algoritmo == 'dfs':
        return jsonify(grafo_rede.executar_dfs(grafo, origem))
    return jsonify(grafo_rede.executar_bfs(grafo, origem))


@app.route('/conexoes', methods=['GET', 'POST'])
def conexoes():
    """Página separada para gerenciamento das conexões (arestas) entre países."""
    paises_cadastrados = tabela.listar_todos()
    mapa_paises = {p['codigo']: p for p in paises_cadastrados}

    if request.method == 'POST':
        origem = (request.form.get('origem') or '').strip().upper()
        destino = (request.form.get('destino') or '').strip().upper()
        latencia_txt = (request.form.get('latencia') or '').strip()

        if not origem or not destino or not latencia_txt:
            flash('Preencha país de origem, destino e latência.', 'danger')
        elif origem == destino:
            flash('Origem e destino não podem ser o mesmo país.', 'warning')
        elif origem not in mapa_paises or destino not in mapa_paises:
            flash('Selecione apenas países cadastrados na Tabela Hash.', 'danger')
        else:
            try:
                latencia = int(latencia_txt)
                if latencia <= 0:
                    raise ValueError
            except ValueError:
                flash('A latência deve ser um número inteiro positivo (em ms).', 'danger')
            else:
                acao = persistencia.salvar_ou_atualizar_conexao(origem, destino, latencia)
                if acao == 'atualizada':
                    flash(f'Latência da conexão {origem} ↔ {destino} atualizada para {latencia} ms.', 'success')
                else:
                    flash(f'Conexão {origem} ↔ {destino} ({latencia} ms) adicionada com sucesso.', 'success')
                return redirect(url_for('conexoes'))

    lista_conexoes = persistencia.carregar_conexoes()
    conexoes_enriquecidas = []
    for c in lista_conexoes:
        cod_o = c.get('origem', '')
        cod_d = c.get('destino', '')
        conexoes_enriquecidas.append({
            'origem': cod_o,
            'destino': cod_d,
            'nome_origem': mapa_paises.get(cod_o, {}).get('pais', 'Não cadastrado'),
            'nome_destino': mapa_paises.get(cod_d, {}).get('pais', 'Não cadastrado'),
            'latencia': c.get('latencia', 0),
            'ativa': (cod_o in mapa_paises) and (cod_d in mapa_paises),
        })

    _, grafo = grafo_rede.exportar_dados_mapa(paises=paises_cadastrados, conexoes=lista_conexoes)
    rede_conexa = grafo.is_connected() if grafo.vcount() > 1 else True

    return render_template(
        'conexoes.html',
        paises=paises_cadastrados,
        conexoes=conexoes_enriquecidas,
        rede_conexa=rede_conexa,
        total_arestas_ativas=grafo.ecount(),
    )


@app.route('/conexoes/remover', methods=['POST'])
def remover_conexao():
    """Remove uma aresta entre dois países do arquivo conexoes.json."""
    origem = (request.form.get('origem') or '').strip().upper()
    destino = (request.form.get('destino') or '').strip().upper()
    if persistencia.remover_conexao_par(origem, destino):
        flash(f'Conexão {origem} ↔ {destino} removida.', 'info')
    else:
        flash('Conexão não encontrada.', 'warning')
    return redirect(url_for('conexoes'))

@app.route('/estatisticas')
def estatisticas():
    stats = tabela.obter_estatisticas()
    b_stats = arvore_clientes.estatisticas()
    comparacao_graus = _comparar_graus_arvore_b()
    b_niveis = arvore_clientes.inspecionar_niveis() if hasattr(arvore_clientes, "inspecionar_niveis") else []
    paises_cadastrados = tabela.listar_todos()
    _, grafo = grafo_rede.exportar_dados_mapa(paises=paises_cadastrados)
    ranking_conectividade = grafo_rede.calcular_ranking_conectividade(grafo)
    return render_template(
        'estatisticas.html',
        stats=stats,
        tabela=tabela.tabela,
        b_stats=b_stats,
        comparacao_graus=comparacao_graus,
        b_niveis=b_niveis,
        modo_indice=type(arvore_clientes).__name__,
        ranking_conectividade=ranking_conectividade,
    )

@app.route('/clientes')
def clientes():
    lista = arvore_clientes.listar_ordem()
    return render_template('clientes.html', clientes=lista)

STATUS_VALIDOS = ("ativo", "inativo")

def _validar_dados_cliente(form):
    """Valida nome, e-mail e status do formulário de cliente e devolve a lista de erros."""
    erros = []
    nome = form.get("nome", "").strip()
    email = form.get("email", "").strip()
    status = form.get("status", "ativo").strip().lower()

    if not nome:
        erros.append("Erro: Informe o nome do cliente.")
    if "@" not in email or "." not in email.split("@")[-1]:
        erros.append("Erro: Informe um e-mail válido.")
    if status not in STATUS_VALIDOS:
        erros.append("Erro: Status inválido.")
    return erros

@app.route('/clientes/cadastrar', methods=['GET', 'POST'])
def cadastro_cliente():
    if request.method == 'POST':
        id_raw = request.form.get('id', '').strip()
        pacote_raw = request.form.get('pacote', '').strip()

        if not id_raw.isdigit() or not (10000 <= int(id_raw) <= 99999):
            flash('Erro: O ID do cliente deve ser um número inteiro de 5 dígitos (10000 a 99999).', 'danger')
            return render_template('cadastro_cliente.html', pacotes=pacotes)

        id_cliente = int(id_raw)
        if arvore_clientes.buscar(id_cliente) is not None:
            flash('Erro: Já existe um cliente cadastrado com esse ID.', 'danger')
            return render_template('cadastro_cliente.html', pacotes=pacotes)

        if not pacote_raw.isdigit() or int(pacote_raw) not in mapa_pacotes:
            flash('Erro: Pacote selecionado é inválido.', 'danger')
            return render_template('cadastro_cliente.html', pacotes=pacotes)

        erros = _validar_dados_cliente(request.form)
        if erros:
            for erro in erros:
                flash(erro, "danger")
            return render_template("cadastro_cliente.html", pacotes=pacotes)

        novo_cliente = {
            "id": id_cliente,
            "nome": request.form.get('nome', '').strip(),
            "email": request.form.get('email', '').strip(),
            "esim": request.form.get("esim", "").strip().upper() or f"ESIM-{id_cliente:05d}",
            "pacote": int(pacote_raw),
            "status": request.form.get('status', 'ativo').strip().lower(),
        }
        arvore_clientes.inserir(id_cliente, novo_cliente)
        if not hasattr(arvore_clientes, "indexar"):
            persistencia.salvar_clientes(arvore_clientes)
        flash('Cliente cadastrado com sucesso!', 'success')
        return redirect(url_for('clientes'))

    return render_template('cadastro_cliente.html', pacotes=pacotes)

@app.route('/clientes/editar/<int:id_cliente>', methods=['GET', 'POST'])
def editar_cliente(id_cliente):
    cliente = arvore_clientes.buscar(id_cliente)
    if not cliente:
        flash('Cliente não encontrado.', 'danger')
        return redirect(url_for('clientes'))

    if request.method == 'POST':
        pacote_raw = request.form.get('pacote', '').strip()
        if not pacote_raw.isdigit() or int(pacote_raw) not in mapa_pacotes:
            flash('Erro: Pacote selecionado é inválido.', 'danger')
            return render_template('editar_cliente.html', cliente=cliente, pacotes=pacotes)

        erros = _validar_dados_cliente(request.form)
        if erros:
            for erro in erros:
                flash(erro, "danger")
            return render_template("editar_cliente.html", cliente=cliente, pacotes=pacotes)

        novos_dados = {
            "nome": request.form.get('nome', '').strip(),
            "email": request.form.get('email', '').strip(),
            "esim": request.form.get("esim", "").strip().upper() or None,
            "pacote": int(pacote_raw),
            "status": request.form.get('status', 'ativo').strip().lower(),
        }
        if arvore_clientes.alterar(id_cliente, novos_dados):
            if not hasattr(arvore_clientes, "indexar"):
                persistencia.salvar_clientes(arvore_clientes)
            flash('Dados do cliente atualizados com sucesso!', 'success')
        else:
            flash('Erro ao atualizar o cliente.', 'danger')
        return redirect(url_for('clientes'))

    return render_template('editar_cliente.html', cliente=cliente, pacotes=pacotes)

@app.route('/clientes/consultar', methods=['GET', 'POST'])
def consulta_cliente():
    cliente = None
    pacote = None
    pais = None
    rota_rede = None
    busca_metricas = None
    busca_caminho = []
    busca_offset = None

    id_raw = (
        request.form.get('id_cliente', '').strip()
        if request.method == 'POST'
        else request.args.get('id', '').strip()
    )
    codigo_origem = (
        request.form.get('codigo_origem', 'BR').strip().upper()
        if request.method == 'POST'
        else request.args.get('origem', 'BR').strip().upper()
    ) or 'BR'
    codigo_pais = request.form.get('codigo_pais', '').strip().upper() if request.method == 'POST' else ''

    if id_raw:
        if not id_raw.isdigit():
            flash('Informe um ID numérico válido para consultar o cliente.', 'danger')
        else:
            cliente = arvore_clientes.buscar(int(id_raw))
            busca_metricas = dict(arvore_clientes.ultima_busca)
            busca_caminho = list(getattr(arvore_clientes, "ultimo_caminho", []))
            if cliente and hasattr(arvore_clientes, "arvore"):
                loc = arvore_clientes.arvore.buscar(int(id_raw))
                if isinstance(loc, tuple) and len(loc) == 2:
                    busca_offset = {"inicio": loc[0], "tamanho": loc[1]}
            if not cliente:
                flash('Cliente não encontrado na Árvore B.', 'danger')
            else:
                pacote = mapa_pacotes.get(int(cliente['pacote']))
                if codigo_pais:
                    pais = tabela.buscar(codigo_pais)
                    if not pais:
                        flash('País de destino não encontrado ou sem cobertura.', 'warning')
                    else:
                        paises_cadastrados = tabela.listar_todos()
                        _, grafo = grafo_rede.exportar_dados_mapa(paises=paises_cadastrados)
                        if codigo_origem == codigo_pais:
                            pais_orig = tabela.buscar(codigo_origem)
                            nome_orig = pais_orig['pais'] if pais_orig else codigo_origem
                            rota_rede = {
                                'codigos': [codigo_origem],
                                'nomes': [nome_orig],
                                'latencia_total': 0,
                                'encontrada': True,
                            }
                        else:
                            rota_rede = grafo_rede.calcular_rota_dijkstra(grafo, codigo_origem, codigo_pais)

    return render_template(
        'consulta_cliente.html',
        cliente=cliente,
        pacote=pacote,
        pais=pais,
        codigo_origem=codigo_origem,
        rota_rede=rota_rede,
        busca_metricas=busca_metricas,
        busca_caminho=busca_caminho,
        busca_offset=busca_offset,
    )

if __name__ == '__main__':
    app.run(debug=True)