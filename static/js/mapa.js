/**
 * mapa.js — Mapa interativo da rede R-Mobile (Etapa 3 · frontend)
 * ================================================================
 *
 * O QUE ESTE ARQUIVO FAZ
 *   Desenha um grafo sobre um mapa-múndi usando a biblioteca Leaflet.
 *     - Vértice (país)   -> marcador circular na coordenada da capital
 *     - Aresta (conexão) -> linha entre dois países, com a latência no tooltip
 *     - Rota             -> arestas e vértices destacados na cor da marca
 *
 * IMPORTANTE: AINDA NÃO HÁ INTEGRAÇÃO COM O GRAFO DO BACKEND
 *   Os dados abaixo (DADOS_EXEMPLO) são FIXOS e servem só para montar o visual.
 *   Quando o grafo em Python estiver pronto, o plano é:
 *     1. O Flask entrega um JSON no MESMO formato de DADOS_EXEMPLO
 *        (ex.: no template: const DADOS_REDE = {{ dados | tojson }};)
 *     2. Trocar DADOS_EXEMPLO por esse objeto em iniciarMapa().
 *     3. A rota destacada passa a vir do Dijkstra (lista de códigos em ordem).
 *
 * FORMATO ESPERADO DOS DADOS
 *   {
 *     vertices: [ { codigo: "BR", nome: "Brasil", lat: -15.79, lon: -47.88 }, ... ],
 *     arestas:  [ { origem: "BR", destino: "PT", latencia: 110 }, ... ]
 *   }
 */

// ---------------------------------------------------------------------------
// 1. DADOS DE EXEMPLO (fictícios — substituir pelo JSON do grafo)
// ---------------------------------------------------------------------------
const DADOS_EXEMPLO = {
    vertices: [
        { codigo: "BR", nome: "Brasil",         lat: -15.79, lon: -47.88 },
        { codigo: "US", nome: "Estados Unidos", lat:  38.90, lon: -77.04 },
        { codigo: "CA", nome: "Canadá",         lat:  45.42, lon: -75.70 },
        { codigo: "PT", nome: "Portugal",       lat:  38.72, lon:  -9.14 },
        { codigo: "ES", nome: "Espanha",        lat:  40.42, lon:  -3.70 },
        { codigo: "FR", nome: "França",         lat:  48.86, lon:   2.35 },
        { codigo: "IT", nome: "Itália",         lat:  41.90, lon:  12.50 },
        { codigo: "TR", nome: "Turquia",        lat:  39.93, lon:  32.86 },
        { codigo: "JP", nome: "Japão",          lat:  35.68, lon: 139.69 },
    ],
    arestas: [
        { origem: "BR", destino: "PT", latencia: 110 },
        { origem: "BR", destino: "US", latencia: 120 },
        { origem: "US", destino: "CA", latencia: 20 },
        { origem: "US", destino: "FR", latencia: 80 },
        { origem: "US", destino: "JP", latencia: 140 },
        { origem: "PT", destino: "ES", latencia: 10 },
        { origem: "PT", destino: "FR", latencia: 25 },
        { origem: "ES", destino: "FR", latencia: 15 },
        { origem: "FR", destino: "IT", latencia: 20 },
        { origem: "IT", destino: "TR", latencia: 40 },
        { origem: "TR", destino: "JP", latencia: 130 },
    ],
};

// Rota de exemplo (mesma do enunciado do trabalho). Futuramente: saída do Dijkstra.
const ROTA_EXEMPLO = ["BR", "PT", "FR", "IT"];

// ---------------------------------------------------------------------------
// 2. CONFIGURAÇÃO VISUAL (cores da marca R-Mobile — ver static/css/rmobile.css)
// ---------------------------------------------------------------------------
const CORES = {
    marca: "#5e03fc",       // --rm-brand-600
    marcaClara: "#a473ff",  // --rm-brand-400
    aresta: "#94a3b8",      // cinza neutro para conexões fora da rota
};

// Mapas base (tiles) da Esri "Canvas": cinza neutro, um para cada tema do site.
// Não exigem API key. (A CARTO passou a exigir chave e mostrava marca d'água.)
const TILES = {
    light: "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
    dark:  "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}",
};
const ATRIBUICAO = 'Tiles &copy; <a href="https://www.esri.com/">Esri</a> &mdash; Esri, HERE, Garmin, &copy; OpenStreetMap';

// ---------------------------------------------------------------------------
// 3. ESTADO DO MAPA
// ---------------------------------------------------------------------------
let mapa;                    // instância do Leaflet
let camadaBase;              // tile layer atual (claro/escuro)
const marcadores = {};       // codigo -> L.circleMarker
const linhas = [];           // { aresta, linha: L.polyline }

// ---------------------------------------------------------------------------
// 4. FUNÇÕES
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
        maxZoom: 8,  // zoom máximo útil para uma visão entre países
    }).addTo(mapa);
}

