#!/usr/bin/env python3
"""Avisos dos Lembretes: serviço pequeno da sessão (systemd --user, macbook-lembretes-avisos.service).

Dorme até o próximo aviso (no máximo 60 s, para acompanhar mudanças de relógio) e acorda também quando o arquivo
dos lembretes muda. Na hora, manda uma notificação pelo org.freedesktop.Notifications (a Central de Notificações
a guarda no histórico) com os botões "Concluído", "Adiar 15 min", "Adiar 1 hora" e "Amanhã"; clicar na
notificação abre o Lembretes no lembrete. Só QtCore e QtDBus: sem janelas, quase nada de memória e CPU.
Uso: macbook-lembretes-avisos [--uma-vez]
"""
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
for _p in (AQUI, '/usr/local/share/pomar/lembretes'):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import lembretes_dados as D           # noqa: E402
try:
    import som                        # comum/som.py: sons do sistema (Ajustes ▸ Som)
except ImportError:
    som = None

from PyQt5.QtCore import (QCoreApplication, QFileSystemWatcher, QMetaType, QObject, QProcess, QTimer, QVariant,  # noqa
                          pyqtSlot)
from PyQt5.QtDBus import QDBus, QDBusConnection, QDBusInterface, QDBusMessage  # noqa: E402

__version__ = '1.0.0'
SERVICO = 'org.freedesktop.Notifications'
CAMINHO = '/org/freedesktop/Notifications'
ACOES = ['default', 'Abrir', 'concluir', 'Concluído', 'adiar15', 'Adiar 15 min', 'adiar60', 'Adiar 1 hora',
         'amanha', 'Amanhã']


class Avisos(QObject):
    def __init__(self, loja=None, barramento=None):
        super().__init__()
        self.loja = loja or D.Loja()
        self.bus = barramento or QDBusConnection.sessionBus()
        self.abertas = {}                  # id da notificação → id do lembrete
        self.ag = D.Agendador(self.loja, self.notificar)
        self.timer = QTimer(self, singleShot=True)
        self.timer.timeout.connect(self.verificar)
        self.vigia = QFileSystemWatcher([self.loja.pasta], self)
        self.vigia.directoryChanged.connect(lambda *_: self.timer.start(300))
        self.bus.connect(SERVICO, CAMINHO, SERVICO, 'ActionInvoked', self.acao)
        self.bus.connect(SERVICO, CAMINHO, SERVICO, 'NotificationClosed', self.fechou)

    def verificar(self):
        try:
            seg = self.ag.verificar()
        except Exception as e:                  # arquivo em uso, disco cheio...: tenta de novo daqui a pouco
            print('avisos:', e, file=sys.stderr)
            seg = 30
        self.timer.start(seg * 1000)
        return seg

    @staticmethod
    def _tipado(valor, tipo):
        """QVariant com o tipo certo do D-Bus (o PyQt mandaria uint como int e a lista de textos como av)."""
        v = QVariant(valor)
        v.convert(tipo)
        return v

    def notificar(self, l, chave):
        titulo, corpo = D.texto_aviso(l, chave)
        if som is not None:     # o som do lembrete (respeita o Não Perturbe)
            som.tocar('reminder-due', notificacao=True)
        dicas = {'desktop-entry': 'macbook-lembretes', 'category': 'reminder'}
        i = QDBusInterface(SERVICO, CAMINHO, SERVICO, self.bus)
        r = i.callWithArgumentList(QDBus.Block, 'Notify', [
            'Lembretes', self._tipado(0, QMetaType.UInt), 'macbook-lembretes', titulo, corpo,
            self._tipado(ACOES, QMetaType.QStringList), dicas, self._tipado(0, QMetaType.Int)])
        if r.type() == QDBusMessage.ReplyMessage and r.arguments():
            self.abertas[int(r.arguments()[0])] = l['id']
        else:
            print('avisos: Notify falhou:', r.errorMessage(), file=sys.stderr)

    @pyqtSlot(QDBusMessage)
    def acao(self, msg):
        a = msg.arguments()
        if len(a) < 2:
            return
        nid, acao = int(a[0]), str(a[1])
        ident = self.abertas.get(nid)
        if not ident:
            return
        self.responder(ident, acao)
        self._fechar(nid)

    def responder(self, ident, acao):
        if acao == 'concluir':
            self.loja.concluir(ident, True)
        elif acao in ('adiar15', 'adiar60', 'amanha'):
            self.loja.adiar(ident, acao)
        elif acao == 'default':
            QProcess.startDetached('macbook-lembretes', ['--mostrar', ident])
        self.timer.start(300)

    def _fechar(self, nid):
        self.abertas.pop(nid, None)
        i = QDBusInterface(SERVICO, CAMINHO, SERVICO, self.bus)
        i.callWithArgumentList(QDBus.NoBlock, 'CloseNotification', [self._tipado(nid, QMetaType.UInt)])

    @pyqtSlot(QDBusMessage)
    def fechou(self, msg):
        a = msg.arguments()
        if a:
            self.abertas.pop(int(a[0]), None)


def main():
    if '--version' in sys.argv:
        print(f'macbook-lembretes-avisos {__version__}')
        return
    app = QCoreApplication(sys.argv)
    av = Avisos()
    if '--uma-vez' in sys.argv:
        av.ag.verificar()
        return
    QTimer.singleShot(0, av.verificar)
    sys.exit(app.exec_())


if __name__ == '__main__':
    main()
