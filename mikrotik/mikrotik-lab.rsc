# MikroTik Lab (Sanitized Export) - RB941-2nD / RouterOS 6.49.18
# software id = <REDACTED>
# model = RB941-2nD
# serial number = <REDACTED>
#
# Catatan: Alamat IP & identifier jaringan kantor telah disamarkan untuk repo publik.
# Aturan Zero-Trust APP-DMZ (vnet30) -> MGMT (10.10.10.0/24) diterapkan di CT 100 (iptables FORWARD).

/interface bridge
add name=bridge-lab vlan-filtering=yes
/interface vlan
add interface=bridge-lab name=vlan10-mgmt vlan-id=10
add disabled=yes interface=bridge-lab name=vlan20-core vlan-id=20
add disabled=yes interface=bridge-lab name=vlan30-dmz vlan-id=30
/ip pool
add name=dhcp_pool0 ranges=10.10.10.51-10.10.10.100
add name=dhcp_pool1 ranges=10.10.20.50-10.10.20.100
add name=dhcp_pool2 ranges=10.10.30.50-10.10.30.100
/ip dhcp-server
add address-pool=dhcp_pool0 disabled=no interface=vlan10-mgmt name=dhcp1
add address-pool=dhcp_pool1 disabled=yes interface=vlan20-core name=dhcp2
add address-pool=dhcp_pool2 disabled=yes interface=vlan30-dmz name=dhcp3
/interface bridge port
add bridge=bridge-lab interface=ether2 pvid=10
add bridge=bridge-lab interface=ether3 pvid=10
add bridge=bridge-lab interface=ether4 pvid=10
/interface bridge vlan
add bridge=bridge-lab tagged=ether3,ether4,bridge-lab vlan-ids=20
add bridge=bridge-lab tagged=bridge-lab untagged=ether2,ether3,ether4 \
    vlan-ids=10
add bridge=bridge-lab tagged=ether3,ether4,bridge-lab vlan-ids=30
/ip address
add address=<OFFICE_CONFLICT_IP>/24 comment=WAN-KANTOR disabled=yes interface=ether1 \
    network=<OFFICE_LAN_NETWORK>
add address=10.10.10.1/24 interface=vlan10-mgmt network=10.10.10.0
add address=10.10.20.1/24 disabled=yes interface=vlan20-core network=10.10.20.0
add address=10.10.30.1/24 disabled=yes interface=vlan30-dmz network=10.10.30.0
/ip dhcp-client
add disabled=no interface=ether1
/ip dhcp-server network
add address=10.10.10.0/24 gateway=10.10.10.1
add address=10.10.20.0/24 gateway=10.10.20.1
add address=10.10.30.0/24 gateway=10.10.30.1
/ip dns
set allow-remote-requests=yes servers=8.8.8.8,1.1.1.1
/ip firewall address-list
add address=192.168.0.0/16 list=PRIVATE_OFFICE
add address=172.16.0.0/12 list=PRIVATE_OFFICE
add address=10.0.0.0/8 list=PRIVATE_OFFICE
/ip firewall filter
add action=accept chain=forward comment=allow-established connection-state=\
    established,related
add action=drop chain=forward comment=blok-lab-ke-kantor dst-address-list=\
    PRIVATE_OFFICE out-interface=ether1
# Nonaktif karena vlan30-dmz digantikan Proxmox SDN VXLAN (vnet30); blokir DMZ->MGMT dipindah ke CT 100
add action=drop chain=forward comment=blok-DMZ-ke-MGMT disabled=yes \
    in-interface=vlan30-dmz out-interface=vlan10-mgmt
/ip firewall nat
add action=masquerade chain=srcnat out-interface=ether1
add action=dst-nat chain=dstnat dst-port=51820 in-interface=ether1 protocol=\
    udp to-addresses=10.10.10.10 to-ports=51820
/ip route
add disabled=yes distance=1 gateway=<OFFICE_GW>
add comment="SDN vnet20" distance=1 dst-address=10.10.20.0/24 gateway=\
    10.10.10.10
add comment="SDN vnet30" distance=1 dst-address=10.10.30.0/24 gateway=\
    10.10.10.10
add distance=1 dst-address=10.10.99.0/24 gateway=10.10.10.10
/system clock
set time-zone-name=Asia/Jakarta
/system identity
set name=MikroTik-Lab
