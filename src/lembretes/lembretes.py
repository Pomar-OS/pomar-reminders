#!/usr/bin/env python3
"""Lembretes: o app Lembretes do macOS.

- Barra lateral: listas inteligentes em blocos (Hoje, Agendados, Todos, Sinalizados, Concluídos) com contagem e
  cor, "Minhas Listas" com cor e ícone (escolhidos em Mostrar Informações da Lista) e as etiquetas (#casa).
- Lista: círculo para concluir, título, notas, data e hora (vermelha se atrasada), prioridade (! !! !!!),
  bandeira, etiquetas, subtarefas (⌘] / ⌘[), repetição e aviso antecipado; ⓘ abre os detalhes.
- "Adicionar Lembrete" entende datas em português enquanto se digita: "amanhã às 10h", "sexta", "dia 5",
  "toda segunda", "!!" e "#etiqueta" (lembretes_dados.interpretar).
- Os avisos (com Concluído e Adiar) são do serviço macbook-lembretes-avisos; os dados são os mesmos do widget
  Lembretes da Central de Notificações (~/.local/share/pomar/lembretes/lembretes.json).
Uso: macbook-lembretes [--mostrar <id>] [--lista <id|hoje|agendados|...>]
"""
import json
import os
import sys
from datetime import date, datetime, timedelta

AQUI = os.path.dirname(os.path.abspath(__file__))
for _p in (AQUI, '/usr/local/share/pomar/lembretes', os.path.join(AQUI, '..', 'comum')):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import lembretes_dados as D           # noqa: E402

try:
    import macmenu
except ImportError:
    macmenu = None

from PyQt5.QtCore import QEvent, QFileSystemWatcher, QPointF, QRectF, QSize, QTimer, Qt, pyqtSignal  # noqa: E402
from PyQt5.QtGui import (QColor, QFont, QFontMetrics, QIcon, QKeySequence, QPainter, QPainterPath,  # noqa: E402
                         QPalette, QPen, QPixmap, QPolygonF)
from PyQt5.QtNetwork import QLocalServer, QLocalSocket   # noqa: E402
from PyQt5.QtWidgets import (QAction, QApplication, QCheckBox, QComboBox, QDateEdit, QDialog,  # noqa: E402
                             QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMenu,
                             QMessageBox, QScrollArea, QSpinBox, QSplitter, QTextEdit, QTimeEdit, QVBoxLayout,
                             QWidget)

__version__ = '1.0.0'
APP_ID = 'macbook-lembretes'
APP_NOME = 'Lembretes'
AZUL = QColor('#0A84FF')
VERMELHO = QColor('#FF3B30')
LARANJA = QColor('#FF9500')
CFG_DIR = os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config')
APARENCIA = os.path.join(CFG_DIR, 'macbook-aparencia')
CONFIG = os.path.join(CFG_DIR, 'macbook-lembretes.json')
ANTES = [(None, 'Nenhum'), (5, '5 minutos antes'), (15, '15 minutos antes'), (30, '30 minutos antes'),
         (60, '1 hora antes'), (120, '2 horas antes'), (1440, '1 dia antes'), (2880, '2 dias antes')]
PRIORIDADES = ['Nenhuma', 'Baixa', 'Média', 'Alta']


def servidor():
    return os.environ.get('MACBOOK_LEMBRETES_SERVIDOR') or f'{APP_ID}-{os.getuid()}'


def tema_escuro():
    v = os.environ.get('MACBOOK_APARENCIA', '').strip()
    if v in ('claro', 'escuro'):
        return v == 'escuro'
    try:
        with open(APARENCIA) as f:
            return f.read().strip() == 'escuro'
    except OSError:
        app = QApplication.instance()
        return bool(app) and app.palette().color(QPalette.Window).lightness() < 128


def cores():
    e = tema_escuro()
    c = dict(fundo='#1e1e1e', lateral='#2b2a2d', bloco='#3a393c', texto='#f2f2f4', sub='#98989d',
             fraco='#5c5c60', linha='#38383a', sel='#3a3a3d', campo='#3a393c', selbloco='#0A84FF') if e else \
        dict(fundo='#ffffff', lateral='#e9e7ea', bloco='#ffffff', texto='#1c1c1e', sub='#8a8a8e',
             fraco='#c7c7cc', linha='#e5e5ea', sel='#ebebef', campo='#dcdadd', selbloco='#0A84FF')
    return {k: QColor(v) for k, v in c.items()}


def css(c):
    return f'rgba({c.red()},{c.green()},{c.blue()},{c.alphaF():.3f})'


def paleta(escuro):
    p = QPalette()
    c = cores()
    for papel, k in ((QPalette.Window, 'fundo'), (QPalette.Base, 'fundo'), (QPalette.AlternateBase, 'sel'),
                     (QPalette.Button, 'bloco'), (QPalette.ToolTipBase, 'bloco')):
        p.setColor(papel, c[k])
    for papel in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText, QPalette.ToolTipText):
        p.setColor(papel, c['texto'])
    p.setColor(QPalette.PlaceholderText, c['sub'])
    p.setColor(QPalette.Highlight, QColor('#3f638b') if escuro else QColor('#b3d7ff'))
    p.setColor(QPalette.HighlightedText, QColor('#ffffff') if escuro else QColor('#000000'))
    p.setColor(QPalette.Link, AZUL)
    return p


def cor_lista(lista):
    return QColor(D.COR.get((lista or {}).get('cor'), '#0A84FF'))


def fonte(px, peso=QFont.Normal):
    f = QFont()
    f.setPixelSize(px)
    f.setWeight(peso)
    return f


# ---------------------------------------------------------------- símbolos desenhados

