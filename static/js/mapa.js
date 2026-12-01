/**
 * mapa.js — Mapa interativo da rede R-Mobile (Etapa 3 · integrado ao grafo)
 * =========================================================================
 *
 * O QUE ESTE ARQUIVO FAZ
 *   Desenha o grafo da rede sobre um mapa-múndi usando Leaflet:
 *     - Vértice (país)   -> marcador circular na coordenada do país
 *     - Aresta (conexão) -> linha entre dois países, com a latência (ms)
 *     - Rota (Dijkstra)  -> arestas e vértices destacados na cor da marca
 *
 * INTEGRAÇÃO COM O BACKEND (Flask + python-igraph)
 *   1. O template templates/mapa.html injeta `window.DADOS_REDE` (gerado por
 *      `rotas_bahia_igraph.exportar_dados_mapa` a partir da Tabela Hash e de
 *      `arquivos/conexoes.json`) e `window.ROTA_INICIAL`.
 *   2. Ao escolher origem/destino no formulário lateral (ou clicar em dois
 *      países no mapa), este script consulta `/api/grafo/rota?origem=..&destino=..`,
 *      que executa o algoritmo de Dijkstra no igraph e devolve o menor caminho.
 */

// ---------------------------------------------------------------------------
// 1. CONFIGURAÇÃO VISUAL (cores da marca R-Mobile — ver static/css/rmobile.css)
// ---------------------------------------------------------------------------
const CORES = {
    marca: "#5e03fc",       // --rm-brand-600
    marcaClara: "#a473ff",  // --rm-brand-400
    aresta: "#94a3b8",      // cinza neutro para conexões fora da rota
};

// Mapas base (tiles) da Esri "Canvas": cinza neutro, um para cada tema do site (sem API key).
const TILES = {
    light: "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
    dark:  "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}",
};
const ATRIBUICAO = 'Tiles &copy; <a href="https://www.esri.com/">Esri</a> &mdash; Esri, HERE, Garmin, &copy; OpenStreetMap';

// ---------------------------------------------------------------------------
// 2. ESTADO DO MAPA
// ---------------------------------------------------------------------------
let mapa;                    // instância do Leaflet
let camadaBase;              // tile layer atual (claro/escuro)
const marcadores = {};       // codigo -> L.circleMarker
const verticesPorCodigo = {}; // codigo -> objeto do vértice
const linhas = [];           // { aresta, linha: L.polyline }

// ---------------------------------------------------------------------------
// 3. FUNÇÕES DE DESENHO
// ---------------------------------------------------------------------------

/** Retorna "light" ou "dark" de acordo com o tema atual do Bootstrap. */
function temaAtual() {
    return document.documentElement.getAttribute("data-bs-theme") === "dark" ? "dark" : "light";
}

/** Troca o mapa base para combinar com o tema do site. */
function aplicarTema() {
    if (camadaBase) mapa.removeLayer(camadaBase);
    camadaBase = L.tileLayer(TILES[temaAtual()], {
        attribution: ATRIBUICAO,
        maxZoom: 8,
    }).addTo(mapa);
}

/** Desenha cada aresta como uma linha entre as coordenadas dos dois países. */
function desenharArestas(dados) {
    for (const v of dados.vertices) {
        verticesPorCodigo[v.codigo] = v;
    }

    for (const aresta of dados.arestas) {
        const a = verticesPorCodigo[aresta.origem];
        const b = verticesPorCodigo[aresta.destino];
        if (!a || !b) continue;

        const linha = L.polyline([[a.lat, a.lon], [b.lat, b.lon]], estiloAresta(false))
            .bindTooltip(`${a.codigo} ↔ ${b.codigo} · <strong>${aresta.latencia} ms</strong>`, { sticky: true })
            .addTo(mapa);

        linhas.push({ aresta, linha });
    }
}

/** Desenha cada vértice como um marcador circular com popup e clique para seleção. */
function desenharVertices(dados) {
    for (const v of dados.vertices) {
        const detalhes = [
            `<strong>${v.nome}</strong> <span class="badge bg-primary-subtle text-primary-emphasis font-monospace">${v.codigo}</span>`,
            v.regiao ? `<div class="small text-secondary">${v.regiao}</div>` : "",
            v.operadora ? `<div class="small mt-1">Operadora: <strong>${v.operadora}</strong> (${v.tecnologia || "5G"})</div>` : "",
        ].join("");

        const marcador = L.circleMarker([v.lat, v.lon], estiloVertice(false))
            .bindTooltip(v.codigo, { permanent: true, direction: "top", className: "mapa-rotulo", offset: [0, -6] })
            .bindPopup(detalhes)
            .addTo(mapa);

        marcador.on("click", () => selecionarPaisNoMapa(v.codigo));
        marcadores[v.codigo] = marcador;
    }
}

