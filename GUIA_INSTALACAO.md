# Guia de Instalação — Ambiente e Topologia (Pessoa 1)

Parte do trabalho "TCP Reno vs TCP Cubic". Esse guia cobre: preparar a
VM Linux, instalar Mininet/iperf3/ethtool, e validar a topologia
(`topo.py`) com `ping` e `tc -s qdisc`, conforme pedido no plano.

## Por que uma VM, e não WSL

O plano de trabalho avisa: *"WSL: o kernel pode não suportar `netem`
ou o Open vSwitch. Prefiram uma VM Ubuntu."* — e é exatamente isso que
esse guia monta: uma VM Ubuntu real via VirtualBox, não o WSL do
Windows.

## 1. Pré-requisitos (instalar no Windows, fora da VM)

- **VirtualBox** → virtualbox.org/wiki/Downloads
- **Vagrant** → developer.hashicorp.com/vagrant/downloads

Confirma no PowerShell:
```powershell
vagrant --version
vboxmanage --version
```

## 2. Subir a VM

Na pasta deste projeto (onde está o `Vagrantfile`):
```powershell
vagrant up
```

Primeira vez demora alguns minutos (baixa a imagem Ubuntu + instala
Mininet, iperf3, ethtool e Open vSwitch). Quando o prompt voltar
livre, a VM está pronta.

## 3. Entrar na VM

```powershell
vagrant ssh
```

A pasta do projeto (com `topo.py` já dentro) é sincronizada
automaticamente para `/vagrant` dentro da VM. Então:
```bash
cd /vagrant
ls
```
deve mostrar o `topo.py`.

## 4. Validar a instalação

Ainda dentro da VM:
```bash
mn --version
iperf3 --version
ethtool --version
sysctl net.ipv4.tcp_available_congestion_control
```
O último comando deve listar `reno` e `cubic` entre os algoritmos
disponíveis — se faltar algum, veja a seção "Riscos" do plano de
trabalho (carregar o módulo do kernel correspondente).

## 5. Validar a topologia (o que você precisa rodar manualmente)

Essa parte precisa ser feita por você, direto no terminal da VM —
são justamente os passos que o plano pede para confirmar que o atraso
e a perda estão sendo aplicados de verdade.

**a) Suba a topologia com um cenário de teste** (ex.: 10ms de atraso,
0,01% de perda):
```bash
sudo python3 /vagrant/topo.py --atraso 10 --perda 0.01
```
Isso abre a CLI do Mininet (`mininet>`), com a rede já no ar.

**b) Valide o atraso com `ping`** — dentro da CLI do Mininet:
```
mininet> h1 ping -c 10 h2
```
Com atraso de 10ms configurado nas duas pontas do enlace, o RTT
médio esperado é por volta de **20ms** (não exatamente 20 — a rede
real sempre acrescenta uma variação pequena, mas deve ficar na faixa).

**c) Valide a perda e a fila com `tc -s qdisc`** — ainda na CLI:
```
mininet> h2 tc -s qdisc show dev h2-eth0
mininet> s1 tc -s qdisc show dev s1-eth2
```
Na saída, procure a linha com `loss 0.01%` (ou o valor que você
passou) e confirme que o `limit` da fila bate com os 3000 pacotes
configurados.

**d) Saia e encerre a rede:**
```
mininet> exit
```
O script chama `net.stop()` sozinho ao sair da CLI.

**e) Repita o teste com outros valores**, pelo menos um de cada
extremo do experimento, para ter confiança de que a função escala
direito:
```bash
sudo python3 /vagrant/topo.py --atraso 100 --perda 1
```

## 6. Se algo travar (limpeza)

Se uma execução for interrompida no meio (Ctrl+C, erro, etc.), o
Mininet pode deixar namespaces de rede "presos". Antes de tentar de
novo:
```bash
sudo mn -c
```

## 7. Quando terminar

Depois de validar os cenários, suba o `topo.py` (e este guia) para o
repositório do grupo, e avisa o pessoal — conforme a tabela do plano,
a Pessoa 2 só consegue testar o `run.py` depois que o `topo.py`
estiver validado e disponível.
