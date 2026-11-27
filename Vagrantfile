# -*- mode: ruby -*-
# vi: set ft=ruby :

# VM Debian 13 (trixie) pour le banc d'essai SOC, provider VMware (Fusion, arm64).
#   4 Go de RAM, disque principal de 50 Go, IP fixe 192.168.194.20
# Le reseau prive pose un adaptateur host-only 192.168.194.0/24 cote hote.
#
# Demarrage : vagrant up --provider vmware_desktop
# (VirtualBox etant installe, un simple `vagrant up` prendrait VirtualBox.)
Vagrant.configure("2") do |config|
  config.vm.box = "bento/debian-13"
  config.vm.hostname = "soc-debian13"

  config.vm.network "private_network", ip: "192.168.194.20"

  # Disque principal porte a 50 Go (taille appliquee VM eteinte).
  config.vm.disk :disk, size: "50GB", primary: true

  config.vm.provider "vmware_desktop" do |v|
    v.vmx["displayName"] = "soc-debian13"
    v.vmx["memsize"] = "4096"
    v.gui = false
    # Clone complet obligatoire : sans cela le disque de la box (partage entre
    # VM) est modifie au lieu d'etre redimensionne.
    v.linked_clone = false
  end
end
