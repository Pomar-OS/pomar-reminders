"""Lembretes do Pomar OS: os dados, sem interface (usados pelo app, pelo serviço de avisos e pelo widget da Central).

- Um arquivo só, ~/.local/share/pomar/lembretes/lembretes.json, gravado com trava (fcntl), arquivo temporário,
  fsync e troca atômica; a versão anterior fica em lembretes.json.bak (lida se o principal se corromper).
- Listas (nome, cor, ícone) e lembretes (título, notas, data, hora, prioridade, sinalizado, etiquetas, subtarefas,
  repetição, aviso antecipado, adiamento, concluído).
- `interpretar()`: datas em português ao digitar ("amanhã às 10h", "sexta", "dia 5", "toda segunda", "!!", "#casa").
- `proxima_data()`: repetição diária, semanal (com dias da semana), mensal, anual e "a cada N".
- `Agendador`: quais avisos disparar agora e quando acordar de novo (relógio injetável nos testes).

Ambiente: POMAR_LEMBRETES_DADOS (pasta dos dados; senão $XDG_DATA_HOME/pomar/lembretes).
"""
import calendar
import copy
import fcntl
import json
import os
import re
import uuid
from contextlib import contextmanager
from datetime import date, datetime, time, timedelta

__version__ = '1.0'
VERSAO_DADOS = 1

# Cores das listas, na ordem do seletor do macOS (nome gravado → cor)
CORES = [('vermelho', '#FF3B30'), ('laranja', '#FF9500'), ('amarelo', '#FFCC00'), ('verde', '#34C759'),
         ('ciano', '#5AC8FA'), ('azul', '#0A84FF'), ('indigo', '#5856D6'), ('rosa', '#FF2D55'), ('roxo', '#AF52DE'),
         ('marrom', '#A2845E'), ('cinza', '#8E8E93'), ('grafite', '#5B5B60')]
COR = dict(CORES)
ICONES = ['lista', 'estrela', 'coracao', 'casa', 'carrinho', 'maleta', 'livro', 'presente', 'aviao', 'musica',
          'sino', 'bandeira']
# Listas inteligentes: chave, nome, cor
INTELIGENTES = [('hoje', 'Hoje', '#0A84FF'), ('agendados', 'Agendados', '#FF3B30'), ('todos', 'Todos', '#5B5B60'),
                ('sinalizados', 'Sinalizados', '#FF9500'), ('concluidos', 'Concluídos', '#8E8E93')]
HORA_DIA_INTEIRO = time(9, 0)            # lembrete só com data: avisa às 9h, como no macOS
JANELA_ATRASO = timedelta(hours=12)      # avisos perdidos (computador desligado) até 12 h atrás ainda aparecem
ADIAMENTOS = {'adiar15': 15, 'adiar60': 60}
LISTA_PADRAO = {'id': 'lembretes', 'nome': 'Lembretes', 'cor': 'azul', 'icone': 'lista'}


def dir_dados():
    d = os.environ.get('POMAR_LEMBRETES_DADOS')
    if not d:
        base = os.environ.get('XDG_DATA_HOME') or os.path.expanduser('~/.local/share')
        d = os.path.join(base, 'pomar', 'lembretes')
    os.makedirs(d, exist_ok=True)
    return d


def novo_id():
    return uuid.uuid4().hex[:12]


def iso(dt):
    return dt.strftime('%Y-%m-%dT%H:%M:%S') if dt else None


def de_iso(s):
    try:
        return datetime.strptime(s[:19], '%Y-%m-%dT%H:%M:%S') if s else None
    except (TypeError, ValueError):
        return None


def ler_data(s):
    try:
        return datetime.strptime(s, '%Y-%m-%d').date() if s else None
    except (TypeError, ValueError):
        return None


def ler_hora(s):
    try:
        return datetime.strptime(s, '%H:%M').time() if s else None
    except (TypeError, ValueError):
        return None


def vazio():
    return {'versao': VERSAO_DADOS, 'listas': [dict(LISTA_PADRAO)], 'lembretes': []}


def lembrete_novo(titulo, lista, **campos):
    l = {'id': novo_id(), 'lista': lista, 'titulo': titulo, 'notas': '', 'data': None, 'hora': None,
         'prioridade': 0, 'sinalizado': False, 'etiquetas': [], 'pai': None, 'repetir': None, 'antes': None,
         'adiado': None, 'avisos': [], 'concluido': False, 'concluido_em': None, 'criado': iso(datetime.now()),
         'url': ''}
    l.update(campos)
    return l


