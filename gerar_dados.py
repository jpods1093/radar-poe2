#!/usr/bin/env python3
"""Gera data.json e meta.json para a pagina web do analisador (poe.ninja, dados publicos).

Uso:  python gerar_dados.py [--liga "Conquerors of Wraeclast"]
Depois publique a pasta web/ de novo (ou peca ao Claude para atualizar a pagina).
"""
import argparse
import json
import os
import sys
from datetime import datetime, timezone

from analisador_mercado import coletar

MIN_VOL = 50.0


def limpar(dados):
    return [round(x, 1) for x in dados if x is not None]


def classificar(i):
    """Devolve (sinal, score 0-100, confianca). Heuristica sobre variacao 7d, tendencia recente e volume."""
    v = i["var7d"]
    d = limpar(i["dados"])
    vol = i["volume"]
    rec = (d[-1] - d[-3]) if len(d) >= 3 else 0
    conf = "alta" if vol >= 500 else "media" if vol >= 100 else "baixa"
    if v is None or vol < MIN_VOL or i["preco_div"] <= 0:
        return "pouco", 0, "baixa"
    if v >= 100:
        sinal, score = "esticado", 25
    elif 20 <= v < 100 and rec > 0:
        sinal, score = "alta", 50 + min(v, 60) / 2 - max(0, v - 60) / 2
    elif v <= -25 and rec > 0:
        sinal, score = "rebote", 55 + min(-v, 60) / 4
    elif v <= -25:
        sinal, score = "caindo", 10
    elif abs(v) <= 8:
        sinal, score = "lateral", 40
    else:
        sinal, score = "neutro", 35
    if sinal in ("alta", "rebote", "lateral", "neutro"):
        score += 10 if vol >= 500 else 5 if vol >= 100 else 0
    return sinal, int(min(score, 100)), conf


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--liga", default="Conquerors of Wraeclast")
    ap.add_argument("--saida", default="web")
    a = ap.parse_args()
    itens, taxas = coletar(a.liga)
    if not itens:
        print("Sem dados.")
        return 1
    os.makedirs(a.saida, exist_ok=True)
    linhas = []
    for i in itens:
        if i["id"] == "divine":
            continue
        sinal, score, conf = classificar(i)
        linhas.append({
            "n": i["nome"], "c": i["cat_nome"], "p": round(i["preco_div"], 6),
            "v": None if i["var7d"] is None else round(i["var7d"], 1),
            "vol": round(i["volume"]), "s": limpar(i["dados"]),
            "sig": sinal, "sc": score, "cf": conf,
        })
    linhas.sort(key=lambda x: (-x["sc"], -x["vol"]))
    with open(os.path.join(a.saida, "data.json"), "w", encoding="utf-8") as f:
        f.write("[\n" + ",\n".join(json.dumps(l, ensure_ascii=False, separators=(",", ":")) for l in linhas) + "\n]\n")
    meta = {"liga": a.liga, "gerado": datetime.now(timezone.utc).isoformat(timespec="minutes"),
            "ex_por_div": taxas.get("exalted"), "chaos_por_div": taxas.get("chaos"), "itens": len(linhas)}
    with open(os.path.join(a.saida, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False)
    print(f"{len(linhas)} itens gravados em {a.saida}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
