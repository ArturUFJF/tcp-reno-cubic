#!/usr/bin/env python3
"""topo.py — Topologia h1 -- s1 -- h2 para o experimento TCP Reno vs Cubic."""

from mininet.net import Mininet
from mininet.node import OVSSwitch


def criar_rede():
    """Monta a topologia básica: h1 -- s1 -- h2, sem parâmetros ainda."""
    net = Mininet(switch=OVSSwitch, autoSetMacs=True)

    h1 = net.addHost("h1", ip="10.0.0.1/24")
    h2 = net.addHost("h2", ip="10.0.0.2/24")
    s1 = net.addSwitch("s1")

    net.addLink(h1, s1)
    net.addLink(s1, h2)

    return net
