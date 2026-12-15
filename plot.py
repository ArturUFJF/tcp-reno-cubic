#!/usr/bin/env python3
"""Gera os gráficos de vazão x taxa de perda (Reno vs Cubic) a partir do resultados.csv.

Saídas (em --saida, padrão 'figuras/'):
    vazao_vs_perda.png / .pdf        3 painéis (um por atraso), eixo y compartilhado
    vazao_atraso_10ms.png ...        um gráfico por atraso
    vazao_retransmissoes.png         retransmissões x perda (apoio à análise)
    resumo.csv                       médias/desvios por cenário (para a tabela do relatório)

Uso:
    python3 plot.py                                  # lê resultados.csv
    python3 plot.py -i resultados_ficticio.csv       # teste com CSV fictício
    python3 plot.py -i resultados.csv -o figuras --banda 100

Com 1 repetição, plota pontos sem barra de erro; com 2 ou mais, plota a média e o
desvio padrão amostral entre repetições.
"""
import argparse
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")  # funciona na VM sem interface gráfica
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.ticker import FixedLocator, FuncFormatter

COLUNAS = ["algoritmo", "atraso_ms", "perda_pct", "repeticao",
           "vazao_mbps", "retransmissoes"]
ALGORITMOS = ["reno", "cubic"]
ESTILO = {
    "reno": dict(color="#d95f02", marker="o", linestyle="-", label="Reno"),
    "cubic": dict(color="#1b66b8", marker="s", linestyle="--", label="Cubic"),
}


# --------------------------------------------------------------------------- dados
def carregar(caminho):
    df = pd.read_csv(caminho)
    faltando = [c for c in COLUNAS if c not in df.columns]
    if faltando:
        sys.exit(f"ERRO: colunas ausentes no CSV: {faltando}")
    df["algoritmo"] = df["algoritmo"].str.strip().str.lower()
    return df


def conferir(df, banda):
    """Sanidade dos dados (tarefa da Pessoa 3). Só imprime avisos, não interrompe."""
    avisos = []
    desconhecidos = set(df["algoritmo"]) - set(ALGORITMOS)
    if desconhecidos:
        avisos.append(f"algoritmos desconhecidos: {sorted(desconhecidos)}")

    esperados = {(a, d, p) for a in ALGORITMOS
                 for d in sorted(df["atraso_ms"].unique())
                 for p in sorted(df["perda_pct"].unique())}
    presentes = set(map(tuple, df[["algoritmo", "atraso_ms", "perda_pct"]].values))
    for cen in sorted(esperados - presentes):
        avisos.append(f"cenário faltando: {cen}")

    if df.isna().any().any():
        avisos.append("há valores vazios (NaN) no CSV")
    for _, r in df[df["vazao_mbps"] <= 0.0].iterrows():
        avisos.append(f"vazão zero/negativa: {r.algoritmo} {r.atraso_ms}ms {r.perda_pct}%"
                      f" rep {r.repeticao} (execução falhou? iperf3 sem resposta?)")
    for _, r in df[df["vazao_mbps"] > banda * 1.02].iterrows():
        avisos.append(f"vazão {r.vazao_mbps:.1f} > banda {banda:g} Mbit/s: "
                      f"{r.algoritmo} {r.atraso_ms}ms {r.perda_pct}% rep {r.repeticao}")
    # com perda > 0 é esperado ter retransmissões em perda alta
    alta = df[(df["perda_pct"] >= 1) & (df["retransmissoes"] == 0)]
    for _, r in alta.iterrows():
        avisos.append(f"0 retransmissões com perda {r.perda_pct}%: "
                      f"{r.algoritmo} {r.atraso_ms}ms rep {r.repeticao} (netem aplicado?)")
    cont = df.groupby(["algoritmo", "atraso_ms", "perda_pct"]).size()
    if cont.nunique() > 1:
        avisos.append("número de repetições difere entre cenários")

    if avisos:
        print("== AVISOS DE CONFERÊNCIA ==")
        for a in avisos:
            print(" -", a)
    else:
        print("Conferência: nenhum problema encontrado.")


def resumir(df):
    g = df.groupby(["atraso_ms", "algoritmo", "perda_pct"])
    r = g.agg(vazao_media=("vazao_mbps", "mean"),
              vazao_dp=("vazao_mbps", "std"),
              retr_media=("retransmissoes", "mean"),
              n=("repeticao", "count")).reset_index()
    r["vazao_dp"] = r["vazao_dp"].fillna(0.0)
    return r


