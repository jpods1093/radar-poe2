#!/usr/bin/env python3
"""Analisador de mercado PoE2 (liga Conquerors of Wraeclast) usando a API publica do poe.ninja.

So le dados publicos (nada de login, nada de automacao no jogo).
Uso:
    python analisador_mercado.py                 # gera relatorio_mercado.md e imprime resumo
    python analisador_mercado.py --liga "Nome"   # outra liga
    python analisador_mercado.py --min-volume 100 --top 15

Os sinais sao heuristicas sobre a variacao de 7 dias e o volume. Nao sao garantia de lucro.
"""
import argparse
import json
import sys
import urllib.parse
import urllib.request
from datetime import datetime

BASE = "https://poe.ninja/poe2/api/economy/exchange/current/overview"
CATEGORIAS = {
    "Currency": "Currency",
    "Fragments": "Fragmentos",
    "Abyss": "Abyss",
    "UncutGems": "Gemas nao lapidadas",
    "LineageSupportGems": "Gemas Lineage",
    "Essences": "Essencias",
    "SoulCores": "Soul Cores",
    "Idols": "Idols",
    "Runes": "Runas",
    "Ritual": "Ritual",
    "Expedition": "Expedition",
    "Delirium": "Delirium",
    "Breach": "Breach",
}
# Categorias que representam o que cada mecanica de mapa dropa (para ranquear onde farmar)
MECANICAS = ["Breach", "Delirium", "Ritual", "Expedition", "Abyss"]