/** Permite clicar em dois países no mapa para preencher origem e destino automaticamente. */
function selecionarPaisNoMapa(codigo) {
    const selOrigem = document.getElementById("selectOrigem");
    const selDestino = document.getElementById("selectDestino");
    if (!selOrigem || !selDestino) return;

    if (!selOrigem.value || (selOrigem.value && selDestino.value)) {
        selOrigem.value = codigo;
        selDestino.value = "";
    } else if (selOrigem.value !== codigo) {
        selDestino.value = codigo;
        consultarRotaBackend(selOrigem.value, selDestino.value);
    }
}

/** Estilo de uma linha: destacada (na rota) ou normal. */
function estiloAresta(naRota) {
    return naRota
        ? { color: CORES.marca, weight: 4.5, opacity: 0.95, dashArray: null }
        : { color: CORES.aresta, weight: 1.8, opacity: 0.7, dashArray: "6 6" };
}

/** Estilo de um marcador: destacado (na rota) ou normal. */
function estiloVertice(naRota) {
    return {
        radius: naRota ? 9 : 7,
        color: CORES.marca,
        weight: 2,
        fillColor: naRota ? CORES.marca : "#ffffff",
        fillOpacity: 1,
    };
}

/**
 * Destaca uma rota no mapa.
 * @param {string[]} rota  Lista de códigos em ordem, ex.: ["BR", "FR", "IT"].
 * @param {number|null} latenciaServidor  Latência calculada pelo Dijkstra no Python.
 */
function destacarRota(rota, latenciaServidor = null) {
    const chave = (x, y) => [x, y].sort().join("-");
    const paresDaRota = new Set();
    for (let i = 0; i < rota.length - 1; i++) {
        paresDaRota.add(chave(rota[i], rota[i + 1]));
    }

    let latenciaSomada = 0;
    for (const { aresta, linha } of linhas) {
        const naRota = paresDaRota.has(chave(aresta.origem, aresta.destino));
        linha.setStyle(estiloAresta(naRota));
        if (naRota) {
            linha.bringToFront();
            latenciaSomada += aresta.latencia;
        }
    }

    const verticesDaRota = new Set(rota);
    for (const [codigo, marcador] of Object.entries(marcadores)) {
        marcador.setStyle(estiloVertice(verticesDaRota.has(codigo)));
        marcador.bringToFront();
    }

    const latenciaFinal = latenciaServidor !== null ? latenciaServidor : latenciaSomada;
    atualizarPainelRota(rota, latenciaFinal);
}

/** Remove qualquer destaque e limpa os selects. */
function limparRota() {
    const selOrigem = document.getElementById("selectOrigem");
    const selDestino = document.getElementById("selectDestino");
    if (selOrigem) selOrigem.value = "";
    if (selDestino) selDestino.value = "";
    destacarRota([]);
}

/** Atualiza o card lateral com a rota e a latência total. */
function atualizarPainelRota(rota, latenciaTotal, mensagemErro = null) {
    const painel = document.getElementById("painelRota");
    if (mensagemErro) {
        painel.innerHTML = `<span class="text-danger small fw-semibold">${mensagemErro}</span>`;
        return;
    }
    if (!rota.length) {
        painel.innerHTML = '<span class="text-secondary small">Selecione origem e destino (ou clique em dois países no mapa).</span>';
        return;
    }
    const passos = rota
        .map((c) => {
            const nome = verticesPorCodigo[c]?.nome || c;
            return `<span class="badge bg-primary-subtle text-primary-emphasis font-monospace" title="${nome}">${c}</span>`;
        })
        .join(' <span class="hash-arrow">➔</span> ');
    const nomes = rota.map((c) => verticesPorCodigo[c]?.nome || c).join(" → ");
    painel.innerHTML = `
        <div class="mb-1">${passos}</div>
        <div class="text-secondary small mb-2">${nomes}</div>
        <div class="text-secondary small">Latência total (Dijkstra)</div>
        <div class="fs-4 fw-bold text-primary">${latenciaTotal} ms</div>`;
}

/** Consulta o endpoint /api/grafo/rota (Dijkstra no igraph) sem recarregar a página. */
async function consultarRotaBackend(origem, destino) {
    if (!origem || !destino) return;
    if (origem === destino) {
        destacarRota([]);
        atualizarPainelRota([], 0, "Origem e destino são iguais. Escolha países diferentes.");
        return;
    }
    try {
        const resp = await fetch(`/api/grafo/rota?origem=${encodeURIComponent(origem)}&destino=${encodeURIComponent(destino)}`);
        const resultado = await resp.json();
        if (resultado.encontrada) {
            destacarRota(resultado.codigos, resultado.latencia_total);
        } else {
            destacarRota([]);
            atualizarPainelRota([], 0, "Não existe rota conectando os países selecionados.");
        }
    } catch (e) {
        atualizarPainelRota([], 0, "Erro ao consultar rota no servidor.");
    }
}

