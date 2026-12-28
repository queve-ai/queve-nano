#!/bin/sh
# Runs before Keycloak: a self-signed certificate for the network of the
# containers, because the chat only signs people in over HTTPS.
set -eu

if [ ! -f /ca/keycloak.crt ]; then
  openssl req -x509 -newkey rsa:2048 -nodes -days 3650 -subj /CN=keycloak \
    -addext subjectAltName=DNS:keycloak -keyout /tls/keycloak.key -out /tls/keycloak.crt
  chown 1000 /tls/keycloak.key
  cp /tls/keycloak.crt /ca/keycloak.crt
fi