def normalizar(d):
    """Completa campos que faltam (arquivo antigo ou escrito à mão) e descarta o que não é lembrete."""
    if not isinstance(d, dict):
        d = vazio()
    d.setdefault('versao', VERSAO_DADOS)
    listas = [x for x in d.get('listas', []) if isinstance(x, dict) and x.get('id')]
    if not listas:
        listas = [dict(LISTA_PADRAO)]
    for x in listas:
        x.setdefault('nome', 'Lista')
        x['cor'] = x.get('cor') if x.get('cor') in COR else 'azul'
        x['icone'] = x.get('icone') if x.get('icone') in ICONES else 'lista'
    d['listas'] = listas
    ids = {x['id'] for x in listas}
    out = []
    for x in d.get('lembretes', []):
        if not isinstance(x, dict) or not x.get('id'):
            continue
        base = lembrete_novo('', listas[0]['id'])
        base.update(x)
        if base['lista'] not in ids:
            base['lista'] = listas[0]['id']
        out.append(base)
    d['lembretes'] = out
    return d


# ---------------------------------------------------------------- armazenamento

class Loja:
    """Lê e grava os lembretes. Cada alteração relê o arquivo dentro da trava: o app, o widget da Central e o
    serviço de avisos podem gravar ao mesmo tempo sem perder nada."""

    def __init__(self, pasta=None):
        self.pasta = pasta or dir_dados()
        os.makedirs(self.pasta, exist_ok=True)
        self.caminho = os.path.join(self.pasta, 'lembretes.json')
        self.dados = vazio()
        self._mtime = None
        self.carregar()

    # ---------- disco
    def _ler(self):
        for c in (self.caminho, self.caminho + '.bak'):
            try:
                with open(c, encoding='utf-8') as f:
                    return normalizar(json.load(f))
            except FileNotFoundError:
                continue
            except (OSError, ValueError):
                continue                       # corrompido: tenta a cópia anterior
        return vazio()

    def carregar(self):
        self.dados = self._ler()
        self._mtime = self.mtime()
        return self.dados

    def mtime(self):
        try:
            return os.stat(self.caminho).st_mtime_ns
        except OSError:
            return None

    def mudou_fora(self):
        """O arquivo foi alterado por outro processo desde a última leitura?"""
        return self.mtime() != self._mtime

    def recarregar_se_mudou(self):
        if self.mudou_fora():
            self.carregar()
            return True
        return False

    def _gravar(self):
        tmp = self.caminho + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(self.dados, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())
        if os.path.exists(self.caminho):
            try:
                os.replace(self.caminho, self.caminho + '.bak')
            except OSError:
                pass
        os.replace(tmp, self.caminho)
        try:
            fd = os.open(self.pasta, os.O_RDONLY)
            os.fsync(fd)
            os.close(fd)
        except OSError:
            pass
        self._mtime = self.mtime()

    @contextmanager
    def alterar(self):
        """with loja.alterar() as d: ...  (relê, aplica e grava, sob a trava)"""
        with open(os.path.join(self.pasta, 'lembretes.lock'), 'a') as trava:
            fcntl.flock(trava, fcntl.LOCK_EX)
            try:
                self.dados = self._ler()
                yield self.dados
                self._gravar()
            finally:
                fcntl.flock(trava, fcntl.LOCK_UN)

    # ---------- consultas
    def listas(self):
        return self.dados['listas']

    def lista(self, ident):
        return next((x for x in self.dados['listas'] if x['id'] == ident), None)

    def lembretes(self):
        return self.dados['lembretes']

    def lembrete(self, ident):
        return next((x for x in self.dados['lembretes'] if x['id'] == ident), None)

    def filhos(self, ident):
        return [x for x in self.dados['lembretes'] if x.get('pai') == ident]

    def etiquetas(self):
        s = set()
        for x in self.dados['lembretes']:
            if not x['concluido']:
                s.update(x.get('etiquetas') or [])
        return sorted(s, key=str.lower)

    def filtrar(self, chave, hoje=None, busca=''):
        """Lembretes de uma lista (id), de uma lista inteligente ('hoje'...) ou de uma etiqueta ('#casa')."""
        hoje = hoje or date.today()
        ls = self.dados['lembretes']
        if chave == 'hoje':
            r = [x for x in ls if not x['concluido'] and ler_data(x['data']) and ler_data(x['data']) <= hoje]
        elif chave == 'agendados':
            r = [x for x in ls if not x['concluido'] and x['data']]
        elif chave == 'todos':
            r = [x for x in ls if not x['concluido']]
        elif chave == 'sinalizados':
            r = [x for x in ls if not x['concluido'] and x['sinalizado']]
        elif chave == 'concluidos':
            r = [x for x in ls if x['concluido']]
        elif isinstance(chave, str) and chave.startswith('#'):
            r = [x for x in ls if chave[1:] in (x.get('etiquetas') or [])]
        else:
            r = [x for x in ls if x['lista'] == chave]
        if busca:                                   # a busca vale para todas as listas, como no macOS
            b = sem_acento(busca)
            r = [x for x in ls if b in sem_acento(x['titulo'] + ' ' + x.get('notas', ''))]
        return r

    def contagem(self, chave, hoje=None):
        return len(self.filtrar(chave, hoje))

    def contagem_lista(self, ident):
        return len([x for x in self.dados['lembretes'] if x['lista'] == ident and not x['concluido']])

    def pendentes(self, limite=None, hoje=None):
        """Para o widget da Central: não concluídos, sem subtarefas; os com data primeiro, pela data."""
        r = [x for x in self.dados['lembretes'] if not x['concluido'] and not x.get('pai')]
        r.sort(key=lambda x: (0 if x['data'] else 1, x['data'] or '', x['hora'] or '99', x['criado'] or ''))
        return r[:limite] if limite else r

    # ---------- alterações
    def adicionar(self, titulo, lista=None, **campos):
        titulo = (titulo or '').strip()
        with self.alterar() as d:
            lista = lista if any(x['id'] == lista for x in d['listas']) else d['listas'][0]['id']
            l = lembrete_novo(titulo, lista, **campos)
            if not campos.get('etiquetas'):
                l['etiquetas'] = etiquetas_de(titulo + ' ' + l.get('notas', ''))
            d['lembretes'].append(l)
        return l['id']

    def atualizar(self, ident, **campos):
        with self.alterar() as d:
            l = next((x for x in d['lembretes'] if x['id'] == ident), None)
            if l is None:
                return False
            if ('data' in campos and campos['data'] != l['data']) or ('hora' in campos and campos['hora'] != l['hora']):
                l['avisos'], l['adiado'] = [], None        # data nova: os avisos valem de novo
            l.update(campos)
            if 'titulo' in campos or 'notas' in campos:
                l['etiquetas'] = sorted(set(l.get('etiquetas') or []) | set(etiquetas_de(l['titulo'] + ' '
                                                                                         + l.get('notas', ''))))
        return True

    def concluir(self, ident, feito=True, agora=None):
        """Conclui (ou desmarca). Repetindo: fica uma cópia concluída e o lembrete vai para a próxima data."""
        agora = agora or datetime.now()
        with self.alterar() as d:
            l = next((x for x in d['lembretes'] if x['id'] == ident), None)
            if l is None:
                return None
            if feito and l.get('repetir') and l['data']:
                prox = proxima_data(ler_data(l['data']), l['repetir'])
                if prox:
                    copia = copy.deepcopy(l)
                    copia.update(id=novo_id(), repetir=None, concluido=True, concluido_em=iso(agora), avisos=[],
                                 adiado=None)
                    d['lembretes'].append(copia)
                    l.update(data=prox.isoformat(), avisos=[], adiado=None)
                    return prox
            l['concluido'] = bool(feito)
            l['concluido_em'] = iso(agora) if feito else None
            l['adiado'] = None
            for f in d['lembretes']:                     # concluir o pai conclui as subtarefas
                if feito and f.get('pai') == ident and not f['concluido']:
                    f.update(concluido=True, concluido_em=iso(agora))
        return True

    def adiar(self, ident, como, agora=None):
        """como: minutos (int), 'adiar15', 'adiar60' ou 'amanha' (amanhã na mesma hora, ou às 9h)."""
        agora = agora or datetime.now()
        if como in ADIAMENTOS:
            como = ADIAMENTOS[como]
        if como == 'amanha':
            l = self.lembrete(ident)
            h = ler_hora(l['hora']) if l else None
            quando = datetime.combine(agora.date() + timedelta(days=1), h or HORA_DIA_INTEIRO)
        else:
            quando = (agora + timedelta(minutes=int(como))).replace(second=0, microsecond=0)
        return self.atualizar_adiado(ident, quando)

    def atualizar_adiado(self, ident, quando):
        with self.alterar() as d:
            l = next((x for x in d['lembretes'] if x['id'] == ident), None)
            if l is None:
                return None
            l['adiado'] = iso(quando)
        return quando

    def apagar(self, ident):
        with self.alterar() as d:
            fora = {ident} | {x['id'] for x in d['lembretes'] if x.get('pai') == ident}
            d['lembretes'] = [x for x in d['lembretes'] if x['id'] not in fora]

    def apagar_concluidos(self, lista=None):
        with self.alterar() as d:
            d['lembretes'] = [x for x in d['lembretes'] if not (x['concluido'] and (lista is None or x['lista'] == lista))]

    def mover(self, ident, para_lista=None, antes_de=None):
        """Troca de lista e/ou de posição (antes de outro lembrete)."""
        with self.alterar() as d:
            ls = d['lembretes']
            l = next((x for x in ls if x['id'] == ident), None)
            if l is None:
                return
            if para_lista:
                l['lista'] = para_lista
                for f in ls:
                    if f.get('pai') == ident:
                        f['lista'] = para_lista
            if antes_de and antes_de != ident:
                ls.remove(l)
                i = next((k for k, x in enumerate(ls) if x['id'] == antes_de), len(ls))
                ls.insert(i, l)

    def recuar(self, ident, pai):
        """Vira subtarefa de `pai` (⌘]) ou volta a ser lembrete (pai=None, ⌘[)."""
        with self.alterar() as d:
            l = next((x for x in d['lembretes'] if x['id'] == ident), None)
            p = next((x for x in d['lembretes'] if x['id'] == pai), None) if pai else None
            if l is None or (pai and (p is None or p.get('pai') or pai == ident)):
                return False
            if pai and any(x.get('pai') == ident for x in d['lembretes']):
                return False                                  # só um nível, como no macOS
            l['pai'] = pai
            if p:
                l['lista'] = p['lista']
        return True

    # ---------- listas
    def nova_lista(self, nome, cor='azul', icone='lista'):
        with self.alterar() as d:
            x = {'id': novo_id(), 'nome': nome.strip() or 'Nova Lista', 'cor': cor if cor in COR else 'azul',
                 'icone': icone if icone in ICONES else 'lista'}
            d['listas'].append(x)
        return x['id']

    def editar_lista(self, ident, **campos):
        with self.alterar() as d:
            x = next((y for y in d['listas'] if y['id'] == ident), None)
            if x:
                x.update({k: v for k, v in campos.items() if k in ('nome', 'cor', 'icone')})

    def apagar_lista(self, ident):
        with self.alterar() as d:
            if len(d['listas']) <= 1:
                return False
            d['listas'] = [x for x in d['listas'] if x['id'] != ident]
            d['lembretes'] = [x for x in d['lembretes'] if x['lista'] != ident]
        return True

    # ---------- o widget antigo da Central guardava só textos em config.json
    def importar_textos(self, textos):
        textos = [t.strip() for t in textos if isinstance(t, str) and t.strip()]
        if not textos:
            return 0
        with self.alterar() as d:
            lista = d['listas'][0]['id']
            for t in textos:
                d['lembretes'].append(lembrete_novo(t, lista, etiquetas=etiquetas_de(t)))
        return len(textos)


