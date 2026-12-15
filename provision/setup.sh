#!/usr/bin/env bash
# Instala tudo que a Pessoa 1 precisa entregar: Mininet, iperf3, ethtool.
set -e

export DEBIAN_FRONTEND=noninteractive

apt-get update
apt-get install -y mininet iperf3 ethtool openvswitch-switch net-tools python3-pip

# Garante que os módulos de congestionamento Reno e Cubic estão carregados
# (no Linux, o cubic já vem como padrão; o reno geralmente já está embutido
# no kernel, sem precisar de módulo separado — isso só confirma e tenta
# carregar caso falte).
for algo in reno cubic; do
  modprobe "tcp_${algo}" 2>/dev/null || true
done

echo ""
echo "=== Setup concluído ==="
echo "--- Versões instaladas ---"
sudo mn --version 2>&1 | tail -1 || echo "mn: checar manualmente com 'sudo mn --version'"
iperf3 --version | head -1
ethtool --version
echo "--- Algoritmos de congestionamento disponíveis ---"
sysctl net.ipv4.tcp_available_congestion_control
