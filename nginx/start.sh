#!/bin/sh
set -eu
# Allow only supported algorithms; never copy arbitrary input into nginx config.
case "${LB_ALGORITHM:-round-robin}" in
  round-robin) LB_DIRECTIVE=''; W1=1; W2=1; W3=1 ;;
  weighted) LB_DIRECTIVE=''; W1=${BACKEND_1_WEIGHT:-3}; W2=${BACKEND_2_WEIGHT:-2}; W3=${BACKEND_3_WEIGHT:-1} ;;
  least-connections) LB_DIRECTIVE='least_conn;'; W1=1; W2=1; W3=1 ;;
  *) echo 'Unsupported LB_ALGORITHM' >&2; exit 1 ;;
esac
for weight in "$W1" "$W2" "$W3"; do
  case "$weight" in ''|*[!0-9]*|0*) echo 'Weights must be positive integers without leading zeros' >&2; exit 1;; esac
  if [ "${#weight}" -gt 3 ]; then echo 'Weights must be between 1 and 999' >&2; exit 1; fi
done
export LB_DIRECTIVE W1 W2 W3
# Explicit variable list preserves nginx runtime variables, e.g. $host.
envsubst '${LB_DIRECTIVE} ${W1} ${W2} ${W3}' < /opt/infraflow/default.conf.template > /etc/nginx/conf.d/default.conf
nginx -t
exec nginx -g 'daemon off;'
