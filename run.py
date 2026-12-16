#!/usr/bin/env python3
"""
run.py - Automação e coleta (Pessoa 2)
TCP Reno vs TCP Cubic: 9 cenários (3 atrasos x 3 perdas) x 2 algoritmos.

Uso (precisa de root, por causa do Mininet):
    sudo python3 run.py                 # 1 repetição  -> 18 execuções
    sudo python3 run.py --rep 3         # 3 repetições -> 54 execuções
    sudo python3 run.py --teste         # teste rápido (1 cenário, 5 s) em resultados_teste/
    python3 run.py --so-csv             # só refaz o CSV a partir dos JSONs (não precisa de root)

Saídas:
    resultados/json/<alg>_d<atraso>_p<perda>_r<rep>.json   (JSON bruto do iperf3)
    resultados/resultados.csv

Contrato com o topo.py (Pessoa 1):
    criar_rede(atraso_ms, perda_pct) -> objeto Mininet (montado, NÃO iniciado) com
    hosts h1 (10.0.0.1) e h2 (10.0.0.2). O run.py chama start() e stop().
"""

import argparse
import csv
import json
import os
import subprocess
import sys
import time
from pathlib import Path

# ----------------------------- Parâmetros -----------------------------
ALGORITMOS = ["reno", "cubic"]
ATRASOS_MS = [10, 50, 100]          # por sentido (RTT ~ 20, 100 e 200 ms)
PERDAS_PCT = [0.01, 0.1, 1]         # por sentido
DURACAO_S = 30                      # tempo medido
DESCARTE_S = 5                      # -O 5 (descarta o início, slow start)
IP_SERVIDOR = "10.0.0.2"
TENTATIVAS = 2                      # tentativas por execução (o iperf3 3.9 falha de vez em quando)

PASTA = Path(__file__).resolve().parent / "resultados"
PASTA_JSON = PASTA / "json"
ARQ_CSV = PASTA / "resultados.csv"
CAMPOS = ["algoritmo", "atraso_ms", "perda_pct", "repeticao",
          "vazao_mbps", "retransmissoes"]


# ----------------------------- Utilidades -----------------------------
def nome_json(alg, atraso, perda, rep):
    return PASTA_JSON / f"{alg}_d{atraso}_p{perda}_r{rep}.json"


def motivo_incompleto(dados):
    """Devolve o motivo se a medição do iperf3 não é confiável, ou None se está ok.
    Pega os casos em que o iperf3 3.9 falha sem dar erro: seção 'end' vazia,
    execução que durou microssegundos, ou servidor que não devolveu resultados
    (cpu remote_total = 0, deixando sum_received zerado)."""
    if "error" in dados:
        return f"iperf3 reportou erro: {dados['error']}"
    fim = dados.get("end", {})
    if "sum_received" not in fim or "sum_sent" not in fim:
        return f"JSON sem sum_received/sum_sent (chaves em 'end': {list(fim.keys())})"
    if dados.get("recuperado_do_servidor"):
        return None
    segundos = fim["sum_sent"].get("seconds", DURACAO_S)
    if segundos < DURACAO_S - 1:
        return f"execução curta ({segundos:.6f} s em vez de {DURACAO_S} s)"
    cpu = fim.get("cpu_utilization_percent")
    if cpu is not None and cpu.get("remote_total", 1) == 0:
        return "servidor não devolveu os resultados (remote_total = 0)"
    return None


def extrair_metricas(dados):
    """Vazão (Mbit/s) e retransmissões a partir do JSON do iperf3."""
    motivo = motivo_incompleto(dados)
    if motivo:
        raise RuntimeError(motivo)
    fim = dados["end"]
    vazao = fim["sum_received"]["bits_per_second"] / 1e6
    # retransmits existe em sum_sent (só no lado que envia, em Linux)
    retrans = fim["sum_sent"].get("retransmits", 0)
    return round(vazao, 3), int(retrans)


def escrever_csv(linhas):
    PASTA.mkdir(exist_ok=True)
    with open(ARQ_CSV, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CAMPOS)
        w.writeheader()
        w.writerows(linhas)


def linha(alg, atraso, perda, rep, dados):
    vazao, retrans = extrair_metricas(dados)
    return {"algoritmo": alg, "atraso_ms": atraso, "perda_pct": perda,
            "repeticao": rep, "vazao_mbps": vazao, "retransmissoes": retrans}


def checar_ambiente():
    if os.geteuid() != 0:
        sys.exit("Rode com sudo (o Mininet exige root).")

    disponiveis = Path("/proc/sys/net/ipv4/tcp_available_congestion_control").read_text().split()
    faltando = [a for a in ALGORITMOS if a not in disponiveis]
    if faltando:
        sys.exit(f"Algoritmos ausentes no kernel: {faltando}. "
                 f"Disponíveis: {disponiveis}. Ex.: sudo modprobe tcp_{faltando[0]}")

    # Evita que o cache do TCP de uma execução influencie a seguinte
    subprocess.run(["sysctl", "-w", "net.ipv4.tcp_no_metrics_save=1"],
                   check=True, stdout=subprocess.DEVNULL)

    if subprocess.run(["which", "iperf3"], stdout=subprocess.DEVNULL).returncode != 0:
        sys.exit("iperf3 não encontrado. Instale: sudo apt install iperf3")


