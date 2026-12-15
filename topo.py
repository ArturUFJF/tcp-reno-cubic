#!/usr/bin/env python3
"""
topo.py — Topologia parametrizada para o experimento TCP Reno vs TCP Cubic.

Monta a rede h1 -- s1 -- h2. O enlace h1-s1 fica "limpo" (sem perda,
atraso ou limite de banda artificiais) — só o enlace s1-h2 recebe os
parâmetros do cenário, conforme o plano de trabalho ("a topologia é
h1, s1 e h2, com o enlace s1-h2 configurável").

Uso como biblioteca (é assim que o run.py da Pessoa 2 deve importar):

    from topo import criar_rede
    net = criar_rede(atraso_ms=10, perda_pct=0.01)
    net.start()
    # ... rodar iperf3 entre h1 e h2 ...
    net.stop()

Uso standalone, só para validar a topologia manualmente:

    sudo python3 topo.py --atraso 10 --perda 0.01

Isso abre a CLI do Mininet com a rede já no ar, pronta para os
comandos de validação (ping, tc -s qdisc) descritos no guia de
instalação.
"""

import argparse

from mininet.net import Mininet
from mininet.node import OVSSwitch
from mininet.link import TCLink
from mininet.cli import CLI
from mininet.log import setLogLevel, info

# Parâmetros fixos do experimento (vindos do plano de trabalho)
BANDWIDTH_MBPS = 100
FILA_PACOTES = 3000


def criar_rede(atraso_ms, perda_pct):
    """
    Cria (mas não inicia) a rede h1 -- s1 -- h2 para um cenário do experimento.

    Parâmetros
    ----------
    atraso_ms : float
        Atraso por sentido no enlace s1-h2, em milissegundos
        (ex.: 10, 50, 100 -> RTT resultante de aproximadamente
        20, 100, 200 ms, já que o atraso é aplicado nas duas pontas
        do enlace).
    perda_pct : float
        Taxa de perda por sentido no enlace s1-h2, em porcentagem
        (ex.: 0.01, 0.1, 1 -> 0.01%, 0.1%, 1%).

    Retorna
    -------
    mininet.net.Mininet
        Rede já montada, mas ainda não iniciada. Quem chamar essa
        função deve rodar net.start() antes de usar os hosts, e
        net.stop() ao terminar (nunca esquecer o stop, senão sobra
        processo/namespace de rede preso).
    """
    net = Mininet(switch=OVSSwitch, autoSetMacs=True)

    info(f"*** Criando topologia (atraso={atraso_ms}ms por sentido, "
         f"perda={perda_pct}% por sentido)\n")

    h1 = net.addHost("h1", ip="10.0.0.1/24")
    h2 = net.addHost("h2", ip="10.0.0.2/24")
    s1 = net.addSwitch("s1", failMode="standalone")

    # Enlace h1-s1: sem degradação artificial, só conecta h1 ao switch.
    net.addLink(h1, s1)

    # Enlace s1-h2: aqui entram os parâmetros do cenário (o "gargalo"
    # controlado do experimento). Passar os parâmetros assim, sem usar
    # params1/params2 separados, faz o Mininet aplicar os mesmos valores
    # nas DUAS pontas do enlace (interface de s1 e interface de h2) — por
    # isso o RTT final é ~2x o atraso "por sentido" configurado aqui.
    net.addLink(
        s1, h2,
        cls=TCLink,
        bw=BANDWIDTH_MBPS,
        delay=f"{atraso_ms}ms",
        loss=perda_pct,
        max_queue_size=FILA_PACOTES,
        use_htb=True,
    )

    return net


def _main():
    parser = argparse.ArgumentParser(
        description="Sobe a topologia isoladamente, com a CLI do Mininet, "
                     "para validação manual (ping, tc -s qdisc etc.)."
    )
    parser.add_argument("--atraso", type=float, default=10,
                         help="Atraso por sentido em ms (padrão: 10)")
    parser.add_argument("--perda", type=float, default=0.01,
                         help="Perda por sentido em %% (padrão: 0.01)")
    args = parser.parse_args()

    setLogLevel("info")
    net = criar_rede(atraso_ms=args.atraso, perda_pct=args.perda)
    net.start()

    info("*** Rede no ar. Dentro da CLI, valide com algo como:\n"
         "        h1 ping -c 10 h2\n"
         "        h2 tc -s qdisc show dev h2-eth0\n"
         "        s1 tc -s qdisc show dev s1-eth2\n")
    CLI(net)

    net.stop()


if __name__ == "__main__":
    _main()