# ---------------------------------------------------------------- textos

_TRAD = str.maketrans('áàâãäéèêëíìîïóòôõöúùûüçÁÀÂÃÄÉÈÊËÍÌÎÏÓÒÔÕÖÚÙÛÜÇ',
                      'aaaaaeeeeiiiiooooouuuucAAAAAEEEEIIIIOOOOOUUUUC')


def sem_acento(s):
    """Minúsculas sem acento, com o MESMO comprimento (as posições valem no texto original)."""
    return (s or '').translate(_TRAD).lower()


def etiquetas_de(texto):
    return sorted({m.group(1) for m in re.finditer(r'(?:^|\s)#([^\s#!,.;:]+)', texto or '')})


DIAS_SEMANA = ['segunda', 'terca', 'quarta', 'quinta', 'sexta', 'sabado', 'domingo']
NOMES_DIAS = ['segunda-feira', 'terça-feira', 'quarta-feira', 'quinta-feira', 'sexta-feira', 'sábado', 'domingo']
MESES = ['janeiro', 'fevereiro', 'marco', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro',
         'novembro', 'dezembro']
NOMES_MESES = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro',
               'novembro', 'dezembro']
NUMEROS = {'um': 1, 'uma': 1, 'dois': 2, 'duas': 2, 'tres': 3, 'quatro': 4, 'cinco': 5, 'seis': 6, 'dez': 10,
           'meia': 0.5}