# ----------------------------- Execução -----------------------------
def preparar_rede(net):
    """Desliga offloads (TSO/GSO/GRO) em todas as interfaces e zera o cache de
    métricas do TCP dentro dos hosts (cada host do Mininet tem seu próprio netns,
    então o sysctl feito no root não vale para eles)."""
    for no in list(net.hosts) + list(net.switches):
        for intf in no.intfNames():
            if intf == "lo":
                continue
            no.cmd(f"ethtool -K {intf} tso off gso off gro off")
    for h in net.hosts:
        h.cmd("sysctl -w net.ipv4.tcp_no_metrics_save=1")


def recuperar_do_servidor(dados_cliente, caminho_log):
    """Se o cliente iperf3 falhou só na troca final de resultados (end vazio), pega a
    vazão recebida do JSON do servidor (que é quem mede o recebimento) e soma as
    retransmissões dos intervalos medidos do cliente. Devolve None se não der."""
    try:
        texto = Path(caminho_log).read_text()
        srv = json.loads(texto[texto.find("{"):texto.rfind("}") + 1])
        recebido = srv["end"]["sum_received"]["bits_per_second"]
        intervalos = [i["sum"] for i in dados_cliente.get("intervals", [])
                      if not i["sum"].get("omitted")]
        if not intervalos or recebido <= 0:
            return None
        dados_cliente["end"] = {
            "sum_sent": {"retransmits": sum(i.get("retransmits", 0) for i in intervalos)},
            "sum_received": {"bits_per_second": recebido},
        }
        dados_cliente["recuperado_do_servidor"] = True
        return dados_cliente
    except Exception:
        return None


def executar_uma(alg, atraso, perda):
    """Sobe a rede, roda o iperf3 e devolve o JSON (dict). Sempre derruba a rede."""
    from topo import criar_rede  # import tardio: --so-csv funciona sem Mininet

    net = criar_rede(atraso, perda)
    servidor = None
    log_srv = f"/tmp/iperf3_servidor_{os.getpid()}.json"
    try:
        if not getattr(net, "built", False):
            net.start()
        preparar_rede(net)
        h1, h2 = net.get("h1", "h2")

        if os.path.exists(log_srv):
            os.remove(log_srv)
        servidor = h2.popen(["iperf3", "-s", "-1", "-J", "--logfile", log_srv],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1)  # dá tempo do servidor abrir a porta

        limite = DURACAO_S + DESCARTE_S + 25  # execução normal termina em ~DURACAO+DESCARTE
        saida = h1.cmd(f"timeout {limite} iperf3 -c {IP_SERVIDOR} -C {alg} "
                       f"-t {DURACAO_S} -O {DESCARTE_S} -J")
        PASTA.mkdir(parents=True, exist_ok=True)
        (PASTA / "ultima_saida_iperf3.txt").write_text(saida)  # para depurar falhas
        # h1.cmd pode trazer lixo antes do JSON; pega do primeiro '{' ao último '}'
        ini, fim = saida.find("{"), saida.rfind("}")
        if ini < 0 or fim < 0:
            raise RuntimeError(f"Saída sem JSON:\n{saida}")
        dados = json.loads(saida[ini:fim + 1])
        if "error" not in dados and motivo_incompleto(dados):
            try:
                servidor.wait(timeout=10)  # dá tempo do servidor terminar de gravar o log
            except subprocess.TimeoutExpired:
                pass
            recuperado = recuperar_do_servidor(dados, log_srv)
            if recuperado:
                return recuperado
        return dados
    finally:
        try:  # guarda o que o servidor escreveu (vazio = ele não terminou o teste)
            PASTA.mkdir(parents=True, exist_ok=True)
            texto_srv = Path(log_srv).read_text() if os.path.exists(log_srv) else "(sem log do servidor)"
            (PASTA / "ultima_saida_servidor.txt").write_text(texto_srv or "(log do servidor vazio)")
        except Exception:
            pass
        if servidor is not None:
            servidor.terminate()
            try:
                servidor.wait(timeout=5)
            except subprocess.TimeoutExpired:
                servidor.kill()
        net.stop()
        time.sleep(1)


def obter_execucao(alg, atraso, perda, rep):
    """Roda uma execução com até TENTATIVAS tentativas. Devolve o JSON ou None."""
    for t in range(1, TENTATIVAS + 1):
        try:
            dados = executar_uma(alg, atraso, perda)
            extrair_metricas(dados)  # valida antes de salvar
            return dados
        except Exception as e:
            print(f"   tentativa {t}/{TENTATIVAS} falhou: {e}", flush=True)
            bruto = PASTA / "ultima_saida_iperf3.txt"
            if bruto.exists():  # guarda a saída da falha para consulta
                (PASTA / f"falha_{alg}_d{atraso}_p{perda}_r{rep}_t{t}.txt").write_text(bruto.read_text())
            srv = PASTA / "ultima_saida_servidor.txt"
            if srv.exists():
                (PASTA / f"falha_{alg}_d{atraso}_p{perda}_r{rep}_t{t}_servidor.txt").write_text(srv.read_text())
            subprocess.run(["mn", "-c"], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL)  # limpa resíduos antes de repetir
    return None


