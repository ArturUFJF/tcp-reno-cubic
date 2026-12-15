# Vagrantfile — VM do experimento TCP Reno vs TCP Cubic (Pessoa 1)
#
# Sobe UMA VM Ubuntu com Mininet, iperf3 e ethtool instalados. O
# Mininet cria a topologia virtual (h1, s1, h2) inteira dentro dessa
# única VM — não precisa de 3 VMs como em outros laboratórios.
#
# Por que VM e não WSL: o plano de trabalho avisa que o WSL pode não
# suportar bem o netem (usado para simular atraso/perda) nem o Open
# vSwitch. Uma VM Ubuntu "de verdade" evita esse risco.

Vagrant.configure("2") do |config|
  config.vm.box = "ubuntu/jammy64"
  config.vm.hostname = "net-lab"

  config.vm.provider "virtualbox" do |vb|
    vb.name = "tcp-reno-vs-cubic"
    vb.memory = 2048
    vb.cpus = 2
  end

  config.vm.provision "shell", path: "provision/setup.sh"
end
