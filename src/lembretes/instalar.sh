#!/usr/bin/env bash
# Lembretes do Pomar OS (o Lembretes do macOS) e o serviço de avisos. Idempotente.
#   /usr/local/bin/macbook-lembretes                                  o app
#   /usr/local/bin/macbook-lembretes-avisos                           o serviço (systemd --user, quase sem CPU)
#   /usr/local/share/pomar/lembretes/lembretes_dados.py               os dados (também lidos pelo widget da Central)
#   /usr/local/lib/systemd/user/macbook-lembretes-avisos.service      ligado para todos (systemctl --global)
#   /usr/local/share/applications/macbook-lembretes.desktop e o ícone em hicolor
# Os dados de cada usuário ficam em ~/.local/share/pomar/lembretes (não são apagados ao remover).
# Uso (root): instalar.sh [usuário]        instalar.sh --remover
set -euo pipefail
AQUI=$(cd "$(dirname "$0")" && pwd)
[ "$(id -u)" = 0 ] || { echo "ERRO: execute como root" >&2; exit 1; }
APPS=/usr/local/share/applications
ICO=/usr/local/share/icons/hicolor/scalable/apps
SRV=/usr/local/lib/systemd/user/macbook-lembretes-avisos.service
if [ "${1:-}" = --remover ]; then
  systemctl --global disable macbook-lembretes-avisos.service 2>/dev/null || true
  rm -rf /usr/local/bin/macbook-lembretes /usr/local/bin/macbook-lembretes-avisos /usr/local/share/pomar/lembretes \
         "$SRV" "$APPS/macbook-lembretes.desktop" "$ICO/macbook-lembretes.svg"
  update-desktop-database "$APPS" 2>/dev/null || true
  echo "lembretes: removido (os dados dos usuários ficam)"; exit 0
fi
install -Dm755 "$AQUI/lembretes.py" /usr/local/bin/macbook-lembretes
install -Dm755 "$AQUI/avisos.py" /usr/local/bin/macbook-lembretes-avisos
install -Dm644 "$AQUI/lembretes_dados.py" /usr/local/share/pomar/lembretes/lembretes_dados.py
install -Dm644 "$AQUI/macbook-lembretes-avisos.service" "$SRV"
install -Dm644 "$AQUI/macbook-lembretes.desktop" "$APPS/macbook-lembretes.desktop"
install -Dm644 "$AQUI/macbook-lembretes.svg" "$ICO/macbook-lembretes.svg"
python3 -m py_compile /usr/local/bin/macbook-lembretes /usr/local/bin/macbook-lembretes-avisos \
  /usr/local/share/pomar/lembretes/lembretes_dados.py
rm -rf /usr/local/bin/__pycache__
systemctl --global enable macbook-lembretes-avisos.service >/dev/null 2>&1 || echo "AVISO: serviço de avisos não ligado" >&2
gtk-update-icon-cache -q /usr/local/share/icons/hicolor 2>/dev/null || true
update-desktop-database "$APPS" 2>/dev/null || true
echo "lembretes: instalado"
