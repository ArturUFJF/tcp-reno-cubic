# Análise Experimental de Desempenho: TCP Reno vs. TCP Cubic

Comparação experimental de vazão (*throughput*) e retransmissões entre os algoritmos de controle de congestionamento **TCP Reno** e **TCP Cubic** em um ambiente controlado de emulação de rede utilizando **Mininet** e **iperf3**.

## Visão Geral do Experimento

Foram avaliados 9 cenários combinando atraso de propagação e taxa de perda de pacotes no enlace gargalo (`s1-h2`), com 3 repetições por configuração, totalizando **54 execuções experimentais**:

- **Algoritmos:** `reno` e `cubic`
- **Atraso unidirecional (`s1-h2`):** `10 ms`, `50 ms` e `100 ms` ($\text{RTT} \approx 20\text{ ms}$, $100\text{ ms}$ e $200\text{ ms}$)
- **Taxa de perda unidirecional (`s1-h2`):** `0,01%`, `0,1%` e `1%`
- **Parâmetros fixos:** banda de `100 Mbit/s`, fila `max_queue_size` de `3000` pacotes, medição de `30 s` após `5 s` de aquecimento descartados (`-O 5`)
- **Controles de isolamento:** desativação de cache de métricas TCP (`net.ipv4.tcp_no_metrics_save=1`) e de *offloading* de rede (`TSO`, `GSO` e `GRO` via `ethtool -K`)

## Estrutura do Repositório

```text
.
├── Vagrantfile             # Definição da VM Ubuntu dedicada (VirtualBox)
├── provision/              # Scripts de provisionamento (Mininet, iperf3, ethtool, OVS)
├── GUIA_INSTALACAO.md      # Passo a passo de instalação da VM e validação manual da topologia
├── topo.py                 # Topologia Mininet (h1 - s1 - h2) com enlace s1-h2 parametrizado
├── run.py                  # Automação das 54 execuções iperf3 e consolidação dos dados
├── plot.py                 # Agregação estatística e geração dos gráficos comparativos
├── resultados/             # Saídas brutas (.json) do iperf3 e tabela consolidada (resultados.csv)
├── figuras/                # Resumo estatístico (resumo.csv) e gráficos de vazão e retransmissões
└── relatorio/              # Relatório final em PDF e código-fonte LaTeX