_DIA = r'(segunda|terca|quarta|quinta|sexta|sabado|domingo)(?:-feira)?s?'
_MES = r'(janeiro|fevereiro|marco|abril|maio|junho|julho|agosto|setembro|outubro|novembro|dezembro|' \
       r'jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez)\.?'
_SOBRAS = {'as', 'a', 'ao', 'no', 'na', 'em', 'de', 'do', 'da', 'dia', 'para', 'pra', 'e', 'ate', 'proxima',
           'proximo', 'que', 'vem', 'pelas', 'pela', 'lá', 'la', 'todo', 'toda', 'cada'}


def _mes(nome):
    nome = nome.rstrip('.')
    for i, m in enumerate(MESES):
        if m.startswith(nome[:3]):
            return i + 1
    return None


def _num(s):
    return float(NUMEROS[s]) if s in NUMEROS else float(s)


def somar_meses(d, n):
    m = d.month - 1 + n
    a, m = d.year + m // 12, m % 12 + 1
    return date(a, m, min(d.day, calendar.monthrange(a, m)[1]))


def _proximo_dia_semana(hoje, wd, pular_hoje=False):
    delta = (wd - hoje.weekday()) % 7
    if delta == 0 and pular_hoje:
        delta = 7
    return hoje + timedelta(days=delta)


