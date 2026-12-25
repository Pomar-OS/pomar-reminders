#!/usr/bin/env python3
"""Testes do Lembretes, sem tela e sem notificações de verdade: dados, datas em português, repetição, avisos com
relógio falso, o serviço de avisos (barramento falso) e o widget Lembretes da Central de Notificações.
Uso: python3 teste_lembretes.py [caminho/do/lembretes] [caminho/do/notificacoes]
     SO=trecho filtra os casos; DEPURAR=1 mostra o erro."""
import json
import os
import shutil
import sys
import tempfile
import traceback
from datetime import date, datetime, timedelta
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

TMP = tempfile.mkdtemp(prefix='teste-lembretes-')
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
os.environ['HOME'] = TMP
os.environ['XDG_DATA_HOME'] = os.path.join(TMP, 'dados')
os.environ['XDG_CONFIG_HOME'] = os.path.join(TMP, 'config')
os.environ['MACBOOK_APARENCIA'] = 'claro'
os.environ['MACBOOK_LEMBRETES_SERVIDOR'] = 'teste-lembretes-' + str(os.getpid())
os.environ['MACBOOK_LEMBRETES_ESPERA'] = '0'
AQUI = Path(__file__).resolve().parent
APP = Path(sys.argv[1] if len(sys.argv) > 1 else AQUI / 'lembretes.py')
NOTIF = Path(sys.argv[2] if len(sys.argv) > 2 else (
    '/usr/local/bin/macbook-notificacoes' if os.path.isfile('/usr/local/bin/macbook-notificacoes') and len(sys.argv) > 1
    else AQUI.parent / 'notificacoes' / 'notificacoes.py'))
# o módulo dos dados: o instalado junto do app, ou o desta pasta
LIB = '/usr/local/share/pomar/lembretes' if str(APP).startswith('/usr/') else str(AQUI)
sys.path.insert(0, LIB)
casos = []
AG = datetime(2026, 12, 24, 14, 0)          # quinta-feira, 14h


def caso(f):
    casos.append(f)
    return f


def carregar(nome, caminho):
    spec = spec_from_file_location(nome, str(caminho), loader=SourceFileLoader(nome, str(caminho)))
    m = module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def nova_pasta(nome):
    p = os.path.join(TMP, nome)
    shutil.rmtree(p, ignore_errors=True)
    os.makedirs(p)
    return p