/** Desenha cada aresta como uma linha entre as coordenadas dos dois países. */
function desenharArestas(dados) {
    // Índice codigo -> vértice, para achar as coordenadas em O(1)
    const porCodigo = Object.fromEntries(dados.vertices.map((v) => [v.codigo, v]));

    for (const aresta of dados.arestas) {
        const a = porCodigo[aresta.origem];
        const b = porCodigo[aresta.destino];
        if (!a || !b) continue; // ignora aresta com país inexistente

        const linha = L.polyline([[a.lat, a.lon], [b.lat, b.lon]], estiloAresta(false))
            .bindTooltip(`${a.codigo} ↔ ${b.codigo} · <strong>${aresta.latencia} ms</strong>`, { sticky: true })
            .addTo(mapa);

        linhas.push({ aresta, linha });
    }
}

/** Desenha cada vértice como um marcador circular com popup. */
function desenharVertices(dados) {
    for (const v of dados.vertices) {
        marcadores[v.codigo] = L.circleMarker([v.lat, v.lon], estiloVertice(false))
            .bindTooltip(v.codigo, { permanent: true, direction: "top", className: "mapa-rotulo", offset: [0, -6] })
            .bindPopup(`<strong>${v.nome}</strong><br><span class="text-secondary">Código: ${v.codigo}</span>`)
            .addTo(mapa);
    }
}

/** Estilo de uma linha: destacada (na rota) ou normal. */
function estiloAresta(naRota) {
    return naRota
        ? { color: CORES.marca, weight: 5, opacity: 0.95, dashArray: null }
        : { color: CORES.aresta, weight: 2, opacity: 0.7, dashArray: "6 6" };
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
 * @param {string[]} rota  Lista de códigos em ordem, ex.: ["BR", "PT", "FR"].
 *
 * Ideia (igual ao desenhar_grafo da professora): transformar a lista de
 * vértices em um CONJUNTO de pares consecutivos e pintar as arestas que
 * pertencem a ele. A chave é ordenada porque o grafo é NÃO direcionado.
 */
function destacarRota(rota) {
    const chave = (x, y) => [x, y].sort().join("-");
    const paresDaRota = new Set();
    for (let i = 0; i < rota.length - 1; i++) {
        paresDaRota.add(chave(rota[i], rota[i + 1]));
    }

    let latenciaTotal = 0;
    for (const { aresta, linha } of linhas) {
        const naRota = paresDaRota.has(chave(aresta.origem, aresta.destino));
        linha.setStyle(estiloAresta(naRota));
        if (naRota) {
            linha.bringToFront();
            latenciaTotal += aresta.latencia;
        }
    }

    const verticesDaRota = new Set(rota);
    for (const [codigo, marcador] of Object.entries(marcadores)) {
        marcador.setStyle(estiloVertice(verticesDaRota.has(codigo)));
        marcador.bringToFront();
    }

    atualizarPainelRota(rota, latenciaTotal);
}

/** Remove qualquer destaque e volta ao visual padrão. */
function limparRota() {
    destacarRota([]);
}

/** Atualiza o card lateral com a rota e a latência total. */
function atualizarPainelRota(rota, latenciaTotal) {
    const painel = document.getElementById("painelRota");
    if (!rota.length) {
        painel.innerHTML = '<span class="text-secondary">Nenhuma rota destacada.</span>';
        return;
    }
    const passos = rota
        .map((c) => `<span class="badge bg-primary-subtle text-primary-emphasis font-monospace">${c}</span>`)
        .join(' <span class="hash-arrow">➔</span> ');
    painel.innerHTML = `
        <div class="mb-2">${passos}</div>
        <div class="text-secondary small">Latência total</div>
        <div class="fs-4 fw-bold">${latenciaTotal} ms</div>`;
}

// ---------------------------------------------------------------------------
// 5. INICIALIZAÇÃO
// ---------------------------------------------------------------------------
function iniciarMapa() {
    const dados = DADOS_EXEMPLO; // <- trocar pelo JSON vindo do Flask

    mapa = L.map("mapaRede", { worldCopyJump: true, minZoom: 2 }).setView([25, 0], 2);
    aplicarTema();
    desenharArestas(dados);
    desenharVertices(dados);

    // Números do painel lateral
    document.getElementById("totalPaises").textContent = dados.vertices.length;
    document.getElementById("totalConexoes").textContent = dados.arestas.length;

    // Botões
    document.getElementById("btnRotaExemplo").addEventListener("click", () => destacarRota(ROTA_EXEMPLO));
    document.getElementById("btnLimpar").addEventListener("click", limparRota);

    // Quando o usuário clica em 🌓 (base.html muda data-bs-theme), troca o mapa base
    new MutationObserver(aplicarTema).observe(document.documentElement, {
        attributes: true,
        attributeFilter: ["data-bs-theme"],
    });
}

document.addEventListener("DOMContentLoaded", iniciarMapa);