def interpretar(texto, agora=None):
    """'Ligar para o banco amanhã às 10h !! #trabalho' →
    {'titulo': 'Ligar para o banco', 'data': '2026-12-25', 'hora': '10:00', 'prioridade': 2,
     'etiquetas': ['trabalho'], 'repetir': None, 'achados': ['amanhã às 10h', ...]}"""
    agora = agora or datetime.now()
    hoje = agora.date()
    t = texto or ''
    n = sem_acento(t)
    usados = []
    res = {'data': None, 'hora': None, 'prioridade': 0, 'etiquetas': [], 'repetir': None}
    estado = {'dia': None, 'hora': None, 'periodo': None, 'rel': None, 'semana_dia': None}

    def livre(a, b):
        return all(b <= x or a >= y for x, y in usados)

    def achar(padrao, fazer):
        for m in re.finditer(padrao, n):
            if livre(m.start(), m.end()) and fazer(m) is not False:
                usados.append((m.start(), m.end()))

    # repetição
    def rep(freq, intervalo=1, dias=None):
        def f(m):
            if res['repetir']:
                return False
            res['repetir'] = {'freq': freq, 'intervalo': intervalo, 'dias': dias or [], 'fim': None}
        return f
    achar(r'\b(?:todos os dias|todo dia|diariamente)\b(?! util)', rep('dia'))
    achar(r'\b(?:todos os dias uteis|todo dia util|dias uteis)\b', rep('semana', 1, [0, 1, 2, 3, 4]))
    achar(r'\b(?:toda semana|todas as semanas|semanalmente)\b', rep('semana'))
    achar(r'\b(?:todo mes|todos os meses|mensalmente)\b', rep('mes'))
    achar(r'\b(?:todo ano|todos os anos|anualmente)\b', rep('ano'))

    def toda_dia(m):
        if res['repetir']:
            return False
        wd = DIAS_SEMANA.index(m.group(1))
        res['repetir'] = {'freq': 'semana', 'intervalo': 1, 'dias': [wd], 'fim': None}
        estado['semana_dia'] = wd
    achar(r'\btod[ao]s? (?:as |os )?' + _DIA + r'\b', toda_dia)

    def a_cada(m):
        if res['repetir']:
            return False
        un = m.group(2)
        freq = 'dia' if un.startswith('dia') else 'semana' if un.startswith('semana') else \
            'mes' if un.startswith('mes') else 'ano'
        res['repetir'] = {'freq': freq, 'intervalo': max(1, int(_num(m.group(1)))), 'dias': [], 'fim': None}
    achar(r'\ba cada (\d+|um|uma|dois|duas|tres|quatro|cinco|seis|dez) (dias?|semanas?|mes(?:es)?|anos?)\b', a_cada)

    # tempo relativo
    def relativo(m):
        q = _num(m.group(1))
        un = m.group(2)
        if un.startswith('min'):
            estado['rel'] = timedelta(minutes=q)
        elif un.startswith('h'):
            estado['rel'] = timedelta(hours=q)
        elif un.startswith('dia'):
            estado['dia'] = hoje + timedelta(days=int(q))
        elif un.startswith('semana'):
            estado['dia'] = hoje + timedelta(weeks=int(q))
        else:
            estado['dia'] = somar_meses(hoje, int(q))
    achar(r'\b(?:daqui a|daqui|em|dentro de) (\d+|um|uma|dois|duas|tres|quatro|cinco|seis|dez|meia) '
          r'(minutos?|min|horas?|h|dias?|semanas?|mes(?:es)?)\b', relativo)

    # datas
    def fixa(d):
        def f(m):
            if estado['dia']:
                return False
            estado['dia'] = d
        return f
    achar(r'\bdepois de amanha\b', fixa(hoje + timedelta(days=2)))
    achar(r'\bamanha\b', fixa(hoje + timedelta(days=1)))
    achar(r'\bhoje\b', fixa(hoje))
    achar(r'\b(?:(?:na|no) )?(?:(?:proxima|proximo) )?(?:semana que vem|proxima semana)\b',
          fixa(_proximo_dia_semana(hoje, 0, True)))
    achar(r'\b(?:(?:no) )?(?:mes que vem|proximo mes)\b', fixa(somar_meses(hoje.replace(day=1), 1)))
    achar(r'\b(?:no |neste |nesse )?fim de semana\b', fixa(_proximo_dia_semana(hoje, 5)))

    def explicita(m):
        if estado['dia']:
            return False
        g = m.groupdict()
        dia = int(g['d'])
        mes = int(g['m']) if g.get('m') and g['m'].isdigit() else (_mes(g['m']) if g.get('m') else None)
        ano = int(g['a']) if g.get('a') else None
        if ano is not None and ano < 100:
            ano += 2000
        try:
            if mes is None:                                  # "dia 5": este mês ou o próximo
                d = date(hoje.year, hoje.month, dia) if dia <= calendar.monthrange(hoje.year, hoje.month)[1] \
                    else None
                if d is None or d < hoje:
                    p = somar_meses(hoje.replace(day=1), 1)
                    d = date(p.year, p.month, min(dia, calendar.monthrange(p.year, p.month)[1]))
            else:
                d = date(ano or hoje.year, mes, dia)
                if ano is None and d < hoje:
                    d = date(hoje.year + 1, mes, dia)
        except ValueError:
            return False
        estado['dia'] = d
    achar(r'\b(?:(?:no|em|para) )?(?:dia )?(?P<d>\d{1,2}) de ' + _MES.replace('(', '(?P<m>', 1)
          + r'(?: de (?P<a>\d{4}))?\b', explicita)
    achar(r'\b(?:(?:no|em|para) )?(?:dia )?(?P<d>\d{1,2})/(?P<m>\d{1,2})(?:/(?P<a>\d{2,4}))?\b', explicita)
    achar(r'\b(?:(?:no|em|para) )?dia (?P<d>\d{1,2})\b', explicita)

    def dia_semana(m):
        if estado['dia']:
            return False
        wd = DIAS_SEMANA.index(m.group(2))
        pular = bool(m.group(1)) or bool(m.group(3))
        estado['dia'] = _proximo_dia_semana(hoje, wd, pular)
    achar(r'\b(?:(?:na|no|nesta|neste|esta|este) )?((?:proxima|proximo) )?' + _DIA + r'( que vem)?\b', dia_semana)

    # hora
    def hora(m):
        if estado['hora']:
            return False
        g = m.groupdict()
        h = int(g['h'])
        mi = int(g.get('mi') or g.get('mi2') or 0)
        per = g.get('per') or ''
        if 'tarde' in per or 'noite' in per:
            if h < 12:
                h += 12
        elif 'manha' in per or 'madrugada' in per:
            h = 0 if h == 12 else h
        if h > 23 or mi > 59:
            return False
        estado['hora'] = time(h, mi)
    achar(r'\b(?:as |a |ao )?(?:meio-dia|meio dia)\b', lambda m: estado.update(hora=time(12, 0)) if not estado['hora']
          else False)
    achar(r'\b(?:a |as )?(?:meia-noite|meia noite)\b', lambda m: estado.update(hora=time(0, 0)) if not estado['hora']
          else False)
    _per = r'(?:\s?(?P<per>da manha|da tarde|da noite|da madrugada))?'
    achar(r'\b(?:(?:as|a|ao|pelas) )?(?P<h>\d{1,2})(?::(?P<mi>\d{2})|h(?P<mi2>\d{2})?|\s?horas?)' + _per
          + r'(?![\w/])', hora)
    achar(r'\b(?:as|pelas) (?P<h>\d{1,2})' + _per + r'(?![\w:/])', hora)
    achar(r'\b(?P<h>\d{1,2})' + r'\s?(?P<per>da manha|da tarde|da noite|da madrugada)\b', hora)

    def periodo(m):
        p = m.group(1)
        estado['periodo'] = time(9, 0) if 'manha' in p else time(15, 0) if 'tarde' in p else time(20, 0)
    achar(r'\b(?:de|pela|a) (manha|tarde|noite)\b', periodo)

    # prioridade e etiquetas
    def prio(m):
        res['prioridade'] = len(m.group(1))
    achar(r'(?:^|(?<=\s))(!{1,3})(?=\s|$)', prio)

    def etiqueta(m):
        res['etiquetas'].append(t[m.start(1):m.end(1)])
    achar(r'(?:^|(?<=\s))#([^\s#!,.;:]+)', etiqueta)

    # combina
    dia, hr = estado['dia'], estado['hora'] or estado['periodo']
    if estado['rel']:
        quando = agora + estado['rel']
        dia, hr = quando.date(), time(quando.hour, quando.minute)
    if dia is None and res['repetir'] and estado['semana_dia'] is not None:
        dia = _proximo_dia_semana(hoje, estado['semana_dia'])
    if dia is None and res['repetir']:
        dia = hoje if hr is None or datetime.combine(hoje, hr) > agora else proxima_data(hoje, res['repetir'])
    if dia is None and hr is not None:
        dia = hoje if datetime.combine(hoje, hr) > agora else hoje + timedelta(days=1)
    res['data'] = dia.isoformat() if dia else None
    res['hora'] = hr.strftime('%H:%M') if hr else None
    res['achados'] = [t[a:b].strip() for a, b in sorted(usados)]
    # título: o texto sem os trechos reconhecidos e sem as preposições que sobraram nas pontas
    partes, pos = [], 0
    for a, b in sorted(usados):
        partes.append(t[pos:a])
        pos = b
    partes.append(t[pos:])
    titulo = re.sub(r'\s+', ' ', ' '.join(partes)).strip(' ,;-')
    if usados:
        palavras = titulo.split(' ')
        while palavras and sem_acento(palavras[-1]).strip(',.;') in _SOBRAS:
            palavras.pop()
        while palavras and sem_acento(palavras[0]).strip(',.;') in _SOBRAS - {'a', 'e'}:
            palavras.pop(0)
        titulo = ' '.join(palavras).strip(' ,;-')
    res['titulo'] = titulo
    return res