def baixar(liga, tipo):
    qs = urllib.parse.urlencode({"league": liga, "type": tipo})
    req = urllib.request.Request(f"{BASE}?{qs}", headers={"User-Agent": "Mozilla/5.0 (analisador pessoal)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def coletar(liga):
    itens = []
    taxas = {}
    for tipo, rotulo in CATEGORIAS.items():
        try:
            j = baixar(liga, tipo)
        except Exception as e:  # noqa: BLE001
            print(f"[aviso] falha em {tipo}: {e}", file=sys.stderr)
            continue
        taxas = j.get("core", {}).get("rates", taxas) or taxas
        nomes = {i["id"]: i for i in j.get("items", [])}
        for ln in j.get("lines", []):
            meta = nomes.get(ln["id"], {})
            sp = ln.get("sparkline") or {}
            dados = sp.get("data") or []
            itens.append({
                "id": ln["id"],
                "nome": meta.get("name", ln["id"]),
                "cat": tipo,
                "cat_nome": rotulo,
                "preco_div": float(ln.get("primaryValue") or 0),
                "volume": float(ln.get("volumePrimaryValue") or 0),
                "var7d": sp.get("totalChange"),
                "dados": dados,
            })
    return itens, taxas


def preco_txt(div, taxas):
    ex = taxas.get("exalted", 0)
    if div >= 1:
        return f"{div:.2f} div"
    if ex and div * ex >= 1:
        return f"{div * ex:.1f} ex"
    ch = taxas.get("chaos", 0)
    if ch and div * ch >= 0.1:
        return f"{div * ch:.2f} chaos"
    return f"{div:.4f} div"


def tendencia_recente(it):
    d = [x for x in it["dados"] if x is not None]
    if len(d) >= 3:
        return d[-1] - d[-3]
    return None


def sinais(itens, min_vol):
    liquidos = [i for i in itens if i["volume"] >= min_vol and i["var7d"] is not None and i["preco_div"] > 0
                and i["id"] != "divine"]
    quedas = []   # caiu muito, mas ja parou de cair: candidato a "comprar barato e segurar"
    altas = []    # subindo com volume: momentum
    estaveis = []  # alto volume, quase parado: bom para flip rapido / estoque seguro
    for i in liquidos:
        v7 = i["var7d"]
        rec = tendencia_recente(i)
        if v7 <= -25 and rec is not None and rec >= 0:
            quedas.append(i)
        elif v7 >= 20 and rec is not None and rec >= 0:
            altas.append(i)
        elif abs(v7) <= 8:
            estaveis.append(i)
    quedas.sort(key=lambda x: x["var7d"])
    altas.sort(key=lambda x: -x["var7d"])
    estaveis.sort(key=lambda x: -x["volume"])
    return quedas, altas, estaveis


def ranking_mecanicas(itens, min_vol):
    """Proxy: soma do valor dos 8 itens mais valiosos e liquidos de cada mecanica."""
    out = []
    for cat in MECANICAS:
        xs = [i for i in itens if i["cat"] == cat and i["volume"] >= min_vol]
        xs.sort(key=lambda x: -x["preco_div"])
        top = xs[:8]
        out.append({
            "mecanica": CATEGORIAS[cat],
            "soma_top": sum(i["preco_div"] for i in top),
            "top": top[:3],
            "n": len(xs),
        })
    out.sort(key=lambda x: -x["soma_top"])
    return out


def tabela(linhas, taxas, titulo, top):
    s = [f"### {titulo}", "", "| Item | Categoria | Preco | 7 dias | Volume (div negociados) |", "|---|---|---|---|---|"]
    for i in linhas[:top]:
        s.append(f"| {i['nome']} | {i['cat_nome']} | {preco_txt(i['preco_div'], taxas)} | {i['var7d']:+.0f}% | {i['volume']:.0f} |")
    if len(s) == 4:
        s.append("| (nenhum item bateu o criterio) | | | | |")
    s.append("")
    return "\n".join(s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--liga", default="Conquerors of Wraeclast")
    ap.add_argument("--min-volume", type=float, default=50.0, help="volume minimo (em div negociados) para considerar liquido")
    ap.add_argument("--top", type=int, default=12)
    ap.add_argument("--saida", default="relatorio_mercado.md")
    a = ap.parse_args()

    itens, taxas = coletar(a.liga)
    if not itens:
        print("Nenhum dado baixado. Verifique a internet e o nome da liga.")
        return 1
    quedas, altas, estaveis = sinais(itens, a.min_volume)
    mec = ranking_mecanicas(itens, a.min_volume)

    md = [f"# Analise de mercado PoE2 - {a.liga}", "",
          f"Gerado em {datetime.now():%d/%m/%Y %H:%M}. Fonte: poe.ninja (dados publicos). "
          f"Cambio: 1 div = {taxas.get('exalted', 0):.0f} ex = {taxas.get('chaos', 0):.1f} chaos.", "",
          f"Itens analisados: {len(itens)}. Liquidez minima: volume >= {a.min_volume:.0f} div negociados. Precos e variacoes sao em relacao ao Divine; se o Exalted cai contra o Divine, itens cotados em ex parecem variar.", "",
          "> Heuristicas, nao garantia. O preco do poe.ninja e uma media; confira o trade antes de comprar. "
          "Em inicio/fim de liga os precos se movem muito rapido.", ""]
    md.append(tabela(quedas, taxas, "Caiu forte e ja parou de cair (comprar e segurar - risco medio)", a.top))
    md.append(tabela(altas, taxas, "Subindo com volume (momentum - risco alto de comprar topo)", a.top))
    md.append(tabela(estaveis, taxas, "Estaveis e liquidos (menor volatilidade; confira o spread no trade)", a.top))
    md += ["### Onde farmar: mecanicas cujos drops mais valem (proxy)", "",
           "| Mecanica | Soma dos 8 itens mais valiosos (div) | Destaques |", "|---|---|---|"]
    for m in mec:
        dest = ", ".join(f"{i['nome']} ({preco_txt(i['preco_div'], taxas)})" for i in m["top"])
        md.append(f"| {m['mecanica']} | {m['soma_top']:.2f} | {dest} |")
    md.append("")
    texto = "\n".join(md)
    with open(a.saida, "w", encoding="utf-8") as f:
        f.write(texto)
    print(texto)
    print(f"\nRelatorio salvo em {a.saida}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