/**
 * Executa BFS (grafo.bfs) ou DFS (grafo.dfs) no backend a partir do país de origem,
 * destaca a árvore de busca gerada no mapa e exibe a ordem de visitação no painel.
 */
async function consultarBuscaBackend(algoritmo) {
    const origem = document.getElementById("selectOrigem")?.value;
    if (!origem) {
        atualizarPainelRota([], 0, `Selecione o País de origem para executar ${algoritmo.toUpperCase()}.`);
        return;
    }
    try {
        const resp = await fetch(`/api/grafo/busca?algoritmo=${encodeURIComponent(algoritmo)}&origem=${encodeURIComponent(origem)}`);
        const res = await resp.json();
        if (!res.encontrada) {
            atualizarPainelRota([], 0, "País de origem não encontrado no grafo.");
            return;
        }
        destacarArvoreBusca(res);
    } catch (e) {
        atualizarPainelRota([], 0, `Erro ao executar ${algoritmo.toUpperCase()} no servidor.`);
    }
}

/** Destaca no mapa as arestas da árvore gerada por BFS/DFS e mostra a ordem de visita. */
function destacarArvoreBusca(res) {
    const chave = (x, y) => [x, y].sort().join("-");
    const arestasArvore = new Set((res.arestas_arvore || []).map(([a, b]) => chave(a, b)));

    for (const { aresta, linha } of linhas) {
        const naArvore = arestasArvore.has(chave(aresta.origem, aresta.destino));
        linha.setStyle(estiloAresta(naArvore));
        if (naArvore) linha.bringToFront();
    }

    const visitados = new Set(res.codigos || []);
    for (const [codigo, marcador] of Object.entries(marcadores)) {
        marcador.setStyle(estiloVertice(visitados.has(codigo)));
        marcador.bringToFront();
    }

    const painel = document.getElementById("painelRota");
    const passos = (res.codigos || [])
        .map((c, idx) => `<span class="badge bg-primary-subtle text-primary-emphasis font-monospace" title="${idx + 1}º visitado">${c}</span>`)
        .join(' <span class="hash-arrow">➔</span> ');

    let camadasHtml = "";
    if (Array.isArray(res.camadas) && res.camadas.length) {
        camadasHtml = `<div class="mt-2 pt-2 border-top small text-secondary">` +
            res.camadas.map((c) => `<div><strong>Nível ${c.nivel}:</strong> ${c.codigos.join(", ")}</div>`).join("") +
            `</div>`;
    }

    painel.innerHTML = `
        <div class="small fw-bold text-primary mb-1">${res.algoritmo} a partir de ${res.origem} (${res.total_alcancados}/${res.total_vertices} países)</div>
        <div class="mb-1">${passos}</div>
        ${camadasHtml}`;
}

// ---------------------------------------------------------------------------
// 4. INICIALIZAÇÃO
// ---------------------------------------------------------------------------
function iniciarMapa() {
    const dados = window.DADOS_REDE || { vertices: [], arestas: [] };

    mapa = L.map("mapaRede", { worldCopyJump: true, minZoom: 2 }).setView([25, 0], 2);
    aplicarTema();
    desenharArestas(dados);
    desenharVertices(dados);

    // Números do painel lateral
    document.getElementById("totalPaises").textContent = dados.vertices.length;
    document.getElementById("totalConexoes").textContent = dados.arestas.length;

    // Formulário de Dijkstra via fetch (com fallback normal de GET se JS falhar)
    const form = document.getElementById("formRotaGrafo");
    form?.addEventListener("submit", (ev) => {
        ev.preventDefault();
        const origem = document.getElementById("selectOrigem").value;
        const destino = document.getElementById("selectDestino").value;
        consultarRotaBackend(origem, destino);
    });

    document.getElementById("btnExecutarBFS")?.addEventListener("click", () => consultarBuscaBackend("bfs"));
    document.getElementById("btnExecutarDFS")?.addEventListener("click", () => consultarBuscaBackend("dfs"));
    document.getElementById("btnLimpar")?.addEventListener("click", limparRota);

    // Se a página já veio com uma rota calculada via GET (?origem=BR&destino=IT), destaca
    if (Array.isArray(window.ROTA_INICIAL) && window.ROTA_INICIAL.length > 1) {
        destacarRota(window.ROTA_INICIAL);
    }

    // Troca o tile layer automaticamente ao alternar o botão 🌓
    new MutationObserver(aplicarTema).observe(document.documentElement, {
        attributes: true,
        attributeFilter: ["data-bs-theme"],
    });
}

document.addEventListener("DOMContentLoaded", iniciarMapa);