def main():
    from PyQt5.QtWidgets import QApplication
    app = QApplication(sys.argv)
    import lembretes_dados as D

    @caso
    def dados_ida_e_volta():
        p = nova_pasta('ida')
        l = D.Loja(p)
        lista = l.nova_lista('Casa', 'laranja', 'casa')
        i = l.adicionar('Comprar pão #mercado', lista, data='2026-12-25', hora='08:00', prioridade=2,
                        sinalizado=True, notas='integral')
        f = l.adicionar('Fermento', lista)
        assert l.recuar(f, i)
        l2 = D.Loja(p)
        x = l2.lembrete(i)
        assert x['titulo'] == 'Comprar pão #mercado' and x['hora'] == '08:00' and x['prioridade'] == 2, x
        assert x['etiquetas'] == ['mercado'] and x['sinalizado'] and x['lista'] == lista
        assert l2.lembrete(f)['pai'] == i and l2.lista(lista)['icone'] == 'casa'
        assert l2.etiquetas() == ['mercado']
        l2.concluir(i)
        assert l2.lembrete(f)['concluido'], 'concluir o pai não concluiu a subtarefa'
        l2.apagar(i)
        assert not D.Loja(p).lembretes(), 'apagar não levou a subtarefa'

    @caso
    def gravacao_segura_e_copia():
        p = nova_pasta('seguro')
        l = D.Loja(p)
        l.adicionar('primeiro')
        l.adicionar('segundo')
        assert os.path.exists(l.caminho + '.bak') and not os.path.exists(l.caminho + '.tmp')
        with open(l.caminho, 'w') as f:
            f.write('{ quebrado')                        # queda no meio de uma gravação externa
        r = D.Loja(p)
        assert [x['titulo'] for x in r.lembretes()] == ['primeiro'], 'não usou a cópia anterior'
        # dois "processos" gravando: nada se perde
        a, b = D.Loja(p), D.Loja(p)
        a.adicionar('de A')
        b.adicionar('de B')
        assert {'de A', 'de B'} <= {x['titulo'] for x in D.Loja(p).lembretes()}

    @caso
    def listas_inteligentes():
        p = nova_pasta('intel')
        l = D.Loja(p)
        hoje = date(2026, 12, 24)
        l.adicionar('atrasado', data='2026-12-20')
        l.adicionar('hoje', data='2026-12-24', sinalizado=True)
        l.adicionar('futuro', data='2027-01-03')
        l.adicionar('sem data')
        feito = l.adicionar('feito')
        l.concluir(feito)
        assert l.contagem('hoje', hoje) == 2 and l.contagem('agendados', hoje) == 3
        assert l.contagem('todos', hoje) == 4 and l.contagem('sinalizados', hoje) == 1
        assert l.contagem('concluidos', hoje) == 1
        assert [x['titulo'] for x in l.filtrar('todos', busca='FUTU')] == ['futuro']
        assert [x['titulo'] for x in l.pendentes(2)] == ['atrasado', 'hoje']

    @caso
    def datas_em_portugues():
        casos_ = [
            ('Ligar para o banco amanhã às 10h !! #trabalho', 'Ligar para o banco', '2026-12-25', '10:00', 2),
            ('Reunião sexta', 'Reunião', '2026-12-25', None, 0),
            ('Pagar aluguel dia 5', 'Pagar aluguel', '2027-01-05', None, 0),
            ('Dentista 5/1 às 9h30', 'Dentista', '2027-01-05', '09:30', 0),
            ('Comprar pão às 9', 'Comprar pão', '2026-12-25', '09:00', 0),
            ('Comprar pão às 16', 'Comprar pão', '2026-12-24', '16:00', 0),
            ('Jantar hoje à noite', 'Jantar', '2026-12-24', '20:00', 0),
            ('Ligar daqui a 2 horas', 'Ligar', '2026-12-24', '16:00', 0),
            ('Ver filme depois de amanhã 20:00', 'Ver filme', '2026-12-26', '20:00', 0),
            ('Consulta 15 de janeiro às 3 da tarde', 'Consulta', '2027-01-15', '15:00', 0),
            ('Revisar relatório semana que vem', 'Revisar relatório', '2026-12-28', None, 0),
            ('Lavar carro sábado de manhã', 'Lavar carro', '2026-12-26', '09:00', 0),
            ('Prova na próxima quinta', 'Prova', '2026-12-31', None, 0),
            ('Almoço quinta ao meio-dia', 'Almoço', '2026-12-24', '12:00', 0),
            ('reunião às 15h na sala 3', 'reunião na sala 3', '2026-12-24', '15:00', 0),
            ('Revisar texto !!!', 'Revisar texto', None, None, 3),
            ('Comprar 2 kg de arroz', 'Comprar 2 kg de arroz', None, None, 0),
        ]
        erros = []
        for txt, tit, d, h, pr in casos_:
            r = D.interpretar(txt, AG)
            if (r['titulo'], r['data'], r['hora'], r['prioridade']) != (tit, d, h, pr):
                erros.append(f'{txt!r} → {r["titulo"]!r} {r["data"]} {r["hora"]} {r["prioridade"]}')
        assert not erros, '; '.join(erros)
        r = D.interpretar('Remédio todo dia às 8h', AG)
        assert r['repetir']['freq'] == 'dia' and r['data'] == '2026-12-25' and r['hora'] == '08:00', r
        r = D.interpretar('Academia toda segunda', AG)
        assert r['repetir'] == {'freq': 'semana', 'intervalo': 1, 'dias': [0], 'fim': None} \
            and r['data'] == '2026-12-28' and r['titulo'] == 'Academia', r
        r = D.interpretar('a cada 2 semanas regar plantas', AG)
        assert r['repetir']['intervalo'] == 2 and r['titulo'] == 'regar plantas', r
        assert D.interpretar('Mercado #casa #compras', AG)['etiquetas'] == ['casa', 'compras']

    @caso
    def repeticao():
        d = date(2026, 1, 31)
        assert D.proxima_data(d, {'freq': 'dia', 'intervalo': 3}) == date(2026, 2, 3)
        assert D.proxima_data(d, {'freq': 'mes', 'intervalo': 1}) == date(2026, 2, 28)     # fim do mês
        assert D.proxima_data(date(2024, 2, 29), {'freq': 'ano', 'intervalo': 1}) == date(2025, 2, 28)
        assert D.proxima_data(date(2026, 12, 24), {'freq': 'semana', 'intervalo': 1}) == date(2026, 12, 31)
        uteis = {'freq': 'semana', 'intervalo': 1, 'dias': [0, 1, 2, 3, 4]}
        assert D.proxima_data(date(2026, 12, 25), uteis) == date(2026, 12, 28)          # sexta → segunda
        quinz = {'freq': 'semana', 'intervalo': 2, 'dias': [1, 3]}                         # ter e qui, quinzenal
        assert D.proxima_data(date(2026, 12, 22), quinz) == date(2026, 12, 24)
        assert D.proxima_data(date(2026, 12, 24), quinz) == date(2027, 1, 5)
        assert D.proxima_data(d, {'freq': 'dia', 'intervalo': 1, 'fim': '2026-01-31'}) is None
        assert D.descrever_repeticao(uteis) == 'Dias úteis'
        # concluir um que repete: cópia concluída e a data avança
        l = D.Loja(nova_pasta('rep'))
        i = l.adicionar('Remédio', data='2026-12-24', hora='08:00', repetir={'freq': 'dia', 'intervalo': 1})
        assert l.concluir(i, agora=AG) == date(2026, 12, 25)
        x = l.lembrete(i)
        assert x['data'] == '2026-12-25' and not x['concluido']
        assert [y['titulo'] for y in l.filtrar('concluidos')] == ['Remédio']

    @caso
    def avisos_com_relogio_falso():
        l = D.Loja(nova_pasta('avisos'))
        agora = [datetime(2026, 12, 24, 9, 0)]
        mostrados = []
        ag = D.Agendador(l, lambda x, k: mostrados.append((x['titulo'], k.split('|')[0])), lambda: agora[0])
        i = l.adicionar('Reunião', data='2026-12-24', hora='10:00', antes=15)
        l.adicionar('Dia inteiro', data='2026-12-24')                    # avisa às 9h
        l.adicionar('Velho', data='2026-12-20', hora='08:00')            # perdido há dias: não avisa
        l.adicionar('Sem data')
        espera = ag.verificar()
        assert mostrados == [('Dia inteiro', 'hora')], mostrados
        assert espera == 60, espera                                      # o próximo (9h45) passa do teto
        agora[0] = datetime(2026, 12, 24, 9, 44, 30)
        assert ag.verificar() == 31
        agora[0] = datetime(2026, 12, 24, 9, 45)
        ag.verificar()
        assert mostrados[-1] == ('Reunião', 'antes'), mostrados
        agora[0] = datetime(2026, 12, 24, 10, 0, 5)
        ag.verificar()
        ag.verificar()                                                   # não repete
        assert mostrados[-1] == ('Reunião', 'hora') and len(mostrados) == 3, mostrados
        # Adiar 15 min: avisa de novo às 10h15
        assert l.adiar(i, 'adiar15', agora[0]) == datetime(2026, 12, 24, 10, 15)
        agora[0] = datetime(2026, 12, 24, 10, 15)
        ag.verificar()
        assert mostrados[-1] == ('Reunião', 'adiado') and len(mostrados) == 4
        assert l.adiar(i, 'amanha', agora[0]) == datetime(2026, 12, 25, 10, 0)
        l.concluir(i)
        agora[0] = datetime(2026, 12, 25, 10, 0)
        ag.verificar()
        assert len(mostrados) == 4, 'avisou um lembrete concluído'
        # computador ligado às 8h20, lembrete das 8h: ainda avisa (até 12 h de atraso)
        l.adicionar('Remédio', data='2026-12-26', hora='08:00')
        agora[0] = datetime(2026, 12, 26, 8, 20)
        ag.verificar()
        assert mostrados[-1] == ('Remédio', 'hora')
        tit, corpo = D.texto_aviso(l.filtrar('todos')[-1], 'hora|', agora[0])
        assert tit == 'Remédio' and corpo.startswith('Atrasado: Hoje, 08:00'), (tit, corpo)

    @caso
    def servico_de_avisos_responde():
        av_mod = carregar('avisos', (Path(LIB) / 'avisos.py') if (Path(LIB) / 'avisos.py').exists()
                          else '/usr/local/bin/macbook-lembretes-avisos')
        l = D.Loja(nova_pasta('servico'))
        i = l.adicionar('Pagar conta', data='2026-12-24', hora='10:00')
        av = av_mod.Avisos(l)
        chamados = []
        av_mod.QProcess.startDetached = staticmethod(lambda *a: chamados.append(a))
        av.responder(i, 'adiar60')
        assert D.de_iso(l.lembrete(i)['adiado']) > datetime.now() + timedelta(minutes=58)
        av.responder(i, 'default')
        assert chamados and chamados[0][1] == ['--mostrar', i], chamados
        av.responder(i, 'concluir')
        assert l.lembrete(i)['concluido']
        assert 'concluir' in av_mod.ACOES and 'adiar15' in av_mod.ACOES and 'amanha' in av_mod.ACOES

    @caso
    def widget_da_central_usa_a_mesma_loja():
        os.environ['POMAR_LEMBRETES_LIB'] = LIB
        os.environ['MACBOOK_NOTIF_CONFIG'] = os.path.join(TMP, 'notif-cfg')
        os.environ['MACBOOK_NOTIF_DADOS'] = os.path.join(TMP, 'notif-dados')
        os.environ['MACBOOK_NOTIF_CACHE'] = os.path.join(TMP, 'notif-cache')
        shutil.rmtree(D.dir_dados(), ignore_errors=True)
        n = carregar('notificacoes', NOTIF)
        cfg = n.Config(os.path.join(n.dir_config(), 'config.json'))
        cfg['lembretes'] = ['Comprar pão', 'Ligar para o banco']               # o formato antigo
        w = n.Lembretes(cfg)
        assert w.loja is not None, 'o widget não achou a loja do app'
        assert n.Config(cfg.caminho)['lembretes'] == [], 'não migrou'
        loja = D.Loja()
        assert [x['titulo'] for x in loja.lembretes()] == ['Comprar pão', 'Ligar para o banco']
        w.adicionar('Dentista amanhã às 9h')
        x = D.Loja().filtrar('todos')[-1]
        assert x['titulo'] == 'Dentista' and x['hora'] == '09:00', x
        assert w.itens()[0] == 'Dentista', w.itens()                          # com data vem primeiro
        w.concluir(0)
        assert D.Loja().lembrete(x['id'])['concluido']
        loja.adicionar('Feito no app')                                         # o app grava; o widget vê
        assert 'Feito no app' in w.itens()
        w.resize(332, w.height())
        assert not w.grab().isNull()
        del os.environ['POMAR_LEMBRETES_LIB']

    @caso
    def enter_de_verdade_no_campo_nao_derruba():
        """Enter pelo teclado no "Adicionar Lembrete": a lista é refeita dentro do keyPressEvent do próprio campo.
        Se o campo antigo for apagado na hora, o QLineEdit continua o evento num objeto morto (SIGSEGV)."""
        from PyQt5.QtCore import Qt
        from PyQt5.QtTest import QTest
        L = carregar('lembretes_app', APP)
        shutil.rmtree(D.dir_dados(), ignore_errors=True)
        j = L.Janela(D.Loja())
        j.resize(900, 600)
        j.show()
        j.nova_lista({'nome': 'Casa', 'cor': 'azul', 'icone': 'lista'})
        for n in range(3):
            campo = j.nova.campo
            campo.setFocus()
            QTest.keyClicks(campo, f'Regar o pomar {n}')
            QTest.keyClick(campo, Qt.Key_Return)
            app.processEvents()
        assert [l['titulo'] for l in j.loja.filtrar(j.chave)] == [f'Regar o pomar {n}' for n in range(3)], \
            j.loja.filtrar(j.chave)
        j.close()

    @caso
    def janela_adiciona_conclui_e_lista():
        L = carregar('lembretes_app', APP)
        shutil.rmtree(D.dir_dados(), ignore_errors=True)
        j = L.Janela(D.Loja())
        j.resize(900, 600)
        j.show()
        ident = j.nova_lista({'nome': 'Mercado', 'cor': 'verde', 'icone': 'carrinho'})
        assert j.chave == ident and j.t_nome.text() == 'Mercado'
        j.nova.campo.setText('Leite amanhã às 8h !')
        assert j.nova.dica.isVisibleTo(j) and 'Amanhã, 08:00' in j.nova.dica.text(), j.nova.dica.text()
        j.nova.campo.returnPressed.emit()
        l = j.loja.filtrar(ident)[0]
        assert (l['titulo'], l['hora'], l['prioridade']) == ('Leite', '08:00', 1), l
        assert l['id'] in j.linhas and j.t_conta.text() == '1'
        j.lateral.escolher('hoje')
        j.nova.campo.setText('Ligar para a escola')
        j.nova.campo.returnPressed.emit()
        assert j.loja.filtrar('hoje')[0]['data'] == date.today().isoformat(), 'em Hoje não ganhou a data de hoje'
        j.lateral.escolher('agendados')
        assert j.loja.contagem('agendados') == 2
        j.lateral.escolher(ident)
        j.linhas[l['id']].circ.clicado.emit()
        app.processEvents()
        QApplication.processEvents()
        assert j.loja.lembrete(l['id'])['concluido']
        import time
        time.sleep(0.05)
        app.processEvents()
        assert l['id'] not in j.linhas, 'o concluído não sumiu da lista'
        j.a_concluidos.trigger()
        assert l['id'] in j.linhas, 'Mostrar Concluídos não mostrou'
        # detalhes: repetição semanal e aviso antecipado
        d = L.Detalhes(j, j.loja, j.loja.lembrete(l['id']))
        d.repetir.setCurrentIndex(3)
        d._repetir_mudou(3)
        d.antes.setCurrentIndex(2)
        v = d.valores()
        assert v['repetir']['freq'] == 'semana' and v['antes'] == 15 and v['data'], v
        # subtarefa (⌘]) e de volta (⌘[)
        a = j.loja.adicionar('Pai', ident)
        b = j.loja.adicionar('Filho', ident)
        j.reconstruir()
        j.selecionar(b)
        j.recuar_atual()
        assert j.loja.lembrete(b)['pai'] == a
        assert j.linhas[b].nivel == 1
        j.desrecuar_atual()
        assert j.loja.lembrete(b)['pai'] is None
        m = j.menu_lembrete(a, j.mapToGlobal(j.rect().center()))
        assert 'Mover para' in [x.text() for x in m.actions()]
        m.close()
        assert not j.grab().isNull()
        os.environ['MACBOOK_APARENCIA'] = 'escuro'
        j._aparencia()
        assert L.cores()['fundo'].lightness() < 60
        os.environ['MACBOOK_APARENCIA'] = 'claro'
        j.close()

    so = os.environ.get('SO', '')
    sel = [c for c in casos if so in c.__name__]
    ok = 0
    for c in sel:
        try:
            c()
            ok += 1
            print(f'OK    lembretes: {c.__name__.replace("_", " ")}')
        except Exception as e:
            print(f'FALHA lembretes: {c.__name__.replace("_", " ")}\n        → {e!r}')
            if os.environ.get('DEPURAR'):
                traceback.print_exc()
    print(f'== Lembretes: {ok}/{len(sel)} OK')
    shutil.rmtree(TMP, ignore_errors=True)
    sys.stdout.flush()
    os._exit(0 if ok == len(sel) else 1)


if __name__ == '__main__':
    main()