def bateria(repeticoes):
    checar_ambiente()
    PASTA_JSON.mkdir(parents=True, exist_ok=True)

    combos = [(r, d, p, a)
              for r in range(1, repeticoes + 1)
              for d in ATRASOS_MS
              for p in PERDAS_PCT
              for a in ALGORITMOS]
    total = len(combos)
    linhas = []
    pendentes = []  # execuções que falharam em todas as tentativas
    inicio = time.time()

    def registrar(alg, atraso, perda, rep, dados):
        linhas.append(linha(alg, atraso, perda, rep, dados))
        v = linhas[-1]
        extra = "  (recuperado do servidor)" if dados.get("recuperado_do_servidor") else ""
        print(f"   -> {v['vazao_mbps']} Mbit/s, {v['retransmissoes']} retransmissões{extra}")
        escrever_csv(linhas)  # grava a cada passo, para não perder nada

    for i, (rep, atraso, perda, alg) in enumerate(combos, 1):
        arq = nome_json(alg, atraso, perda, rep)
        rotulo = f"[{i}/{total}] {alg:5s} atraso={atraso}ms perda={perda}% rep={rep}"

        if arq.exists():  # permite retomar uma bateria interrompida
            print(f"{rotulo}  (já existe, reaproveitando)")
            registrar(alg, atraso, perda, rep, json.loads(arq.read_text()))
            continue

        print(f"{rotulo} ...", flush=True)
        dados = obter_execucao(alg, atraso, perda, rep)
        if dados is None:
            print("   FALHOU: pulando e seguindo; tento de novo no fim da bateria.")
            pendentes.append((rep, atraso, perda, alg))
            continue
        arq.write_text(json.dumps(dados, indent=2))
        registrar(alg, atraso, perda, rep, dados)

    # segunda passada: tenta de novo o que falhou
    ainda_pendentes = []
    for rep, atraso, perda, alg in pendentes:
        print(f"[retomada] {alg:5s} atraso={atraso}ms perda={perda}% rep={rep} ...", flush=True)
        dados = obter_execucao(alg, atraso, perda, rep)
        if dados is None:
            ainda_pendentes.append((rep, atraso, perda, alg))
            continue
        nome_json(alg, atraso, perda, rep).write_text(json.dumps(dados, indent=2))
        registrar(alg, atraso, perda, rep, dados)

    print(f"\nConcluído em {(time.time() - inicio) / 60:.1f} min. CSV: {ARQ_CSV}")
    if ainda_pendentes:
        print("\nSem resultado válido (rode o comando de novo para tentar mais uma vez):")
        for rep, atraso, perda, alg in ainda_pendentes:
            print(f"   {alg} atraso={atraso}ms perda={perda}% rep={rep}")
        sys.exit(1)


def so_csv():
    """Reconstrói o CSV a partir dos JSONs já salvos (não precisa de Mininet)."""
    linhas = []
    for rep in range(1, 100):
        achou = False
        for d in ATRASOS_MS:
            for p in PERDAS_PCT:
                for a in ALGORITMOS:
                    arq = nome_json(a, d, p, rep)
                    if arq.exists():
                        achou = True
                        try:
                            linhas.append(linha(a, d, p, rep, json.loads(arq.read_text())))
                        except RuntimeError as e:
                            print(f"AVISO: {arq.name} inválido ({e}). Apague e rode de novo.")
        if not achou:
            break
    if not linhas:
        sys.exit(f"Nenhum JSON encontrado em {PASTA_JSON}")
    escrever_csv(linhas)
    print(f"{len(linhas)} linhas escritas em {ARQ_CSV}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Bateria TCP Reno vs Cubic")
    ap.add_argument("--rep", type=int, default=1, help="repetições (1 = 18 execuções)")
    ap.add_argument("--teste", action="store_true",
                    help="teste rápido: só atraso 10 ms / perda 0,01%%, 5 s por execução, "
                         "salva em resultados_teste/")
    ap.add_argument("--so-csv", action="store_true",
                    help="só gera o CSV a partir dos JSONs existentes")
    args = ap.parse_args()

    if args.teste:
        ATRASOS_MS, PERDAS_PCT = [10], [0.01]
        DURACAO_S, DESCARTE_S = 5, 1
        PASTA = Path(__file__).resolve().parent / "resultados_teste"
        PASTA_JSON = PASTA / "json"
        ARQ_CSV = PASTA / "resultados.csv"

    if args.so_csv:
        so_csv()
    else:
        bateria(args.rep)