def glifo(p, nome, r, cor, larg=1.6):
    """Desenha um símbolo dentro do retângulo r (QRectF), com a cor dada. Traço fino, no estilo SF Symbols."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    cor = QColor(cor)
    caneta = QPen(cor, larg * r.width() / 18, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(caneta)
    p.setBrush(Qt.NoBrush)
    x, y, w, h = r.x(), r.y(), r.width(), r.height()
    P = lambda a, b: QPointF(x + a * w, y + b * h)        # noqa: E731
    cheio = lambda: (p.setBrush(cor), p.setPen(Qt.NoPen))  # noqa: E731
    if nome == 'lista':
        cheio()
        for k in (0.28, 0.5, 0.72):
            p.drawEllipse(P(0.22, k), w * 0.07, h * 0.07)
            p.drawRoundedRect(QRectF(x + 0.36 * w, y + (k - 0.045) * h, 0.44 * w, 0.09 * h), 0.04 * w, 0.04 * w)
    elif nome == 'estrela':
        cheio()
        pts = []
        import math
        for k in range(10):
            a = -math.pi / 2 + k * math.pi / 5
            rr = 0.4 if k % 2 == 0 else 0.17
            pts.append(P(0.5 + rr * math.cos(a), 0.53 + rr * math.sin(a)))
        p.drawPolygon(QPolygonF(pts))
    elif nome == 'coracao':
        cheio()
        c = QPainterPath(P(0.5, 0.82))
        c.cubicTo(P(0.05, 0.52), P(0.12, 0.14), P(0.5, 0.33))
        c.cubicTo(P(0.88, 0.14), P(0.95, 0.52), P(0.5, 0.82))
        p.drawPath(c)
    elif nome == 'casa':
        cheio()
        p.drawPolygon(QPolygonF([P(0.5, 0.17), P(0.86, 0.5), P(0.76, 0.5), P(0.76, 0.82), P(0.58, 0.82),
                                 P(0.58, 0.62), P(0.42, 0.62), P(0.42, 0.82), P(0.24, 0.82), P(0.24, 0.5),
                                 P(0.14, 0.5)]))
    elif nome == 'carrinho':
        p.drawPolyline(QPolygonF([P(0.12, 0.22), P(0.24, 0.22), P(0.34, 0.64), P(0.78, 0.64), P(0.86, 0.34),
                                  P(0.28, 0.34)]))
        cheio()
        p.drawEllipse(P(0.38, 0.79), w * 0.07, h * 0.07)
        p.drawEllipse(P(0.72, 0.79), w * 0.07, h * 0.07)
    elif nome == 'maleta':
        cheio()
        p.drawRoundedRect(QRectF(x + 0.14 * w, y + 0.34 * h, 0.72 * w, 0.48 * h), 0.08 * w, 0.08 * w)
        p.setPen(QPen(cor, 0.08 * w))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(x + 0.36 * w, y + 0.2 * h, 0.28 * w, 0.2 * h), 0.05 * w, 0.05 * w)
    elif nome == 'livro':
        cheio()
        p.drawRoundedRect(QRectF(x + 0.22 * w, y + 0.16 * h, 0.56 * w, 0.68 * h), 0.06 * w, 0.06 * w)
        p.setBrush(QColor(0, 0, 0, 60))
        p.drawRect(QRectF(x + 0.3 * w, y + 0.16 * h, 0.06 * w, 0.68 * h))
    elif nome == 'presente':
        cheio()
        p.drawRect(QRectF(x + 0.18 * w, y + 0.44 * h, 0.64 * w, 0.4 * h))
        p.drawRect(QRectF(x + 0.13 * w, y + 0.32 * h, 0.74 * w, 0.14 * h))
        p.setPen(QPen(cor, 0.07 * w))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(P(0.38, 0.24), w * 0.11, h * 0.08)
        p.drawEllipse(P(0.62, 0.24), w * 0.11, h * 0.08)
    elif nome == 'aviao':
        cheio()
        p.drawPolygon(QPolygonF([P(0.5, 0.1), P(0.56, 0.38), P(0.9, 0.56), P(0.9, 0.64), P(0.56, 0.55),
                                 P(0.55, 0.76), P(0.66, 0.86), P(0.34, 0.86), P(0.45, 0.76), P(0.44, 0.55),
                                 P(0.1, 0.64), P(0.1, 0.56), P(0.44, 0.38)]))
    elif nome == 'musica':
        cheio()
        p.drawEllipse(P(0.33, 0.74), w * 0.12, h * 0.1)
        p.drawEllipse(P(0.71, 0.66), w * 0.12, h * 0.1)
        p.setPen(QPen(cor, 0.08 * w, Qt.SolidLine, Qt.FlatCap, Qt.MiterJoin))
        p.setBrush(Qt.NoBrush)
        p.drawPolyline(QPolygonF([P(0.43, 0.74), P(0.43, 0.24), P(0.81, 0.16), P(0.81, 0.66)]))
    elif nome == 'sino':
        cheio()
        c = QPainterPath(P(0.18, 0.72))
        c.cubicTo(P(0.3, 0.6), P(0.24, 0.2), P(0.5, 0.18))
        c.cubicTo(P(0.76, 0.2), P(0.7, 0.6), P(0.82, 0.72))
        c.closeSubpath()
        p.drawPath(c)
        p.drawEllipse(P(0.5, 0.8), w * 0.08, h * 0.07)
    elif nome == 'bandeira':
        cheio()
        p.drawPolygon(QPolygonF([P(0.28, 0.16), P(0.8, 0.16), P(0.68, 0.36), P(0.8, 0.56), P(0.34, 0.56),
                                 P(0.34, 0.86), P(0.24, 0.86), P(0.24, 0.16)]))
    elif nome == 'bandeira-linha':
        p.drawPolyline(QPolygonF([P(0.3, 0.88), P(0.3, 0.14)]))
        p.drawPolygon(QPolygonF([P(0.3, 0.16), P(0.82, 0.16), P(0.7, 0.36), P(0.82, 0.56), P(0.3, 0.56)]))
    elif nome == 'calendario':
        cheio()
        c = QPainterPath()
        c.addRoundedRect(QRectF(x + 0.16 * w, y + 0.2 * h, 0.68 * w, 0.64 * h), 0.1 * w, 0.1 * w)
        f = QPainterPath()
        f.addRect(QRectF(x + 0.24 * w, y + 0.4 * h, 0.52 * w, 0.36 * h))
        p.drawPath(c.subtracted(f))
        for cx in (0.36, 0.5, 0.64):
            for cy in (0.5, 0.64):
                p.drawEllipse(P(cx, cy), w * 0.035, h * 0.035)
    elif nome == 'hoje':
        cheio()
        c = QPainterPath()
        c.addRoundedRect(QRectF(x + 0.16 * w, y + 0.2 * h, 0.68 * w, 0.64 * h), 0.1 * w, 0.1 * w)
        f = QPainterPath()
        f.addRect(QRectF(x + 0.24 * w, y + 0.4 * h, 0.52 * w, 0.36 * h))
        p.drawPath(c.subtracted(f))
        p.setPen(cor)
        p.setFont(fonte(max(6, int(h * 0.3)), QFont.Bold))
        p.drawText(QRectF(x, y + 0.38 * h, w, 0.4 * h), Qt.AlignCenter, str(date.today().day))
    elif nome == 'bandeja':
        cheio()
        c = QPainterPath()
        c.addRoundedRect(QRectF(x + 0.16 * w, y + 0.22 * h, 0.68 * w, 0.6 * h), 0.12 * w, 0.12 * w)
        f = QPainterPath()
        f.moveTo(P(0.25, 0.32))
        f.lineTo(P(0.75, 0.32))
        f.lineTo(P(0.75, 0.55))
        f.lineTo(P(0.62, 0.55))
        f.lineTo(P(0.58, 0.63))
        f.lineTo(P(0.42, 0.63))
        f.lineTo(P(0.38, 0.55))
        f.lineTo(P(0.25, 0.55))
        f.closeSubpath()
        p.drawPath(c.subtracted(f))
    elif nome == 'visto':
        p.setPen(QPen(cor, 0.12 * w, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPolyline(QPolygonF([P(0.26, 0.52), P(0.43, 0.68), P(0.75, 0.33)]))
    elif nome == 'mais':
        p.drawLine(P(0.5, 0.2), P(0.5, 0.8))
        p.drawLine(P(0.2, 0.5), P(0.8, 0.5))
    elif nome == 'info':
        p.drawEllipse(r.adjusted(w * 0.1, h * 0.1, -w * 0.1, -h * 0.1))
        p.drawLine(P(0.5, 0.46), P(0.5, 0.7))
        cheio()
        p.drawEllipse(P(0.5, 0.32), w * 0.055, h * 0.055)
    elif nome == 'repetir':
        p.drawArc(r.adjusted(w * 0.18, h * 0.18, -w * 0.18, -h * 0.18), 30 * 16, 280 * 16)
        cheio()
        p.drawPolygon(QPolygonF([P(0.86, 0.22), P(0.86, 0.48), P(0.62, 0.36)]))
    elif nome == 'busca':
        p.drawEllipse(QRectF(x + 0.16 * w, y + 0.16 * h, 0.5 * w, 0.5 * h))
        p.drawLine(P(0.6, 0.6), P(0.84, 0.84))
    elif nome == 'lateral':
        p.drawRoundedRect(r.adjusted(w * 0.1, h * 0.2, -w * 0.1, -h * 0.2), w * 0.1, w * 0.1)
        p.drawLine(P(0.38, 0.2), P(0.38, 0.8))
    p.restore()


def simbolo(nome, cor, tam=18, fundo=None):
    """QPixmap (2x) de um símbolo; com `fundo`, dentro de um círculo daquela cor (o ícone das listas)."""
    px = QPixmap(tam * 2, tam * 2)
    px.setDevicePixelRatio(2)
    px.fill(Qt.transparent)
    p = QPainter(px)
    p.setRenderHint(QPainter.Antialiasing)
    r = QRectF(0, 0, tam, tam)
    if fundo is not None:
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(fundo))
        p.drawEllipse(r)
        r = r.adjusted(tam * 0.17, tam * 0.17, -tam * 0.17, -tam * 0.17)
    glifo(p, nome, r, cor)
    p.end()
    return px


def icone_app(tam=64):
    """Ícone do app: folha branca com três círculos coloridos e linhas, como o do macOS."""
    px = QPixmap(tam, tam)
    px.fill(Qt.transparent)
    p = QPainter(px)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor('#fbfbfd'))
    p.drawRoundedRect(QRectF(tam * 0.06, tam * 0.06, tam * 0.88, tam * 0.88), tam * 0.2, tam * 0.2)
    for i, c in enumerate(('#0A84FF', '#FF3B30', '#FF9500')):
        yy = tam * (0.28 + i * 0.22)
        p.setPen(QPen(QColor(c), tam * 0.035))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(tam * 0.27, yy), tam * 0.07, tam * 0.07)
        p.setPen(QPen(QColor('#c7c7cc'), tam * 0.03, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(tam * 0.42, yy), QPointF(tam * 0.8, yy))
    p.end()
    return QIcon(px)


# ---------------------------------------------------------------- barra lateral (desenhada)

class Lateral(QWidget):
    """Blocos das listas inteligentes, Minhas Listas e Etiquetas. Tudo desenhado aqui; `escolheu(chave)`."""
    escolheu = pyqtSignal(object)
    menu_lista = pyqtSignal(str, object)
    nova_lista = pyqtSignal()
    PASSO_LISTA = 34

    def __init__(self, loja):
        super().__init__()
        self.loja = loja
        self.atual = 'hoje'
        self.setMouseTracking(True)
        self.alvos = []

    def _layout(self):
        """[(QRectF, tipo, chave)] e a altura total."""
        w = self.width()
        alvos = []
        y, m, g = 8, 10, 8
        lw = (w - 2 * m - g) / 2
        for i, (k, _, _) in enumerate(D.INTELIGENTES):
            col, lin = i % 2, i // 2
            alvos.append((QRectF(m + col * (lw + g), y + lin * (66 + g), lw, 66), 'bloco', k))
        y += 3 * (66 + g) + 10
        alvos.append((QRectF(m, y, w - 2 * m, 22), 'titulo', 'Minhas Listas'))
        y += 26
        for x in self.loja.listas():
            alvos.append((QRectF(m - 4, y, w - 2 * m + 8, self.PASSO_LISTA), 'lista', x['id']))
            y += self.PASSO_LISTA
        tags = self.loja.etiquetas()
        if tags:
            y += 12
            alvos.append((QRectF(m, y, w - 2 * m, 22), 'titulo', 'Etiquetas'))
            y += 28
            x0, fm = m, QFontMetrics(fonte(12))
            for t in tags:
                tw = fm.horizontalAdvance('#' + t) + 20
                if x0 + tw > w - m and x0 > m:
                    x0, y = m, y + 30
                alvos.append((QRectF(x0, y, tw, 24), 'tag', '#' + t))
                x0 += tw + 6
            y += 30
        return alvos, y + 8

    def sizeHint(self):
        return QSize(250, self._layout()[1])

    def atualizar(self):
        self.setMinimumHeight(int(self._layout()[1]))
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = cores()
        p.fillRect(self.rect(), c['lateral'])
        self.alvos, _ = self._layout()
        hoje = date.today()
        for r, tipo, k in self.alvos:
            if tipo == 'bloco':
                nome, cor = next((n, QColor(cc)) for kk, n, cc in D.INTELIGENTES if kk == k)
                if tema_escuro() and k == 'todos':
                    cor = QColor('#8e8e93')
                sel = k == self.atual
                p.setPen(Qt.NoPen)
                p.setBrush(cor if sel else c['bloco'])
                p.drawRoundedRect(r, 10, 10)
                ic = {'hoje': 'hoje', 'agendados': 'calendario', 'todos': 'bandeja', 'sinalizados': 'bandeira',
                      'concluidos': 'visto'}[k]
                p.setBrush(QColor('white') if sel else cor)
                p.drawEllipse(QRectF(r.x() + 9, r.y() + 9, 26, 26))
                glifo(p, ic, QRectF(r.x() + 11, r.y() + 11, 22, 22), cor if sel else QColor('white'))
                p.setPen(QColor('white') if sel else c['texto'])
                p.setFont(fonte(22, QFont.Bold))
                if k != 'concluidos':
                    p.drawText(r.adjusted(0, 6, -12, 0), Qt.AlignRight | Qt.AlignTop,
                               str(self.loja.contagem(k, hoje)))
                p.setPen(QColor('white') if sel else c['sub'])
                p.setFont(fonte(13, QFont.DemiBold))
                p.drawText(r.adjusted(11, 0, -8, -8), Qt.AlignLeft | Qt.AlignBottom, nome)
            elif tipo == 'titulo':
                p.setPen(c['sub'])
                p.setFont(fonte(11, QFont.Bold))
                p.drawText(r, Qt.AlignLeft | Qt.AlignVCenter, k)
                if k == 'Minhas Listas':
                    pass
            elif tipo == 'lista':
                x = self.loja.lista(k)
                if k == self.atual:
                    p.setPen(Qt.NoPen)
                    p.setBrush(c['sel'] if not self.hasFocus() else QColor(10, 132, 255, 60))
                    p.drawRoundedRect(r, 7, 7)
                cor = cor_lista(x)
                p.setPen(Qt.NoPen)
                p.setBrush(cor)
                p.drawEllipse(QRectF(r.x() + 6, r.y() + 5, 24, 24))
                glifo(p, x['icone'], QRectF(r.x() + 10, r.y() + 9, 16, 16), QColor('white'))
                p.setPen(c['texto'])
                p.setFont(fonte(13))
                fm = QFontMetrics(p.font())
                p.drawText(QRectF(r.x() + 38, r.y(), r.width() - 80, r.height()), Qt.AlignLeft | Qt.AlignVCenter,
                           fm.elidedText(x['nome'], Qt.ElideRight, int(r.width() - 80)))
                p.setPen(c['sub'])
                p.drawText(r.adjusted(0, 0, -10, 0), Qt.AlignRight | Qt.AlignVCenter,
                           str(self.loja.contagem_lista(k)))
            elif tipo == 'tag':
                sel = k == self.atual
                p.setPen(Qt.NoPen)
                p.setBrush(AZUL if sel else c['campo'])
                p.drawRoundedRect(r, 12, 12)
                p.setPen(QColor('white') if sel else c['texto'])
                p.setFont(fonte(12))
                p.drawText(r, Qt.AlignCenter, k)
        # "Adicionar Lista" embaixo
        rb = self.ret_adicionar()
        p.setPen(c['sub'])
        p.setFont(fonte(13))
        glifo(p, 'mais', QRectF(rb.x(), rb.y() + 5, 14, 14), c['sub'])
        p.drawText(rb.adjusted(20, 0, 0, 0), Qt.AlignLeft | Qt.AlignVCenter, 'Adicionar Lista')

    def ret_adicionar(self):
        return QRectF(14, self.height() - 34, 160, 24)

    def alvo_em(self, pos):
        for r, tipo, k in self.alvos:
            if r.contains(QPointF(pos)) and tipo in ('bloco', 'lista', 'tag'):
                return tipo, k
        return None, None

    def mousePressEvent(self, e):
        if self.ret_adicionar().contains(QPointF(e.pos())):
            self.nova_lista.emit()
            return
        tipo, k = self.alvo_em(e.pos())
        if k is None:
            return
        if e.button() == Qt.RightButton and tipo == 'lista':
            self.menu_lista.emit(k, self.mapToGlobal(e.pos()))
            return
        self.escolher(k)

    def mouseDoubleClickEvent(self, e):
        tipo, k = self.alvo_em(e.pos())
        if tipo == 'lista':
            self.menu_lista.emit(k, None)

    def escolher(self, k):
        self.atual = k
        self.update()
        self.escolheu.emit(k)


# ---------------------------------------------------------------- uma linha da lista

class Circulo(QWidget):
    clicado = pyqtSignal()

    def __init__(self, cor, feito=False):
        super().__init__()
        self.cor, self.feito = cor, feito
        self.setFixedSize(26, 26)
        self.setCursor(Qt.PointingHandCursor)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(4, 4, 18, 18)
        if self.feito:
            p.setPen(QPen(self.cor, 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(r)
            p.setPen(Qt.NoPen)
            p.setBrush(self.cor)
            p.drawEllipse(r.adjusted(3, 3, -3, -3))
        else:
            p.setPen(QPen(cores()['fraco'] if not tema_escuro() else QColor('#6e6e73'), 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(r)

    def mouseReleaseEvent(self, e):
        if self.rect().contains(e.pos()):
            self.clicado.emit()


def trocar_conteudo(area, w):
    """QScrollArea.setWidget apaga o conteúdo antigo na hora. Se a troca nasce de um evento de um widget de dentro
    (Enter num campo, clique num botão ou cartão), o Qt continua tratando o evento num objeto já apagado e o app cai
    (SIGSEGV). O antigo sai da tela agora e é apagado depois, pelo laço de eventos."""
    velho = area.takeWidget()
    area.setWidget(w)
    if velho is not None:
        velho.hide()
        velho.setParent(area)        # takeWidget o deu ao Python; de volta ao Qt, para o deleteLater valer
        velho.deleteLater()


class Campo(QLineEdit):
    """QLineEdit sem moldura, que avisa quando ganha o foco (para selecionar a linha)."""
    focado = pyqtSignal()

    def __init__(self, texto='', px=13, sub=False):
        super().__init__(texto)
        self.setFrame(False)
        self.setFont(fonte(px))
        self.sub = sub
        self.estilo()

    def estilo(self):
        c = cores()
        self.setStyleSheet(f'QLineEdit {{ background: transparent; border: none; padding: 0;'
                           f' color: {css(c["sub"] if self.sub else c["texto"])}; }}')

    def focusInEvent(self, e):
        super().focusInEvent(e)
        self.focado.emit()


class Linha(QWidget):
    """Um lembrete: círculo, título, notas, data/repetição/etiquetas, bandeira e ⓘ."""
    selecionar = pyqtSignal(str)
    concluir = pyqtSignal(str)
    info = pyqtSignal(str)
    editar = pyqtSignal(str, dict)

    def __init__(self, l, lista, janela, nivel=0):
        super().__init__()
        self.l, self.lista, self.janela, self.nivel = l, lista, janela, nivel
        self.selecionada = False
        self.sob = False
        self.setMouseTracking(True)
        self.cor = cor_lista(lista)
        h = QHBoxLayout(self)
        h.setContentsMargins(14 + 30 * nivel, 6, 12, 0)
        h.setSpacing(8)
        col0 = QVBoxLayout()
        col0.setContentsMargins(0, 0, 0, 0)
        self.circ = Circulo(self.cor, l['concluido'])
        self.circ.clicado.connect(self._circulo)
        col0.addWidget(self.circ)
        col0.addStretch(1)
        h.addLayout(col0)
        col = QVBoxLayout()
        col.setContentsMargins(0, 3, 0, 7)
        col.setSpacing(1)
        lt = QHBoxLayout()
        lt.setSpacing(4)
        self.prio = QLabel('!' * int(l.get('prioridade') or 0))
        self.prio.setFont(fonte(13, QFont.Bold))
        self.prio.setStyleSheet(f'color: {css(self.cor)};')
        self.prio.setVisible(bool(l.get('prioridade')))
        lt.addWidget(self.prio)
        self.titulo = Campo(l['titulo'], 13)
        if l['concluido']:
            self.titulo.sub = True
            self.titulo.estilo()
        self.titulo.focado.connect(lambda: self.selecionar.emit(self.l['id']))
        self.titulo.editingFinished.connect(self._titulo)
        lt.addWidget(self.titulo, 1)
        col.addLayout(lt)
        self.notas = Campo(l.get('notas', '').split('\n')[0], 12, sub=True)
        self.notas.setPlaceholderText('Notas')
        self.notas.setVisible(bool(l.get('notas')))
        self.notas.focado.connect(lambda: self.selecionar.emit(self.l['id']))
        self.notas.editingFinished.connect(self._notas)
        col.addWidget(self.notas)
        self.meta = QLabel(self._meta())
        self.meta.setTextFormat(Qt.RichText)
        self.meta.setFont(fonte(12))
        self.meta.setVisible(bool(self.meta.text()))
        col.addWidget(self.meta)
        h.addLayout(col, 1)
        self.bt_info = QLabel()
        self.bt_info.setPixmap(simbolo('info', AZUL, 18))
        self.bt_info.setCursor(Qt.PointingHandCursor)
        self.bt_info.setVisible(False)
        self.bt_info.mouseReleaseEvent = lambda e: self.info.emit(self.l['id'])
        lado = QVBoxLayout()
        lado.setContentsMargins(0, 4, 0, 0)
        lh = QHBoxLayout()
        lh.setSpacing(6)
        lh.addWidget(self.bt_info)
        self.bandeira = QLabel()
        self.bandeira.setPixmap(simbolo('bandeira', LARANJA, 16))
        self.bandeira.setVisible(bool(l.get('sinalizado')))
        lh.addWidget(self.bandeira)
        lado.addLayout(lh)
        lado.addStretch(1)
        h.addLayout(lado)

    def _meta(self):
        l, c = self.l, cores()
        partes = []
        if l.get('data'):
            atras = D.atrasado(l)
            txt = D.descrever_data(l['data'], l.get('hora'))
            cor = css(VERMELHO) if atras else css(c['sub'])
            partes.append(f'<span style="color:{cor}">{txt}</span>')
        if l.get('repetir'):
            partes.append(f'<span style="color:{css(c["sub"])}">↻ {D.descrever_repeticao(l["repetir"])}</span>')
        for t in l.get('etiquetas') or []:
            partes.append(f'<span style="color:{css(AZUL)}">#{t}</span>')
        if self.janela and self.janela.chave in ('hoje', 'agendados', 'sinalizados', 'concluidos') \
                or (self.janela and str(self.janela.chave).startswith('#')):
            partes.append(f'<span style="color:{css(c["sub"])}">{self.lista["nome"] if self.lista else ""}</span>')
        return '&nbsp;&nbsp;'.join(partes)

    def _circulo(self):
        self.circ.feito = not self.circ.feito
        self.circ.update()
        self.concluir.emit(self.l['id'])

    def _titulo(self):
        t = self.titulo.text().strip()
        if t != self.l['titulo']:
            self.l['titulo'] = t
            self.editar.emit(self.l['id'], {'titulo': t})

    def _notas(self):
        t = self.notas.text().strip()
        antigo = self.l.get('notas', '')
        if t != antigo.split('\n')[0]:
            resto = antigo.split('\n')[1:]
            novo = '\n'.join([t] + resto).strip()
            self.l['notas'] = novo
            self.editar.emit(self.l['id'], {'notas': novo})
        self.notas.setVisible(bool(self.l.get('notas')) or self.selecionada)

    def marcar(self, v):
        self.selecionada = v
        self.bt_info.setVisible(v or self.sob)
        self.notas.setVisible(bool(self.l.get('notas')) or v)
        self.update()

    def enterEvent(self, e):
        self.sob = True
        self.bt_info.setVisible(True)

    def leaveEvent(self, e):
        self.sob = False
        self.bt_info.setVisible(self.selecionada)

    def mousePressEvent(self, e):
        self.selecionar.emit(self.l['id'])
        if e.button() == Qt.RightButton and self.janela:
            self.janela.menu_lembrete(self.l['id'], self.mapToGlobal(e.pos()))

    def mouseDoubleClickEvent(self, e):
        self.info.emit(self.l['id'])

    def paintEvent(self, e):
        p = QPainter(self)
        c = cores()
        if self.selecionada:
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(Qt.NoPen)
            p.setBrush(c['sel'])
            p.drawRoundedRect(QRectF(6, 1, self.width() - 12, self.height() - 2), 8, 8)
        else:
            p.setPen(QPen(c['linha'], 1))
            x0 = 14 + 30 * self.nivel + 34
            p.drawLine(x0, self.height() - 1, self.width() - 12, self.height() - 1)


class Secao(QLabel):
    def __init__(self, texto, cor=None, grande=False):
        super().__init__(texto)
        c = cores()
        self.setFont(fonte(17 if grande else 15, QFont.Bold))
        self.setStyleSheet(f'color: {css(cor or c["texto"])}; padding: 14px 16px 2px 16px;')


class LinhaNova(QWidget):
    """'Adicionar Lembrete' no fim da lista, com a leitura da data aparecendo embaixo enquanto se digita."""
    criar = pyqtSignal(dict)

    def __init__(self, cor):
        super().__init__()
        h = QHBoxLayout(self)
        h.setContentsMargins(14, 6, 12, 6)
        h.setSpacing(8)
        self.circ = QLabel()
        self.circ.setPixmap(simbolo('mais', cor, 22))
        self.circ.setFixedSize(26, 26)
        self.circ.setAlignment(Qt.AlignCenter)
        h.addWidget(self.circ, 0, Qt.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(1)
        self.campo = Campo('', 13)
        self.campo.setPlaceholderText('Adicionar Lembrete')
        self.campo.textChanged.connect(self._dica)
        self.campo.returnPressed.connect(self._criar)
        col.addWidget(self.campo)
        self.dica = QLabel('')
        self.dica.setFont(fonte(11))
        self.dica.setStyleSheet(f'color: {css(AZUL)};')
        self.dica.setVisible(False)
        col.addWidget(self.dica)
        h.addLayout(col, 1)

    def _dica(self, t):
        r = D.interpretar(t)
        partes = []
        if r['data']:
            partes.append('📅 ' + D.descrever_data(r['data'], r['hora']))
        if r['repetir']:
            partes.append('↻ ' + D.descrever_repeticao(r['repetir']))
        if r['prioridade']:
            partes.append('!' * r['prioridade'])
        partes += ['#' + x for x in r['etiquetas']]
        self.dica.setText('   '.join(partes))
        self.dica.setVisible(bool(partes) and bool(t.strip()))

    def _criar(self):
        t = self.campo.text().strip()
        if not t:
            return
        r = D.interpretar(t)
        if not r['titulo']:
            r['titulo'] = t
        self.campo.clear()
        self.criar.emit(r)


# ---------------------------------------------------------------- diálogos

class Detalhes(QDialog):
    """Os detalhes de um lembrete (o ⓘ do macOS)."""

    def __init__(self, pai, loja, l):
        super().__init__(pai)
        self.setWindowTitle('Detalhes')
        self.loja, self.l = loja, l
        f = QFormLayout(self)
        f.setLabelAlignment(Qt.AlignRight)
        self.titulo = QLineEdit(l['titulo'])
        self.titulo.setFont(fonte(15, QFont.DemiBold))
        f.addRow(self.titulo)
        self.notas = QTextEdit()
        self.notas.setPlainText(l.get('notas', ''))
        self.notas.setPlaceholderText('Notas')
        self.notas.setFixedHeight(64)
        f.addRow(self.notas)
        self.url = QLineEdit(l.get('url', ''))
        self.url.setPlaceholderText('URL')
        f.addRow(self.url)
        self.tem_data = QCheckBox('Data')
        self.data = QDateEdit(D.ler_data(l['data']) or date.today())
        self.data.setCalendarPopup(True)
        self.data.setDisplayFormat('dd/MM/yyyy')
        hd = QHBoxLayout()
        hd.addWidget(self.tem_data)
        hd.addWidget(self.data, 1)
        f.addRow(hd)
        self.tem_hora = QCheckBox('Hora')
        hora = D.ler_hora(l.get('hora'))
        self.hora = QTimeEdit()
        self.hora.setDisplayFormat('HH:mm')
        if hora:
            self.hora.setTime(self.hora.time().fromString(hora.strftime('%H:%M'), 'HH:mm'))
        else:
            self.hora.setTime(self.hora.time().fromString('09:00', 'HH:mm'))
        hh = QHBoxLayout()
        hh.addWidget(self.tem_hora)
        hh.addWidget(self.hora, 1)
        f.addRow(hh)
        self.tem_data.setChecked(bool(l['data']))
        self.tem_hora.setChecked(bool(hora))
        self.repetir = QComboBox()
        self.repetir.addItems(['Nunca', 'Diariamente', 'Dias úteis', 'Semanalmente', 'A cada 2 semanas',
                               'Mensalmente', 'A cada 3 meses', 'A cada 6 meses', 'Anualmente', 'Personalizado…'])
        self.rep_atual = l.get('repetir')
        self._mostrar_repeticao()
        self.repetir.activated.connect(self._repetir_mudou)
        f.addRow('Repetir', self.repetir)
        self.fim = QCheckBox('Terminar em')
        self.data_fim = QDateEdit(D.ler_data((l.get('repetir') or {}).get('fim')) or date.today() + timedelta(30))
        self.data_fim.setCalendarPopup(True)
        self.data_fim.setDisplayFormat('dd/MM/yyyy')
        self.fim.setChecked(bool((l.get('repetir') or {}).get('fim')))
        hf = QHBoxLayout()
        hf.addWidget(self.fim)
        hf.addWidget(self.data_fim, 1)
        f.addRow(hf)
        self.antes = QComboBox()
        for _, t in ANTES:
            self.antes.addItem(t)
        self.antes.setCurrentIndex(next((i for i, (v, _) in enumerate(ANTES) if v == l.get('antes')), 0))
        f.addRow('Aviso antecipado', self.antes)
        self.prioridade = QComboBox()
        self.prioridade.addItems(PRIORIDADES)
        self.prioridade.setCurrentIndex(int(l.get('prioridade') or 0))
        f.addRow('Prioridade', self.prioridade)
        self.sinal = QCheckBox('Sinalizado')
        self.sinal.setChecked(bool(l.get('sinalizado')))
        f.addRow(self.sinal)
        self.lista = QComboBox()
        for x in loja.listas():
            self.lista.addItem(QIcon(simbolo(x['icone'], 'white', 16, D.COR[x['cor']])), x['nome'], x['id'])
        self.lista.setCurrentIndex(max(0, self.lista.findData(l['lista'])))
        f.addRow('Lista', self.lista)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText('OK')
        bb.button(QDialogButtonBox.Cancel).setText('Cancelar')
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)
        self.setMinimumWidth(360)

    def _mostrar_repeticao(self):
        r = self.rep_atual
        mapa = {None: 0, ('dia', 1, ()): 1, ('semana', 1, (0, 1, 2, 3, 4)): 2, ('semana', 1, ()): 3,
                ('semana', 2, ()): 4, ('mes', 1, ()): 5, ('mes', 3, ()): 6, ('mes', 6, ()): 7, ('ano', 1, ()): 8}
        k = None if not r else (r.get('freq'), int(r.get('intervalo') or 1), tuple(sorted(r.get('dias') or [])))
        i = mapa.get(k, 9)
        self.repetir.setCurrentIndex(i)
        if i == 9:
            self.repetir.setItemText(9, D.descrever_repeticao(r))

    def _repetir_mudou(self, i):
        opcoes = [None, ('dia', 1, []), ('semana', 1, [0, 1, 2, 3, 4]), ('semana', 1, []), ('semana', 2, []),
                  ('mes', 1, []), ('mes', 3, []), ('mes', 6, []), ('ano', 1, [])]
        if i < 9:
            o = opcoes[i]
            self.rep_atual = None if o is None else {'freq': o[0], 'intervalo': o[1], 'dias': o[2], 'fim': None}
            self.repetir.setItemText(9, 'Personalizado…')
            if o is not None and not self.tem_data.isChecked():
                self.tem_data.setChecked(True)
            return
        d = Personalizado(self, self.rep_atual)
        if d.exec_():
            self.rep_atual = d.valor()
            self.tem_data.setChecked(True)
        self._mostrar_repeticao()

    def valores(self):
        rep = self.rep_atual
        if rep:
            rep = dict(rep)
            rep['fim'] = self.data_fim.date().toPyDate().isoformat() if self.fim.isChecked() else None
        com_data = self.tem_data.isChecked() or self.tem_hora.isChecked()
        return {'titulo': self.titulo.text().strip(), 'notas': self.notas.toPlainText().strip(),
                'url': self.url.text().strip(),
                'data': self.data.date().toPyDate().isoformat() if com_data else None,
                'hora': self.hora.time().toString('HH:mm') if self.tem_hora.isChecked() else None,
                'repetir': rep if com_data else None,
                'antes': ANTES[self.antes.currentIndex()][0],
                'prioridade': self.prioridade.currentIndex(), 'sinalizado': self.sinal.isChecked(),
                'lista': self.lista.currentData()}


class Personalizado(QDialog):
    """Repetição personalizada: a cada N dias/semanas/meses/anos; na semana, quais dias."""

    def __init__(self, pai, rep):
        super().__init__(pai)
        self.setWindowTitle('Repetição Personalizada')
        rep = rep or {'freq': 'semana', 'intervalo': 1, 'dias': []}
        f = QFormLayout(self)
        self.freq = QComboBox()
        self.freq.addItems(['Diariamente', 'Semanalmente', 'Mensalmente', 'Anualmente'])
        self.chaves = ['dia', 'semana', 'mes', 'ano']
        self.freq.setCurrentIndex(self.chaves.index(rep.get('freq', 'semana')))
        f.addRow('Frequência', self.freq)
        self.n = QSpinBox()
        self.n.setRange(1, 99)
        self.n.setValue(int(rep.get('intervalo') or 1))
        f.addRow('A cada', self.n)
        h = QHBoxLayout()
        self.dias = []
        for k, nome in enumerate(D.NOMES_DIAS):
            b = QCheckBox(nome[:3].capitalize())
            b.setChecked(k in (rep.get('dias') or []))
            self.dias.append(b)
            h.addWidget(b)
        self.linha_dias = QWidget()
        self.linha_dias.setLayout(h)
        f.addRow(self.linha_dias)
        self.freq.currentIndexChanged.connect(lambda i: self.linha_dias.setVisible(i == 1))
        self.linha_dias.setVisible(self.freq.currentIndex() == 1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)

    def valor(self):
        fr = self.chaves[self.freq.currentIndex()]
        return {'freq': fr, 'intervalo': self.n.value(), 'fim': None,
                'dias': [k for k, b in enumerate(self.dias) if b.isChecked()] if fr == 'semana' else []}


class SeletorLista(QWidget):
    """Nome grande, a fileira de cores e a grade de ícones (Mostrar Informações da Lista)."""
    mudou = pyqtSignal()

    def __init__(self, cor, icone):
        super().__init__()
        self.cor, self.icone = cor, icone
        self.setFixedSize(6 * 40 + 20, 64 + 2 * 36 + 2 * 40)

    def alvos(self):
        out = []
        for i, (k, _) in enumerate(D.CORES):
            out.append((QRectF(10 + (i % 6) * 40, 6 + (i // 6) * 36, 30, 30), 'cor', k))
        for i, k in enumerate(D.ICONES):
            out.append((QRectF(10 + (i % 6) * 40, 90 + (i // 6) * 40, 32, 32), 'icone', k))
        return out

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = cores()
        for r, tipo, k in self.alvos():
            if tipo == 'cor':
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(D.COR[k]))
                p.drawEllipse(r.adjusted(3, 3, -3, -3))
                if k == self.cor:
                    p.setPen(QPen(c['sub'], 2))
                    p.setBrush(Qt.NoBrush)
                    p.drawEllipse(r)
            else:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(D.COR[self.cor]) if k == self.icone else c['campo'])
                p.drawEllipse(r)
                glifo(p, k, r.adjusted(7, 7, -7, -7), QColor('white') if k == self.icone else c['texto'])

    def mouseReleaseEvent(self, e):
        for r, tipo, k in self.alvos():
            if r.contains(QPointF(e.pos())):
                setattr(self, tipo, k)
                self.update()
                self.mudou.emit()


class DialogoLista(QDialog):
    def __init__(self, pai, nome='', cor='azul', icone='lista', nova=True):
        super().__init__(pai)
        self.setWindowTitle('Nova Lista' if nova else 'Informações da Lista')
        v = QVBoxLayout(self)
        self.previa = QLabel()
        self.previa.setAlignment(Qt.AlignCenter)
        v.addWidget(self.previa)
        self.nome = QLineEdit(nome)
        self.nome.setPlaceholderText('Nome da lista')
        self.nome.setAlignment(Qt.AlignCenter)
        self.nome.setFont(fonte(17, QFont.Bold))
        v.addWidget(self.nome)
        self.sel = SeletorLista(cor, icone)
        self.sel.mudou.connect(self._previa)
        v.addWidget(self.sel, 0, Qt.AlignHCenter)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText('OK')
        bb.button(QDialogButtonBox.Cancel).setText('Cancelar')
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self._previa()

    def _previa(self):
        self.previa.setPixmap(simbolo(self.sel.icone, 'white', 64, D.COR[self.sel.cor]))
        self.nome.setStyleSheet(f'color: {D.COR[self.sel.cor]}; border: none; background: transparent;')

    def valores(self):
        return {'nome': self.nome.text().strip() or 'Nova Lista', 'cor': self.sel.cor, 'icone': self.sel.icone}


# ---------------------------------------------------------------- janela

class Janela(QMainWindow):
    def __init__(self, loja=None):
        super().__init__()
        self.loja = loja or D.Loja()
        self.chave = 'hoje'
        self.atual = None
        self.linhas = {}
        self.mostrar_concluidos = False
        self.pendentes_concluir = {}
        self.setWindowTitle(APP_NOME)
        self.resize(900, 620)
        self._montar()
        self._menus()
        self._aparencia()
        self.vigia = QFileSystemWatcher(self)
        self.vigia.addPath(self.loja.pasta)
        for a in (APARENCIA,):
            if os.path.exists(a):
                self.vigia.addPath(a)
        self.vigia.directoryChanged.connect(lambda *_: self._atraso.start())
        self.vigia.fileChanged.connect(lambda *_: QTimer.singleShot(150, self._aparencia))
        self._atraso = QTimer(self, singleShot=True, interval=250)
        self._atraso.timeout.connect(self._mudou_fora)
        self.mostrar('hoje')

    # ---------- montagem
    def _montar(self):
        sp = QSplitter(Qt.Horizontal)
        sp.setHandleWidth(1)
        sp.setChildrenCollapsible(False)
        esq = QWidget()
        esq.setObjectName('esq')
        esq.setAttribute(Qt.WA_StyledBackground, True)
        ve = QVBoxLayout(esq)
        ve.setContentsMargins(0, 10, 0, 0)
        ve.setSpacing(0)
        self.busca = QLineEdit()
        self.busca.setObjectName('busca')
        self.busca.setPlaceholderText('Buscar')
        self.busca.addAction(QIcon(simbolo('busca', '#8e8e93', 14)), QLineEdit.LeadingPosition)
        self.busca.setClearButtonEnabled(True)
        self.busca.textChanged.connect(self._buscar)
        hb = QHBoxLayout()
        hb.setContentsMargins(10, 0, 10, 4)
        hb.addWidget(self.busca)
        ve.addLayout(hb)
        self.lateral = Lateral(self.loja)
        self.lateral.escolheu.connect(self.mostrar)
        self.lateral.menu_lista.connect(self._menu_lista)
        self.lateral.nova_lista.connect(self.nova_lista)
        rl = QScrollArea()
        rl.setWidgetResizable(True)
        rl.setFrameShape(QScrollArea.NoFrame)
        rl.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        rl.setWidget(self.lateral)
        ve.addWidget(rl, 1)
        sp.addWidget(esq)
        dir_ = QWidget()
        dir_.setObjectName('dir')
        dir_.setAttribute(Qt.WA_StyledBackground, True)
        vd = QVBoxLayout(dir_)
        vd.setContentsMargins(0, 0, 0, 0)
        vd.setSpacing(0)
        topo = QHBoxLayout()
        topo.setContentsMargins(20, 14, 18, 0)
        self.t_nome = QLabel()
        self.t_nome.setFont(fonte(28, QFont.Bold))
        topo.addWidget(self.t_nome, 1)
        self.t_conta = QLabel()
        self.t_conta.setFont(fonte(28, QFont.Bold))
        topo.addWidget(self.t_conta)
        self.bt_mais = QLabel()
        self.bt_mais.setFixedSize(26, 26)
        self.bt_mais.setAlignment(Qt.AlignCenter)
        self.bt_mais.setCursor(Qt.PointingHandCursor)
        self.bt_mais.setToolTip('Novo Lembrete (⌘N)')
        self.bt_mais.mouseReleaseEvent = lambda e: self.novo_lembrete()
        topo.addSpacing(12)
        topo.addWidget(self.bt_mais, 0, Qt.AlignTop)
        vd.addLayout(topo)
        self.rolagem = QScrollArea()
        self.rolagem.setWidgetResizable(True)
        self.rolagem.setFrameShape(QScrollArea.NoFrame)
        self.rolagem.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.rolagem.viewport().setAutoFillBackground(False)
        vd.addWidget(self.rolagem, 1)
        sp.addWidget(dir_)
        sp.setSizes([250, 650])
        sp.setStretchFactor(1, 1)
        self.setCentralWidget(sp)

    def _menus(self):
        b = self.menuBar()

        def acao(m, nome, tecla, f, marcavel=False):
            a = QAction(nome, self)
            if tecla:
                a.setShortcut(QKeySequence(tecla))
            a.setCheckable(marcavel)
            a.triggered.connect(f)
            m.addAction(a)
            return a
        m = b.addMenu('Arquivo')
        acao(m, 'Novo Lembrete', 'Ctrl+N', self.novo_lembrete)
        acao(m, 'Nova Lista', 'Ctrl+Shift+N', self.nova_lista)
        m.addSeparator()
        acao(m, 'Fechar', 'Ctrl+W', self.close)
        m = b.addMenu('Editar')
        acao(m, 'Apagar', 'Ctrl+Backspace', self.apagar_atual)
        acao(m, 'Buscar', 'Ctrl+F', lambda: (self.busca.setFocus(), self.busca.selectAll()))
        m = b.addMenu('Lembrete')
        acao(m, 'Mostrar Informações', 'Ctrl+I', lambda: self.atual and self.detalhes(self.atual))
        acao(m, 'Marcar como Concluído', 'Ctrl+Shift+C', lambda: self.atual and self.concluir(self.atual, True))
        acao(m, 'Sinalizar', 'Ctrl+Shift+F', self.sinalizar_atual)
        m.addSeparator()
        acao(m, 'Para Hoje', 'Ctrl+T', lambda: self._data_atual(0))
        acao(m, 'Para Amanhã', 'Ctrl+Alt+T', lambda: self._data_atual(1))
        acao(m, 'Para o Fim de Semana', None, lambda: self._data_atual('fds'))
        acao(m, 'Para a Próxima Semana', None, lambda: self._data_atual('semana'))
        m.addSeparator()
        acao(m, 'Recuar Lembrete', 'Ctrl+]', self.recuar_atual)
        acao(m, 'Desfazer Recuo', 'Ctrl+[', self.desrecuar_atual)
        pr = m.addMenu('Prioridade')
        for i, n in enumerate(PRIORIDADES):
            acao(pr, n, None, lambda _, i=i: self.atual and self.editar(self.atual, {'prioridade': i}))
        m = b.addMenu('Visualizar')
        self.a_concluidos = acao(m, 'Mostrar Concluídos', 'Ctrl+Shift+H', self._alternar_concluidos, True)
        m.addSeparator()
        for i, (k, n, _) in enumerate(D.INTELIGENTES):
            acao(m, n, f'Ctrl+{i + 1}', lambda _, k=k: self.lateral.escolher(k))
        m.addSeparator()
        acao(m, 'Apagar Concluídos desta Lista', None, self.apagar_concluidos)

    def _aparencia(self):
        escuro = tema_escuro()
        QApplication.instance().setPalette(paleta(escuro))
        c = cores()
        self.setStyleSheet(f"""
            QMainWindow, QWidget#dir {{ background: {css(c['fundo'])}; }}
            QWidget#esq {{ background: {css(c['lateral'])}; }}
            QScrollArea {{ background: transparent; border: none; }}
            QWidget#conteudo {{ background: {css(c['fundo'])}; }}
            QWidget#esq QScrollArea {{ background: {css(c['lateral'])}; }}
            QLabel {{ background: transparent; }}
            QLineEdit#busca {{ background: {css(c['campo'])}; border: none; border-radius: 7px; padding: 4px 6px;
                color: {css(c['texto'])}; font-size: 13px; }}
            QSplitter::handle {{ background: {css(c['linha'])}; }}
        """)
        self.bt_mais.setPixmap(simbolo('mais', c['sub'], 22))
        self.lateral.update()
        if hasattr(self, 'conteudo'):
            self.reconstruir()

    # ---------- dados
    def _mudou_fora(self):
        if self.loja.recarregar_se_mudou():
            foco = QApplication.focusWidget()
            if isinstance(foco, QLineEdit) and foco is not self.busca and self.isActiveWindow():
                self._atraso.start(1500)            # editando: espera
                return
            self.reconstruir()

    def mostrar(self, chave):
        self.chave = chave
        self.atual = None
        if self.busca.text() and chave is not None:
            self.busca.blockSignals(True)
            self.busca.clear()
            self.busca.blockSignals(False)
        self.lateral.atual = chave
        self.lateral.update()
        self.reconstruir()

    def _buscar(self, t):
        self.reconstruir()

    def _nome_cor(self):
        if self.busca.text():
            return f'Resultados de "{self.busca.text()}"', cores()['texto']
        for k, n, c in D.INTELIGENTES:
            if k == self.chave:
                return n, QColor('#8e8e93' if (k == 'todos' and tema_escuro()) else c)
        if str(self.chave).startswith('#'):
            return self.chave, AZUL
        x = self.loja.lista(self.chave)
        if x is None:
            self.chave = 'hoje'
            return self._nome_cor()
        return x['nome'], cor_lista(x)

    def _secoes(self, itens):
        """[(título da seção ou None, cor, [lembretes])], na ordem do macOS para cada tipo de lista."""
        hoje = date.today()
        if self.busca.text():
            return [(None, None, itens)]
        if self.chave == 'agendados':
            grupos = {}
            for l in itens:
                d = D.ler_data(l['data'])
                k = 'Atrasados' if D.atrasado(l) and d < hoje else D.descrever_data(l['data'])
                grupos.setdefault((d if k != 'Atrasados' else date.min, k), []).append(l)
            out = []
            for (d, k), ls in sorted(grupos.items()):
                out.append((k, VERMELHO if k == 'Atrasados' else None,
                            sorted(ls, key=lambda x: x['hora'] or '00:00')))
            return out
        if self.chave == 'hoje':
            atras = [l for l in itens if D.ler_data(l['data']) < hoje]
            de_hoje = [l for l in itens if D.ler_data(l['data']) == hoje]
            out = [('Atrasados', VERMELHO, atras)] if atras else []
            faixas = [('Manhã', '00:00', '12:00'), ('Tarde', '12:00', '18:00'), ('Noite', '18:00', '24:00')]
            sem_hora = [l for l in de_hoje if not l['hora']]
            if sem_hora:
                out.append(('Hoje' if atras else None, None, sem_hora))
            for n, a, b in faixas:
                ls = sorted([l for l in de_hoje if l['hora'] and a <= l['hora'] < b], key=lambda x: x['hora'])
                if ls:
                    out.append((n, None, ls))
            return out
        if self.chave in ('todos', 'sinalizados', 'concluidos') or str(self.chave).startswith('#'):
            out = []
            for x in self.loja.listas():
                ls = [l for l in itens if l['lista'] == x['id']]
                if ls:
                    out.append((x['nome'], cor_lista(x), ls))
            return out
        return [(None, None, itens)]

    def reconstruir(self):
        """Refaz a lista (barato: dezenas de linhas). Guarda a rolagem."""
        barra = self.rolagem.verticalScrollBar().value() if hasattr(self, 'conteudo') else 0
        nome, cor = self._nome_cor()
        self.t_nome.setText(nome)
        self.t_nome.setStyleSheet(f'color: {css(cor)};')
        self.conteudo = QWidget()
        self.conteudo.setObjectName('conteudo')
        self.conteudo.setAttribute(Qt.WA_StyledBackground, True)
        v = QVBoxLayout(self.conteudo)
        v.setContentsMargins(0, 4, 0, 20)
        v.setSpacing(0)
        busca = self.busca.text().strip()
        itens = self.loja.filtrar(self.chave, busca=busca)
        if self.chave not in ('concluidos',) and not self.mostrar_concluidos and not busca:
            itens = [l for l in itens if not l['concluido'] or l['id'] in self.pendentes_concluir]
        elif self.mostrar_concluidos and self.chave not in ('hoje', 'agendados', 'todos', 'sinalizados',
                                                            'concluidos') and not busca:
            itens = [l for l in self.loja.lembretes() if l['lista'] == self.chave]
        self.t_conta.setText(str(len([l for l in itens if not l['concluido']])) if self.chave != 'concluidos'
                             else '')
        self.t_conta.setStyleSheet(f'color: {css(cor)};')
        self.linhas = {}
        ids = {l['id'] for l in itens}
        lista_simples = self.chave not in ('hoje', 'agendados') and not busca
        for titulo, cor_s, ls in self._secoes(itens):
            if titulo:
                v.addWidget(Secao(titulo, cor_s))
            for l in ls:
                if lista_simples and l.get('pai') and l['pai'] in ids:
                    continue                                        # aparece debaixo do pai
                self._linha(v, l, 0)
                if lista_simples:
                    for f in [x for x in ls if x.get('pai') == l['id']]:
                        self._linha(v, f, 1)
        if self.chave == 'concluidos' and not itens:
            v.addWidget(self._vazio('Nenhum lembrete concluído'))
        elif not itens and not busca:
            v.addWidget(self._vazio('Nenhum Lembrete' if self.chave != 'hoje' else 'Nada para hoje'))
        if self.chave != 'concluidos' and not busca:
            self.nova = LinhaNova(cor)
            self.nova.criar.connect(self._criar)
            v.addWidget(self.nova)
        else:
            self.nova = None
        v.addStretch(1)
        trocar_conteudo(self.rolagem, self.conteudo)
        self.rolagem.verticalScrollBar().setValue(barra)
        self.lateral.atualizar()
        if self.atual in self.linhas:
            self.linhas[self.atual].marcar(True)

    def _vazio(self, t):
        q = QLabel(t)
        q.setAlignment(Qt.AlignCenter)
        q.setFont(fonte(15))
        q.setStyleSheet(f'color: {css(cores()["sub"])}; padding: 40px;')
        return q

    def _linha(self, v, l, nivel):
        w = Linha(l, self.loja.lista(l['lista']), self, nivel)
        w.selecionar.connect(self.selecionar)
        w.concluir.connect(lambda i: self.concluir(i, None))
        w.info.connect(self.detalhes)
        w.editar.connect(self.editar)
        v.addWidget(w)
        self.linhas[l['id']] = w

    def selecionar(self, ident):
        if self.atual in self.linhas and self.atual != ident:
            self.linhas[self.atual].marcar(False)
        self.atual = ident
        if ident in self.linhas:
            self.linhas[ident].marcar(True)

    # ---------- ações
    def lista_destino(self):
        if self.loja.lista(self.chave):
            return self.chave
        return self.loja.listas()[0]['id']

    def _criar(self, r):
        campos = {'data': r['data'], 'hora': r['hora'], 'prioridade': r['prioridade'], 'repetir': r['repetir']}
        if r['etiquetas']:
            campos['etiquetas'] = r['etiquetas']
        if self.chave == 'hoje' and not campos['data']:
            campos['data'] = date.today().isoformat()
        if self.chave == 'sinalizados':
            campos['sinalizado'] = True
        if str(self.chave).startswith('#'):
            campos['etiquetas'] = sorted(set(r['etiquetas']) | {self.chave[1:]})
        ident = self.loja.adicionar(r['titulo'], self.lista_destino(), **campos)
        self.atual = ident
        self.reconstruir()
        if self.nova:
            self.nova.campo.setFocus()
        return ident

    def novo_lembrete(self):
        if self.chave == 'concluidos':
            self.lateral.escolher(self.lista_destino())
        if self.busca.text():
            self.busca.clear()
        if self.nova:
            self.nova.campo.setFocus()
            self.rolagem.ensureWidgetVisible(self.nova)

    def editar(self, ident, campos):
        self.loja.atualizar(ident, **campos)
        self.lateral.atualizar()
        if set(campos) - {'titulo', 'notas'}:
            self.reconstruir()

    def concluir(self, ident, feito=None):
        """Clique no círculo: marca na hora e some depois de um instante (se Mostrar Concluídos estiver desligado)."""
        l = self.loja.lembrete(ident)
        if l is None:
            return
        if feito is None:
            feito = not l['concluido']
        r = self.loja.concluir(ident, feito)
        if feito and not self.mostrar_concluidos and self.chave != 'concluidos' and not isinstance(r, date):
            self.pendentes_concluir[ident] = True
            QTimer.singleShot(int(os.environ.get('MACBOOK_LEMBRETES_ESPERA', '900')),
                              lambda: (self.pendentes_concluir.pop(ident, None), self.reconstruir()))
        self.lateral.atualizar()
        if not self.pendentes_concluir.get(ident):
            self.reconstruir()

    def detalhes(self, ident):
        l = self.loja.lembrete(ident)
        if l is None:
            return
        d = Detalhes(self, self.loja, l)
        if d.exec_():
            self.editar(ident, d.valores())
        return d

    def apagar_atual(self):
        if self.atual and self.loja.lembrete(self.atual):
            self.loja.apagar(self.atual)
            self.atual = None
            self.reconstruir()

    def sinalizar_atual(self):
        l = self.loja.lembrete(self.atual) if self.atual else None
        if l:
            self.editar(l['id'], {'sinalizado': not l['sinalizado']})

    def _data_atual(self, qual):
        if not self.atual:
            return
        hoje = date.today()
        if qual == 'fds':
            d = hoje + timedelta(days=(5 - hoje.weekday()) % 7)
        elif qual == 'semana':
            d = hoje + timedelta(days=7 - hoje.weekday())
        else:
            d = hoje + timedelta(days=qual)
        self.editar(self.atual, {'data': d.isoformat()})

    def _irmao_acima(self, ident):
        ls = [l for l in self.loja.filtrar(self.chave) if not l.get('pai')]
        ids = [l['id'] for l in ls]
        if ident in ids:
            i = ids.index(ident)
            return ids[i - 1] if i > 0 else None
        return None

    def recuar_atual(self):
        if self.atual:
            pai = self._irmao_acima(self.atual)
            if pai and self.loja.recuar(self.atual, pai):
                self.reconstruir()

    def desrecuar_atual(self):
        if self.atual and self.loja.recuar(self.atual, None):
            self.reconstruir()

    def _alternar_concluidos(self, v):
        self.mostrar_concluidos = bool(v)
        self.reconstruir()

    def apagar_concluidos(self):
        lista = self.chave if self.loja.lista(self.chave) else None
        self.loja.apagar_concluidos(lista)
        self.reconstruir()

    def menu_lembrete(self, ident, pos):
        m = macmenu.Menu('', self) if macmenu and hasattr(macmenu, 'Menu') else QMenu(self)
        l = self.loja.lembrete(ident)
        m.addAction('Mostrar Informações', lambda: self.detalhes(ident))
        m.addAction('Desmarcar' if l['concluido'] else 'Marcar como Concluído', lambda: self.concluir(ident))
        m.addAction('Remover Sinalização' if l['sinalizado'] else 'Sinalizar',
                    lambda: self.editar(ident, {'sinalizado': not l['sinalizado']}))
        mv = m.addMenu('Mover para')
        for x in self.loja.listas():
            if x['id'] != l['lista']:
                mv.addAction(QIcon(simbolo(x['icone'], 'white', 16, D.COR[x['cor']])), x['nome'],
                             lambda i=x['id']: (self.loja.mover(ident, i), self.reconstruir()))
        m.addSeparator()
        m.addAction('Apagar', lambda: (self.loja.apagar(ident), self.reconstruir()))
        m.popup(pos)
        return m

    def nova_lista(self, valores=None):
        if valores is None:
            d = DialogoLista(self)
            if not d.exec_():
                return
            valores = d.valores()
        ident = self.loja.nova_lista(**valores)
        self.lateral.escolher(ident)
        return ident

    def _menu_lista(self, ident, pos):
        if pos is None:
            self.informacoes_lista(ident)
            return
        m = QMenu(self)
        m.addAction('Mostrar Informações da Lista', lambda: self.informacoes_lista(ident))
        m.addAction('Apagar Lista', lambda: self.apagar_lista(ident))
        m.popup(pos)

    def informacoes_lista(self, ident, valores=None):
        x = self.loja.lista(ident)
        if valores is None:
            d = DialogoLista(self, x['nome'], x['cor'], x['icone'], nova=False)
            if not d.exec_():
                return
            valores = d.valores()
        self.loja.editar_lista(ident, **valores)
        self.reconstruir()

    def apagar_lista(self, ident, confirmar=True):
        x = self.loja.lista(ident)
        if confirmar:
            r = QMessageBox.question(self, 'Apagar Lista', f'Apagar a lista "{x["nome"]}" e os lembretes dela?',
                                     QMessageBox.Yes | QMessageBox.Cancel)
            if r != QMessageBox.Yes:
                return
        if self.loja.apagar_lista(ident):
            self.lateral.escolher('hoje')

    def changeEvent(self, e):
        if e.type() == QEvent.ActivationChange and self.isActiveWindow():
            if self.loja.recarregar_se_mudou():
                self.reconstruir()
        super().changeEvent(e)

    def mostrar_lembrete(self, ident):
        l = self.loja.lembrete(ident)
        if l:
            self.lateral.escolher(l['lista'])
            self.selecionar(ident)
            if ident in self.linhas:
                self.rolagem.ensureWidgetVisible(self.linhas[ident])


def main():
    if '--version' in sys.argv:
        print(f'{APP_ID} {__version__}')
        return
    args = sys.argv[1:]
    pedido = {}
    if '--mostrar' in args and args.index('--mostrar') + 1 < len(args):
        pedido['mostrar'] = args[args.index('--mostrar') + 1]
    if '--lista' in args and args.index('--lista') + 1 < len(args):
        pedido['lista'] = args[args.index('--lista') + 1]
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    app = QApplication(sys.argv)
    s = QLocalSocket()
    s.connectToServer(servidor())
    if s.waitForConnected(300):
        s.write(json.dumps(pedido).encode() + b'\n')
        s.waitForBytesWritten(1000)
        s.disconnectFromServer()
        return
    QLocalServer.removeServer(servidor())
    srv = QLocalServer()
    srv.listen(servidor())
    app.setApplicationName(APP_NOME)
    app.setDesktopFileName(APP_ID)
    app.setWindowIcon(QIcon.fromTheme('reminders', icone_app()))
    if macmenu:
        macmenu.instalar(app)
    j = Janela()

    def atender(p):
        if p.get('lista'):
            j.lateral.escolher(p['lista'])
        if p.get('mostrar'):
            j.mostrar_lembrete(p['mostrar'])
        j.show()
        j.raise_()
        j.activateWindow()

    def chegou():
        c = srv.nextPendingConnection()

        def ler():
            if c.canReadLine():
                try:
                    atender(json.loads(bytes(c.readLine()).decode()))
                except ValueError:
                    atender({})
        c.readyRead.connect(ler)
        if c.bytesAvailable():
            ler()
    srv.newConnection.connect(chegou)
    app._srv = srv
    atender(pedido)
    sys.exit(app.exec_())


if __name__ == '__main__':
    main()