# ------------------------------------------------------------------------- gráficos
def fmt_perda(x, _pos=None):
    return f"{x:g}%"


def desenhar(ax, resumo, atraso, banda, ymax, coluna="vazao_media", erro="vazao_dp"):
    sub = resumo[resumo["atraso_ms"] == atraso]
    for alg in ALGORITMOS:
        d = sub[sub["algoritmo"] == alg].sort_values("perda_pct")
        if d.empty:
            continue
        yerr = d[erro] if erro and (d["n"] > 1).any() else None
        ax.errorbar(d["perda_pct"], d[coluna], yerr=yerr, capsize=3, linewidth=1.8,
                    markersize=6, **ESTILO[alg])
    ax.set_xscale("log")
    perdas = sorted(resumo["perda_pct"].unique())
    ax.xaxis.set_major_locator(FixedLocator(perdas))
    ax.xaxis.set_major_formatter(FuncFormatter(fmt_perda))
    ax.minorticks_off()
    ax.set_xlabel("Taxa de perda (escala log)")
    ax.grid(True, which="major", alpha=0.3)
    if coluna == "vazao_media":
        ax.axhline(banda, color="gray", linestyle=":", linewidth=1)
        ax.text(perdas[0], banda, " banda do enlace", va="bottom", fontsize=8, color="gray")
        ax.set_ylim(0, ymax)
    ax.set_title(f"Atraso {atraso} ms por sentido (RTT ≈ {2 * atraso} ms)")


def figura_painel(resumo, banda, saida):
    atrasos = sorted(resumo["atraso_ms"].unique())
    ymax = banda * 1.12
    fig, axs = plt.subplots(1, len(atrasos), figsize=(5 * len(atrasos), 4.4),
                            sharey=True, squeeze=False)
    for ax, atraso in zip(axs[0], atrasos):
        desenhar(ax, resumo, atraso, banda, ymax)
    axs[0][0].set_ylabel("Vazão (Mbit/s)")
    axs[0][-1].legend(loc="upper right")
    n = int(resumo["n"].max())
    sufixo = f"média ± desvio padrão de {n} repetições" if n > 1 else "1 repetição por cenário"
    fig.suptitle(f"TCP Reno vs TCP Cubic: vazão × taxa de perda ({sufixo})", y=1.02)
    fig.tight_layout()
    for ext in ("png", "pdf"):
        fig.savefig(saida / f"vazao_vs_perda.{ext}", dpi=200, bbox_inches="tight")
    plt.close(fig)


def figuras_individuais(resumo, banda, saida):
    for atraso in sorted(resumo["atraso_ms"].unique()):
        fig, ax = plt.subplots(figsize=(6, 4.4))
        desenhar(ax, resumo, atraso, banda, banda * 1.12)
        ax.set_ylabel("Vazão (Mbit/s)")
        ax.legend(loc="upper right")
        fig.tight_layout()
        fig.savefig(saida / f"vazao_atraso_{atraso}ms.png", dpi=200)
        plt.close(fig)


def figura_retransmissoes(resumo, banda, saida):
    atrasos = sorted(resumo["atraso_ms"].unique())
    fig, axs = plt.subplots(1, len(atrasos), figsize=(5 * len(atrasos), 4.4), squeeze=False)
    for ax, atraso in zip(axs[0], atrasos):
        desenhar(ax, resumo, atraso, banda, None, coluna="retr_media", erro=None)
        ax.set_yscale("log")
        ax.set_ylabel("Retransmissões (média, log)")
    axs[0][-1].legend(loc="upper left")
    fig.suptitle("Retransmissões × taxa de perda", y=1.02)
    fig.tight_layout()
    fig.savefig(saida / "vazao_retransmissoes.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


# ---------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-i", "--entrada", default="resultados.csv")
    ap.add_argument("-o", "--saida", default="figuras")
    ap.add_argument("--banda", type=float, default=100.0, help="banda do enlace em Mbit/s")
    args = ap.parse_args()

    df = carregar(args.entrada)
    conferir(df, args.banda)
    resumo = resumir(df)

    saida = Path(args.saida)
    saida.mkdir(parents=True, exist_ok=True)
    resumo.to_csv(saida / "resumo.csv", index=False, float_format="%.3f")
    figura_painel(resumo, args.banda, saida)
    figuras_individuais(resumo, args.banda, saida)
    figura_retransmissoes(resumo, args.banda, saida)
    print(f"Figuras salvas em {saida}/")


if __name__ == "__main__":
    main()
