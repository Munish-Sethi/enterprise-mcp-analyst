#!/bin/bash

echo "Waiting for network availability..."
sleep 5  # Give some time for the network to be ready

# For now just run the folder create command and mount 
# Directly from Terminal remmeber to firstdo P2S VPN 
# Check if the /mnt/azure directory exists, create it if not
if [ ! -d "/mnt/azure" ]; then
   echo "Creating /mnt/azure directory..."
   sudo mkdir -p /mnt/azure
   sleep 2
fi
#if [ ! -d "/mnt/ukgnonprod" ]; then
#   echo "Creating /mnt/ukgnonprod directory..."
#   sudo mkdir -p /mnt/ukgnonprod
#fi
#if [ ! -d "/mnt/ukg" ]; then
#   echo "Creating /mnt/ukg directory..."
#   sudo mkdir -p /mnt/ukg
#fi
# Mount the Azure File Share using CIFS
echo "Mounting Azure and On Prem File Share..."
sudo mount -t cifs "//${azure_file_share_host}/${azure_file_share_name}" "/mnt/azure" -o vers=3.0,username="${azure_file_share_user_name}",password="${azure_file_share_password}",dir_mode=0777,file_mode=0777,sec=ntlmssp -o nosharesock

# Mount the UKG Non Production File Share using CIFS
# Cannot mount in ACI On prep file shares can only do the same on local Dev container
#sudo mount -t cifs "//${ukg_file_server}/UKG-NonProduction" /mnt/ukgnonprod -o username="${ukg_fs_username}",password="${ukg_fs_userpassword}",domain="${ukg_fs_userdomain}",vers=2.0,file_mode=0777,dir_mode=0777,sec=ntlmssp -o nosharesock
# Mount the UKG Production File Share using CIFS
#sudo mount -t cifs "//${ukg_file_server}/UKG-Production" /mnt/ukg -o username="${ukg_fs_username}",password="${ukg_fs_userpassword}",domain="${ukg_fs_userdomain}",vers=2.0,file_mode=0777,dir_mode=0777,sec=ntlmssp -o nosharesock