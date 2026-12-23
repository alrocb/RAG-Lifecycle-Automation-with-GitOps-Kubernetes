#!/bin/bash
# Ejecuta kubectl en la máquina a través de SSM (no hay SSH ni API de Kubernetes abierta) y muestra
# el resultado. Uso: bash infra/kubectl.sh get pods -A
set -euo pipefail

ID=$(terraform -chdir="$(dirname "$0")/cluster" output -raw instance_id)
LINE="k3s kubectl $(printf '%q ' "$@")"
LINE=${LINE//\\/\\\\}   # escapa la línea para incluirla en el JSON
LINE=${LINE//\"/\\\"}
CMD=$(aws ssm send-command --instance-ids "$ID" --document-name AWS-RunShellScript \
  --parameters "{\"commands\":[\"$LINE\"]}" --query Command.CommandId --output text)
aws ssm wait command-executed --command-id "$CMD" --instance-id "$ID" 2>/dev/null || true
aws ssm get-command-invocation --command-id "$CMD" --instance-id "$ID" \
  --query '[StandardOutputContent,StandardErrorContent]' --output text