# ---------------------------------------------------------------- repetição

def proxima_data(d, repetir):
    """A data seguinte de um lembrete que se repete (None: a série acabou)."""
    if not d or not repetir:
        return None
    freq, n = repetir.get('freq'), max(1, int(repetir.get('intervalo') or 1))
    dias = sorted(set(repetir.get('dias') or []))
    if freq == 'dia':
        p = d + timedelta(days=n)
    elif freq == 'semana':
        if dias:
            inicio = d - timedelta(days=d.weekday())
            p = None
            for k in range(1, 7 * n + 8):
                c = d + timedelta(days=k)
                if c.weekday() in dias and ((c - inicio).days // 7) % n == 0:
                    p = c
                    break
        else:
            p = d + timedelta(weeks=n)
    elif freq == 'mes':
        p = somar_meses(d, n)
    elif freq == 'ano':
        p = somar_meses(d, 12 * n)
    else:
        return None
    fim = ler_data(repetir.get('fim'))
    return None if (p is None or (fim and p > fim)) else p


def descrever_repeticao(r):
    if not r:
        return 'Nunca'
    n = int(r.get('intervalo') or 1)
    nomes = {'dia': ('Diariamente', 'dias'), 'semana': ('Semanalmente', 'semanas'),
             'mes': ('Mensalmente', 'meses'), 'ano': ('Anualmente', 'anos')}
    base, plural = nomes.get(r.get('freq'), ('Personalizado', ''))
    dias = sorted(r.get('dias') or [])
    if r.get('freq') == 'semana' and dias == [0, 1, 2, 3, 4] and n == 1:
        return 'Dias úteis'
    txt = base if n == 1 else f'A cada {n} {plural}'
    if r.get('freq') == 'semana' and dias:
        txt += ': ' + ', '.join(NOMES_DIAS[k].split('-')[0][:3] for k in dias)
    return txt


# ---------------------------------------------------------------- datas para mostrar

def descrever_data(data, hora=None, hoje=None):
    """'Hoje', 'Amanhã, 10:00', 'Ontem', 'sexta-feira', '05/01/2027'."""
    d = ler_data(data)
    if not d:
        return ''
    hoje = hoje or date.today()
    dif = (d - hoje).days
    if dif == 0:
        s = 'Hoje'
    elif dif == 1:
        s = 'Amanhã'
    elif dif == -1:
        s = 'Ontem'
    elif 1 < dif < 7:
        s = NOMES_DIAS[d.weekday()].capitalize()
    elif d.year == hoje.year:
        s = f'{d.day} de {NOMES_MESES[d.month - 1][:3]}.'
    else:
        s = d.strftime('%d/%m/%Y')
    return f'{s}, {hora}' if hora else s


def atrasado(l, agora=None):
    agora = agora or datetime.now()
    d = ler_data(l.get('data'))
    if not d or l.get('concluido'):
        return False
    h = ler_hora(l.get('hora'))
    return datetime.combine(d, h) + timedelta(minutes=1) <= agora if h else d < agora.date()


# ---------------------------------------------------------------- avisos

def momentos(l):
    """[(quando, chave)] dos avisos de um lembrete: na hora, antecipado e adiado."""
    if l.get('concluido'):
        return []
    out = []
    d = ler_data(l.get('data'))
    if d:
        h = ler_hora(l.get('hora'))
        hora = datetime.combine(d, h or HORA_DIA_INTEIRO)
        out.append((hora, 'hora|' + iso(hora)))
        if h and l.get('antes'):
            a = hora - timedelta(minutes=int(l['antes']))
            out.append((a, 'antes|' + iso(a)))
    a = de_iso(l.get('adiado'))
    if a:
        out.append((a, 'adiado|' + iso(a)))
    return out


class Agendador:
    """Decide os avisos. `agora` é uma função (relógio falso nos testes); `notificar(lembrete, chave)` mostra."""

    def __init__(self, loja, notificar, agora=None):
        self.loja, self.notificar = loja, notificar
        self.agora = agora or datetime.now

    def devidos(self):
        agora = self.agora()
        out = []
        for l in self.loja.lembretes():
            feitos = set(l.get('avisos') or [])
            for quando, chave in momentos(l):
                if quando <= agora and quando >= agora - JANELA_ATRASO and chave not in feitos:
                    out.append((l, chave))
        return out

    def proximo(self):
        agora = self.agora()
        futuros = [q for l in self.loja.lembretes() for q, c in momentos(l)
                   if q > agora and c not in (l.get('avisos') or [])]
        return min(futuros) if futuros else None

    def verificar(self, teto=60):
        """Dispara o que venceu e devolve em quantos segundos olhar de novo (no máximo `teto`)."""
        self.loja.recarregar_se_mudou()
        devidos = self.devidos()
        if devidos:
            with self.loja.alterar() as d:
                por_id = {x['id']: x for x in d['lembretes']}
                for l, chave in devidos:
                    x = por_id.get(l['id'])
                    if x is not None:
                        x['avisos'] = (list(x.get('avisos') or []) + [chave])[-8:]
            for l, chave in devidos:
                self.notificar(self.loja.lembrete(l['id']) or l, chave)
        p = self.proximo()
        if p is None:
            return teto
        return max(1, min(teto, int((p - self.agora()).total_seconds()) + 1))


def texto_aviso(l, chave, agora=None):
    """Título e corpo da notificação."""
    agora = agora or datetime.now()
    corpo = []
    if l.get('data'):
        quando = descrever_data(l['data'], l.get('hora'), agora.date())
        corpo.append(('Atrasado: ' + quando) if atrasado(l, agora) and not chave.startswith('antes') else quando)
    if l.get('notas'):
        corpo.append(l['notas'].strip().split('\n')[0][:120])
    titulo = ('!' * int(l.get('prioridade') or 0) + ' ' if l.get('prioridade') else '') + (l.get('titulo') or
                                                                                            'Lembrete')
    return titulo, '\n'.join(corpo)
