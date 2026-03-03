import re
import os
import unicodedata
from difflib import SequenceMatcher
import html as html_lib
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.units import inch
from reportlab.lib import colors
from spellchecker import SpellChecker
from typing import List, Dict, Optional
from models.usuario import Usuario, ModeloCurriculo
import pdfplumber
import json

SERVICE_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.dirname(SERVICE_DIR)
UPLOADS_DIR = os.path.join(BACKEND_DIR, "uploads")
OUTPUTS_DIR = os.path.join(BACKEND_DIR, "gerados")


def _safe_log(*args):
    try:
        print(*args)
    except UnicodeEncodeError:
        sanitized = [str(a).encode("ascii", "backslashreplace").decode("ascii") for a in args]
        print(*sanitized)


def _corrigir_mojibake(texto: str) -> str:
    txt = texto or ""
    if "Ã" not in txt and "Â" not in txt:
        return txt
    try:
        return txt.encode("latin1").decode("utf-8")
    except Exception:
        return txt


# DicionÃ¡rio de habilidades por vaga (exemplo limitado, expandir conforme necessÃ¡rio)
HABILIDADES_POR_VAGA = {
    "Desenvolvedor Python": ["Python", "Django", "Flask", "SQL", "Git", "APIs REST"],
    "Analista de Dados": ["Python", "Pandas", "SQL", "Power BI", "Machine Learning", "Excel"],
    "Designer GrÃ¡fico": ["Adobe Photoshop", "Illustrator", "Figma", "CorelDRAW", "Branding"],
    "Gerente de Projetos": ["Scrum", "Kanban", "MS Project", "ComunicaÃ§Ã£o", "LideranÃ§a"],
    "Marketing Digital": ["Google Ads", "SEO", "Social Media", "Analytics", "Copywriting"],
    # Adicionar mais vagas conforme necessÃ¡rio
}

# DicionÃ¡rio de vagas relacionadas por palavras-chave
VAGAS_POR_PALAVRA_CHAVE = {
    "logistica": ["Supervisor de Logistica", "Assistente de Logistica", "Almoxarife", "Controle de Estoque"],
    "compras": ["Comprador", "Analista de Compras", "Assistente de Compras", "Suprimentos"],
    "comprador": ["Comprador", "Analista de Compras", "Suprimentos"],
    "vendas": ["Vendedor", "Representante Comercial", "Consultor de Vendas"],
    "administrativo": ["Auxiliar Administrativo", "Assistente Administrativo"],
    "financeiro": ["Auxiliar Financeiro", "Analista Financeiro"],
    "rh": ["Auxiliar de RH", "Analista de RH"],
    "producao": ["Operador de Producao", "Supervisor de Producao"],
    "qualidade": ["Analista de Qualidade", "Tecnico de Qualidade"],
    "tecnologia": ["Tecnico de Informatica", "Analista de Sistemas", "Suporte Tecnico", "Desenvolvedor"],
    "marketing": ["Assistente de Marketing", "Analista de Marketing"],
    "atendimento": ["Atendente", "Consultor de Atendimento"],
}
HABILIDADES_POR_PALAVRA_CHAVE = {
    "python": ["Python", "Automacao", "APIs REST"],
    "excel": ["Excel", "Pacote Office", "Analise de Dados"],
    "power bi": ["Power BI", "Analise de Dados", "Dashboards"],
    "sql": ["SQL", "Banco de Dados", "Relatorios"],
    "atendimento": ["Atendimento ao Cliente", "Comunicacao", "Resolucao de Problemas"],
    "vendas": ["Negociacao", "Atendimento ao Cliente", "Metas Comerciais"],
    "logistica": ["Controle de Estoque", "Logistica", "Organizacao"],
    "compras": ["Compras", "Negociacao com Fornecedores", "Planejamento"],
    "comprador": ["Compras", "Negociacao com Fornecedores", "Analise de Custos"],
    "administrativo": ["Rotinas Administrativas", "Organizacao", "Pacote Office"],
    "financeiro": ["Contas a Pagar", "Contas a Receber", "Conferencia de Documentos"],
    "rh": ["Recrutamento", "Triagem de Curriculos", "Rotinas de RH"],
    "producao": ["Controle de Producao", "Qualidade", "Processos Operacionais"],
    "qualidade": ["Controle de Qualidade", "Auditoria", "Melhoria Continua"],
    "marketing": ["Marketing Digital", "Redes Sociais", "Copywriting"],
    "suporte": ["Suporte Tecnico", "Atendimento", "Resolucao de Incidentes"],
    "informatica": ["Informatica", "Suporte Tecnico", "Sistemas"],
}


def _normalizar_texto(value: str) -> str:
    txt = unicodedata.normalize("NFD", value or "")
    txt = "".join(ch for ch in txt if unicodedata.category(ch) != "Mn")
    return txt.lower()


def _texto_suportado_pela_fonte(campo: str, texto_fonte: str, min_tokens: int = 1) -> bool:
    valor = _normalizar_texto(campo or "")
    fonte = _normalizar_texto(texto_fonte or "")
    if not valor:
        return False
    if valor in fonte:
        return True
    tokens = [t for t in re.findall(r"[a-z0-9]{3,}", valor) if t not in {"com", "para", "das", "dos", "uma", "que"}]
    if not tokens:
        return False
    encontrados = sum(1 for tok in tokens if tok in fonte)
    return encontrados >= min_tokens


def _validar_dados_contra_texto_fonte(dados: Dict, texto_fonte: str) -> Dict:
    dados = dict(dados or {})
    fonte = texto_fonte or ""
    saida = {}
    for campo in ["nome", "telefone", "email", "cidade", "escolaridade", "nivel_escolar"]:
        valor = dados.get(campo)
        if not valor:
            continue
        if campo in ("telefone", "email"):
            saida[campo] = valor
            continue
        if _texto_suportado_pela_fonte(str(valor), fonte, min_tokens=1):
            saida[campo] = valor

    habilidades = []
    for h in (dados.get("habilidades") or []):
        if _texto_suportado_pela_fonte(str(h), fonte, min_tokens=1):
            habilidades.append(h)
    if habilidades:
        saida["habilidades"] = habilidades

    vagas = []
    for v in (dados.get("vagas") or []):
        if _texto_suportado_pela_fonte(str(v), fonte, min_tokens=1):
            vagas.append(v)
    if vagas:
        saida["vagas"] = vagas

    experiencias = []
    for exp in (dados.get("experiencias") or []):
        if not isinstance(exp, dict):
            continue
        cargo = str(exp.get("cargo", "") or "").strip()
        empresa = str(exp.get("empresa", "") or "").strip()
        periodo = str(exp.get("periodo", "") or "").strip()
        descricao = str(exp.get("descricao", "") or "").strip()

        cargo_ok = _texto_suportado_pela_fonte(cargo, fonte, min_tokens=1) if cargo else False
        empresa_ok = _texto_suportado_pela_fonte(empresa, fonte, min_tokens=1) if empresa else False
        periodo_ok = bool(periodo and _texto_suportado_pela_fonte(periodo, fonte, min_tokens=1))
        if not (cargo_ok or empresa_ok or periodo_ok):
            continue

        if descricao and not _texto_suportado_pela_fonte(descricao, fonte, min_tokens=2):
            descricao = _resumo_atividade_por_cargo(cargo) if cargo else ""

        item = {
            "cargo": cargo if cargo_ok else cargo,
            "empresa": empresa if empresa_ok else empresa,
            "descricao": descricao,
            "periodo": periodo,
        }
        if item["cargo"] or item["empresa"] or item["descricao"] or item["periodo"]:
            experiencias.append(item)
    if experiencias:
        saida["experiencias"] = experiencias
    return saida


def _somente_alnum(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", _normalizar_texto(value or ""))


def _canon_empresa(value: str) -> str:
    txt = _normalizar_texto(value or "")
    txt = re.sub(r"\bem recuperacao judicial\b", "", txt)
    txt = re.sub(r"\b(ltda|s\.a|sa|eireli|mei|me)\b", "", txt)
    txt = re.sub(r"[^a-z0-9 ]", " ", txt)
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt


def _canon_cargo(value: str) -> str:
    txt = _normalizar_texto(value or "")
    txt = txt.replace("montadortecnico", "montador tecnico")
    txt = re.sub(r"[^a-z0-9 ]", " ", txt)
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt


def _parse_data_pt(value: str):
    txt = (value or "").strip().lower()
    if not txt:
        return None

    m = re.search(r"(\d{2})/(\d{2})/(\d{4})", txt)
    if m:
        try:
            from datetime import datetime
            return datetime(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        except Exception:
            return None

    meses = {
        "jan": 1, "fev": 2, "mar": 3, "abr": 4, "mai": 5, "jun": 6,
        "jul": 7, "ago": 8, "set": 9, "out": 10, "nov": 11, "dez": 12
    }
    m2 = re.search(r"(jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez)/(\d{4})", txt)
    if m2:
        try:
            from datetime import datetime
            return datetime(int(m2.group(2)), meses[m2.group(1)], 1)
        except Exception:
            return None
    return None


def _datas_periodo(periodo: str):
    txt = (periodo or "").strip()
    if not txt:
        return None, None
    partes = [p.strip() for p in re.split(r"\s*-\s*", txt, maxsplit=1)]
    inicio = _parse_data_pt(partes[0]) if partes else None
    fim_txt = partes[1] if len(partes) > 1 else ""
    if re.search(r"(presente|atual|atualmente|aberto)", (fim_txt or "").lower()):
        from datetime import datetime
        fim = datetime.max
    else:
        fim = _parse_data_pt(fim_txt)
    return inicio, fim


def _descolar_palavras_ocr(texto: str) -> str:
    txt = texto or ""
    txt = re.sub(r"OBJETIVOPROFISSIONAL", "OBJETIVO PROFISSIONAL", txt, flags=re.IGNORECASE)
    txt = re.sub(r"EXPERI[ÊE]NCIAPROFISSIONAL", "EXPERIENCIA PROFISSIONAL", txt, flags=re.IGNORECASE)
    txt = re.sub(r"COMPET[ÊE]NCIAST[ÉE]CNICAS", "COMPETENCIAS TECNICAS", txt, flags=re.IGNORECASE)
    txt = re.sub(r"INFORM[ÁA]TICAESISTEMAS", "INFORMATICA E SISTEMAS", txt, flags=re.IGNORECASE)
    txt = txt.replace("—", " - ").replace("–", " - ")
    txt = re.sub(r"(?<=[a-zà-ÿ])(?=[A-ZÀ-Ý])", " ", txt)
    txt = re.sub(r"([A-Za-zÀ-ÿ]{4,})de(?=\s+[A-ZÀ-Ý])", r"\1 de", txt)
    txt = re.sub(r"([A-Za-zÀ-ÿ]{4,})em(?=\s+[A-ZÀ-Ý])", r"\1 em", txt)
    txt = txt.replace("\r\n", "\n").replace("\r", "\n")
    txt = re.sub(r"[ \t]+", " ", txt)
    txt = "\n".join(l.strip() for l in txt.split("\n"))
    txt = re.sub(r"\n{2,}", "\n", txt).strip()
    return txt


def _dedupe_preservando_ordem(itens: List[str]) -> List[str]:
    vistos = set()
    saida = []
    for item in itens:
        k = (item or "").strip().lower()
        if not k or k in vistos:
            continue
        vistos.add(k)
        saida.append((item or "").strip())
    return saida


def _sim_texto(a: str, b: str) -> float:
    return SequenceMatcher(None, _somente_alnum(a or ""), _somente_alnum(b or "")).ratio()


def _sugerir_nome_por_email(nome: str, email: str) -> str:
    nome_limpo = re.sub(r"\s+", " ", (nome or "").strip())
    email_limpo = (email or "").strip().lower()
    if not nome_limpo or "@" not in email_limpo:
        return nome_limpo

    nome_tokens = [t for t in re.sub(r"[^A-Za-zÀ-ÿ\s]", " ", nome_limpo).split() if t]
    if len(nome_tokens) < 2:
        return nome_limpo

    local = email_limpo.split("@", 1)[0]
    local_alpha = re.sub(r"[^a-z]", "", local)
    if len(local_alpha) < 6:
        return nome_limpo

    primeiro_atual = nome_tokens[0]
    ultimo_atual = nome_tokens[-1]
    candidato_primeiro = ""
    candidato_ultimo = ""

    partes = [p for p in re.split(r"[._-]+", local) if re.search(r"[a-z]", p or "")]
    if len(partes) >= 2:
        candidato_primeiro = re.sub(r"[^a-z]", "", partes[0])
        candidato_ultimo = re.sub(r"[^a-z]", "", partes[-1])
    else:
        melhor_score = 0.0
        melhor = None
        for split in range(3, len(local_alpha) - 2):
            p1 = local_alpha[:split]
            p2 = local_alpha[split:]
            if len(p1) < 3 or len(p2) < 3:
                continue
            score = (_sim_texto(p1, primeiro_atual) + _sim_texto(p2, ultimo_atual)) / 2.0
            if score > melhor_score:
                melhor_score = score
                melhor = (p1, p2)
        if melhor and melhor_score >= 0.66:
            candidato_primeiro, candidato_ultimo = melhor
        else:
            melhor_prefixo = None
            melhor_prefixo_score = 0.0
            for i in range(3, min(len(local_alpha) - 2, 10)):
                p1 = local_alpha[:i]
                score_prefixo = _sim_texto(p1, primeiro_atual)
                if score_prefixo > melhor_prefixo_score:
                    melhor_prefixo_score = score_prefixo
                    melhor_prefixo = i
            if melhor_prefixo and melhor_prefixo_score >= 0.72:
                candidato_primeiro = local_alpha[:melhor_prefixo]
                candidato_ultimo = local_alpha[melhor_prefixo:]

    if not candidato_primeiro or not candidato_ultimo:
        return nome_limpo

    sim_primeiro = _sim_texto(candidato_primeiro, primeiro_atual)
    sim_ultimo = _sim_texto(candidato_ultimo, ultimo_atual)
    if sim_primeiro < 0.70 or sim_ultimo < 0.45:
        return nome_limpo

    nome_tokens[0] = candidato_primeiro.capitalize()
    nome_tokens[-1] = candidato_ultimo.capitalize()
    return " ".join(nome_tokens)


def _normalizar_campo_profissional(texto: str, titulo: bool = False) -> str:
    txt = _corrigir_mojibake(_descolar_palavras_ocr(texto or ""))
    txt = txt.replace("|", " | ")
    txt = re.sub(r"^(?:CBO\s+)?Cargo\s+", "", txt, flags=re.IGNORECASE).strip()
    txt = re.sub(r"(?<=[a-zà-ÿ])(?=[A-ZÀ-Ý])", " ", txt)
    txt = re.sub(r"(?<=\.) (?=[A-Z])", "", txt)
    txt = re.sub(r"\(\s*", "(", txt)
    txt = re.sub(r"\s*\)", ")", txt)
    txt = re.sub(r"(?<=[a-zà-ÿ])\(", " (", txt)
    txt = re.sub(r",(?=\S)", ", ", txt)
    txt = re.sub(r"(?<=[A-Za-zÀ-ÿ])(?=LTDA\b|S\.A\b|MEI\b|EIRELI\b|ME\b)", " ", txt, flags=re.IGNORECASE)
    txt = re.sub(r"\s{2,}", " ", txt).strip(" -")
    if titulo and txt.isupper():
        txt = txt.title()
    return txt


def _polir_nome_proprio(texto: str) -> str:
    txt = _corrigir_mojibake((texto or "").strip())
    txt = re.sub(r"[^A-Za-zÀ-ÿ\s'\-]", " ", txt)
    txt = re.sub(r"\s{2,}", " ", txt).strip()
    if not txt:
        return ""
    palavras_baixas = {"de", "da", "do", "dos", "das", "e"}
    partes = []
    for i, parte in enumerate(txt.split()):
        p = parte.lower()
        if i > 0 and p in palavras_baixas:
            partes.append(p)
        else:
            partes.append(p[:1].upper() + p[1:])
    return " ".join(partes)


def _polir_texto_pt(texto: str) -> str:
    txt = _corrigir_mojibake((texto or "").strip())
    if not txt:
        return txt

    substituicoes = {
        r"\bperido\b": "período",
        r"\bperi odo\b": "período",
        r"\batuacao\b": "atuação",
        r"\blogistica\b": "logística",
        r"\blogistico\b": "logístico",
        r"\blogisticos\b": "logísticos",
        r"\blogisticas\b": "logísticas",
        r"\borganizacao\b": "organização",
        r"\bnegociacao\b": "negociação",
        r"\banalise\b": "análise",
        r"\bproducao\b": "produção",
        r"\bperiodo\b": "período",
        r"\bexperiencias\b": "experiências",
        r"\btecnico\b": "técnico",
        r"\btecnicas\b": "técnicas",
        r"\bcompras\b": "compras",
        r"\bestoque\b": "estoque",
        r"\brelatorios\b": "relatórios",
        r"\bcomunicacao\b": "comunicação",
        r"\bsolucao\b": "solução",
        r"\bgestao\b": "gestão",
        r"\bassist compras\b": "assistente de compras",
        r"\bauxiliar de estoque\b": "auxiliar de estoque",
        r"\blideranca\b": "liderança",
        r"\bgestao\b": "gestão",
    }

    for padrao, novo in substituicoes.items():
        txt = re.sub(padrao, novo, txt, flags=re.IGNORECASE)

    txt = re.sub(r"\s{2,}", " ", txt).strip()
    if txt:
        txt = txt[0].upper() + txt[1:]
    return corrigir_ortografia(txt)


def _normalizar_periodo_texto(periodo: str) -> str:
    txt = _polir_texto_pt(periodo or "")
    txt = re.sub(r"\bPerido\b", "Período", txt, flags=re.IGNORECASE)
    txt = re.sub(r"\bPeriodo\b", "Período", txt, flags=re.IGNORECASE)
    return txt.strip()


def _ordenar_experiencias_cronologicas(experiencias: List[Dict]) -> List[Dict]:
    def _ord_key(exp: Dict):
        inicio, fim = _datas_periodo((exp or {}).get("periodo", ""))
        return (
            fim is not None,
            fim if fim is not None else inicio,
            inicio is not None,
            inicio,
        )

    return sorted(experiencias or [], key=_ord_key, reverse=True)


def normalizar_usuario_geral(usuario: Usuario) -> Usuario:
    usuario.nome = _polir_nome_proprio(getattr(usuario, "nome", "") or "")
    usuario.cidade = _polir_texto_pt(getattr(usuario, "cidade", "") or "")
    usuario.telefone = re.sub(r"[^\d()+\-\s]", "", getattr(usuario, "telefone", "") or "").strip()
    usuario.email = (getattr(usuario, "email", "") or "").strip().lower() or None
    if usuario.nome and usuario.email:
        usuario.nome = _polir_nome_proprio(_sugerir_nome_por_email(usuario.nome, usuario.email))

    usuario.vagas = _dedupe_preservando_ordem([_polir_texto_pt(v) for v in (usuario.vagas or []) if (v or "").strip()])
    usuario.habilidades = _dedupe_preservando_ordem([_polir_texto_pt(h) for h in (usuario.habilidades or []) if (h or "").strip()])
    usuario.cursos_extras = _polir_texto_pt(getattr(usuario, "cursos_extras", "") or "") or None

    experiencias_norm = []
    for exp in (usuario.experiencias or []):
        if hasattr(exp, "model_dump"):
            exp_data = exp.model_dump()
        elif isinstance(exp, dict):
            exp_data = exp
        else:
            exp_data = {}

        cargo = _polir_texto_pt((exp_data.get("cargo") or "").strip())
        empresa = _polir_texto_pt((exp_data.get("empresa") or "").strip())
        periodo = _normalizar_periodo_texto((exp_data.get("periodo") or "").strip())
        descricao = _polir_texto_pt((exp_data.get("descricao") or "").strip())

        if cargo or empresa or periodo or descricao:
            experiencias_norm.append(
                {
                    "cargo": cargo,
                    "empresa": empresa,
                    "periodo": periodo,
                    "descricao": descricao,
                }
            )

    experiencias_norm = _limpar_experiencias(experiencias_norm)
    usuario.experiencias = _ordenar_experiencias_cronologicas(experiencias_norm)
    return usuario


def _resumo_atividade_por_cargo(cargo: str) -> str:
    c = _normalizar_texto(cargo)
    if "compr" in c:
        return "Responsável por cotações, negociação com fornecedores, follow-up de pedidos e controle de custos."
    if "logistic" in c:
        return "Atuação no planejamento logístico, roteirização, controle de estoque e melhoria do fluxo operacional."
    if "estoque" in c:
        return "Atuação em recebimento, conferência, armazenagem e inventário, garantindo acuracidade do estoque."
    if "montador tecnico" in c or "montador" in c:
        return "Atuação em montagem, testes e ajustes técnicos, com foco em qualidade e cumprimento de prazos."
    if "promotor" in c:
        return "Atuação em exposição de produtos, reposição, atendimento ao cliente e acompanhamento de indicadores de vendas."
    if "assistente administrativo" in c or "administrativo" in c:
        return "Atuação em rotinas administrativas, controles internos, organização de documentos e suporte às áreas."
    if "financeir" in c:
        return "Atuação em conferência de lançamentos, conciliações e suporte aos processos financeiros."
    if "suporte" in c or "tecnic" in c:
        return "Atuação em suporte técnico ao usuário, diagnóstico de falhas e resolução de ocorrências."
    return "Atuação com foco em execução de processos, organização e entrega consistente de resultados."


def _texto_ocr_colado(texto: str) -> bool:
    t = (texto or "").strip()
    if not t:
        return True
    if len(t) > 40 and (t.count(" ") / max(len(t), 1)) < 0.08:
        return True
    if re.search(r"[A-Za-zÀ-ÿ]{20,}", t):
        return True
    return False


def extrair_vagas_objetivo(texto: str) -> List[str]:
    texto_limpo = _descolar_palavras_ocr(texto)
    m = re.search(r"objetivo\s*profissional\s*:\s*(.+)", texto_limpo, re.IGNORECASE)
    if not m:
        return []
    trecho = m.group(1)
    trecho = trecho.split("FORMAÇÃO")[0].split("FORMACAO")[0]
    partes = re.split(r"\||,|/|;", trecho)
    vagas = []
    for p in partes:
        v = p.strip(" .:-")
        if len(v) < 3:
            continue
        if any(ch.isdigit() for ch in v):
            continue
        vagas.append(v.title())
    return _dedupe_preservando_ordem(vagas)[:6]


def extrair_experiencias_curriculo_texto(texto: str) -> List[Dict]:
    texto_limpo = _descolar_palavras_ocr(texto)
    txt_norm = _normalizar_texto(texto_limpo)
    if "experiencia profissional" not in txt_norm and "experienciaprofissional" not in txt_norm:
        return []

    linhas = [l.strip() for l in texto_limpo.split("\n") if l.strip()]
    ini = None
    for i, linha in enumerate(linhas):
        if "experiencia profissional" in _normalizar_texto(linha):
            ini = i + 1
            break
    if ini is None:
        return []

    exps = []
    atual = None
    periodo_re = re.compile(r"(?:\w{3}/\d{4}|\d{2}/\d{2}/\d{4})\s*-\s*(?:\w{3}/\d{4}|\d{2}/\d{2}/\d{4}|Presente)", re.IGNORECASE)

    def fecha_atual():
        nonlocal atual
        if not atual:
            return
        bullets = _dedupe_preservando_ordem(atual.get("bullets", []))[:3]
        desc = "; ".join(bullets)
        if not desc or _texto_ocr_colado(desc):
            desc = _resumo_atividade_por_cargo(atual.get("cargo", ""))
        exps.append({
            "cargo": atual.get("cargo", "").strip(),
            "empresa": atual.get("empresa", "").strip(),
            "periodo": atual.get("periodo", "").strip(),
            "descricao": desc
        })
        atual = None

    for linha in linhas[ini:]:
        ln = linha.strip()
        ln_norm = _normalizar_texto(ln)

        if any(k in ln_norm for k in ["competencias tecnicas", "informatica e sistemas", "formacao", "cursos", "idiomas"]):
            break

        if atual and periodo_re.search(ln):
            atual["periodo"] = periodo_re.search(ln).group(0)
            continue

        header = re.match(r"^(.+?)\s*-\s*(.+)$", ln)
        if header and not ln.startswith("√") and not periodo_re.search(ln):
            fecha_atual()
            empresa = header.group(1).strip()
            cargo = header.group(2).strip()
            atual = {"empresa": empresa, "cargo": cargo, "periodo": "", "bullets": []}
            continue

        if atual and (ln.startswith("√") or ln.startswith("-")):
            bullet = ln.lstrip("√- ").strip()
            if bullet:
                atual["bullets"].append(bullet)
            continue

        if atual and len(ln) > 8 and not periodo_re.search(ln):
            # linha de descricao corrida
            atual["bullets"].append(ln)

    fecha_atual()
    return _limpar_experiencias(exps)


def sugerir_habilidades_contexto(vagas: List[str], experiencias: List[Dict]) -> List[str]:
    """
    Sugere habilidades com base em vagas pretendidas e experiencias extraidas.
    """
    habilidades = []
    vistos = set()

    def add(skill: str):
        key = skill.strip().lower()
        if not key or key in vistos:
            return
        vistos.add(key)
        habilidades.append(skill.strip())

    textos = []
    textos.extend(vagas or [])
    for exp in experiencias or []:
        textos.append(exp.get("cargo", ""))
        textos.append(exp.get("empresa", ""))
        textos.append(exp.get("descricao", ""))
    texto_unico = _normalizar_texto(" ".join(textos))
    texto_vagas = _normalizar_texto(" ".join(vagas or []))

    for vaga, habs in HABILIDADES_POR_VAGA.items():
        vaga_norm = _normalizar_texto(vaga)
        if vaga_norm in texto_unico or any(_normalizar_texto(v) in vaga_norm for v in (vagas or []) if v):
            for h in habs:
                add(h)

    tokens = set(re.findall(r"[a-z]+", texto_unico))
    for palavra, habs in HABILIDADES_POR_PALAVRA_CHAVE.items():
        if vagas and palavra not in texto_vagas:
            continue
        if (len(palavra) <= 2 and palavra in tokens) or (len(palavra) > 2 and palavra in texto_unico):
            for h in habs:
                add(h)

    if not habilidades:
        for h in ["Comunicacao", "Trabalho em Equipe", "Organizacao", "Resolucao de Problemas"]:
            add(h)

    return habilidades[:12]


def sanitizar_dados_extraidos(dados: Dict) -> Dict:
    """
    Limpa ruido de OCR/CTPS e normaliza experiencias para uso no formulario.
    """
    dados = dict(dados or {})
    experiencias = []

    raw_exps = dados.get("experiencias", [])
    if isinstance(raw_exps, list):
        for exp in raw_exps:
            if not isinstance(exp, dict):
                continue
            cargo = _polir_texto_pt(_descolar_palavras_ocr(str(exp.get("cargo", ""))))
            empresa = _polir_texto_pt(_descolar_palavras_ocr(str(exp.get("empresa", ""))))
            descricao = _polir_texto_pt(_descolar_palavras_ocr(str(exp.get("descricao", ""))))
            periodo = _normalizar_periodo_texto(re.sub(r"\s+", " ", str(exp.get("periodo", ""))).strip())

            if _texto_ruidoso(cargo) or _texto_ruidoso(descricao):
                continue
            if len(cargo) > 70:
                texto_base = _normalizar_texto(f"{cargo} {empresa} {descricao}")
                cargo_match = re.search(
                    r"(supervisor em logistica|comprador|analista de compras|assistente de compras|estagiario de compras|assistente administrativo|analista financeiro|auxiliar administrativo|auxiliar de estoque)",
                    texto_base
                )
                if cargo_match:
                    cargo = cargo_match.group(1).title()
                else:
                    continue
            if len(descricao) > 220:
                descricao = descricao[:220].rsplit(" ", 1)[0].strip()

            if cargo or empresa or descricao:
                experiencias.append({
                    "cargo": cargo,
                    "empresa": empresa,
                    "descricao": descricao,
                    "periodo": periodo
                })

    dados["experiencias"] = _ordenar_experiencias_cronologicas(_limpar_experiencias(experiencias))

    # Nome: evitar cabecalhos/documentos
    nome = _polir_nome_proprio(str(dados.get("nome", "")).strip())
    if _texto_ruidoso(nome):
        dados["nome"] = None
    else:
        email_ref = (dados.get("email") or "").strip().lower()
        dados["nome"] = _polir_nome_proprio(_sugerir_nome_por_email(nome, email_ref)) if email_ref else nome

    if isinstance(dados.get("vagas"), list):
        dados["vagas"] = _dedupe_preservando_ordem([_polir_texto_pt(v) for v in dados.get("vagas", []) if (v or "").strip()])
    if isinstance(dados.get("habilidades"), list):
        dados["habilidades"] = _dedupe_preservando_ordem([_polir_texto_pt(h) for h in dados.get("habilidades", []) if (h or "").strip()])

    return dados

def sugerir_vagas_baseado_experiencias(experiencias: List[Dict]) -> List[str]:
    """
    Sugere vagas baseadas exclusivamente nas experiÃªncias profissionais extraÃ­das.
    """
    if not experiencias:
        return []

    vagas_sugeridas = set()

    textos = []
    for exp in experiencias:
        textos.append(exp.get("cargo", ""))
        textos.append(exp.get("descricao", ""))
    texto_norm = _normalizar_texto(" ".join(textos))
    tokens = set(re.findall(r"[a-z]+", texto_norm))

    for chave, vagas_relacionadas in VAGAS_POR_PALAVRA_CHAVE.items():
        chave_norm = _normalizar_texto(chave)
        if len(chave_norm) <= 2:
            encontrou = chave_norm in tokens
        elif " " in chave_norm:
            encontrou = chave_norm in texto_norm
        else:
            encontrou = chave_norm in tokens
        if encontrou:
            vagas_sugeridas.update(vagas_relacionadas)

    # Limitar e ordenar
    vagas_lista = list(vagas_sugeridas)
    vagas_lista.sort(key=len)
    return vagas_lista[:8] if len(vagas_lista) >= 3 else vagas_lista
    """
    Sugere habilidades baseadas nas vagas escolhidas.
    Para vagas nÃ£o listadas, sugere habilidades genÃ©ricas.
    """
    habilidades = set()
    encontrou = False
    for vaga in vagas:
        vaga_lower = vaga.lower()
        for key, habs in HABILIDADES_POR_VAGA.items():
            if key.lower() in vaga_lower or vaga_lower in key.lower():
                habilidades.update(habs)
                encontrou = True
    if not encontrou:
        # Habilidades genÃ©ricas para vagas customizadas
        habilidades.update(["ComunicaÃ§Ã£o", "Trabalho em Equipe", "ResoluÃ§Ã£o de Problemas", "Iniciativa"])
    return list(habilidades)


def ajustar_complexidade_por_escolaridade(escolaridade: str, nivel: str, habilidades: List[str]) -> List[str]:
    """
    Ajusta o nÃ­vel de complexidade das habilidades baseado na escolaridade.
    """
    if escolaridade in ["Ensino Fundamental", "Ensino MÃ©dio"] and nivel == "Incompleto":
        # Simplificar habilidades
        return habilidades[:3]  # Limitar a 3
    elif escolaridade in ["Ensino Superior", "PÃ³s-GraduaÃ§Ã£o", "Mestrado", "Doutorado"]:
        # Adicionar habilidades avanÃ§adas
        return habilidades + ["LideranÃ§a", "GestÃ£o de Projetos"] if len(habilidades) < 10 else habilidades
    return habilidades


def ajustar_campos_por_salario(salario: str, experiencias: List) -> List:
    """
    Ajusta campos baseados na faixa salarial (ex: mais experiÃªncias para salÃ¡rios altos).
    """
    return experiencias


def corrigir_ortografia(texto: str) -> str:
    """
    Corrige ortografia de forma automatica para termos comuns de curriculo em PT-BR.
    """
    txt = _corrigir_mojibake(texto or "")
    if not txt.strip():
        return txt

    spell = SpellChecker(language="pt")
    spell.word_frequency.load_words([
        "currículo", "curriculos", "currículo", "objetivo", "escolaridade", "experiências",
        "período", "negociação", "análise", "logística", "organização", "habilidades",
        "fornecedores", "acompanhamento", "planejamento", "estoque", "suprimentos",
        "comprador", "compras", "atuação", "roteirização", "acuracidade", "inventário",
    ])

    token_re = re.compile(r"\b[\wÀ-ÿ]+\b", flags=re.UNICODE)

    def fix_token(m):
        w = m.group(0)
        wl = w.lower()
        if len(w) <= 2 or any(ch.isdigit() for ch in w):
            return w
        if w.isupper() and len(w) > 3:
            return w
        if wl in spell:
            return w
        sugestao = spell.correction(wl)
        if not sugestao:
            return w
        if w[:1].isupper():
            sugestao = sugestao.capitalize()
        return sugestao

    txt = token_re.sub(fix_token, txt)
    txt = txt.replace("Perido", "Período").replace("Periodo", "Período").replace("PerÃodo", "Período")
    txt = re.sub(r"\s{2,}", " ", txt).strip()
    return txt


def limpar_texto(texto: str) -> str:
    """
    Limpa e formata o texto do currÃ­culo.
    """
    texto = corrigir_ortografia(texto)
    texto = re.sub(r'\s+', ' ', texto)  # Remover espaÃ§os extras
    return texto.strip()


def gerar_modelos() -> List[ModeloCurriculo]:
    """
    Retorna lista de modelos de currÃ­culo disponÃ­veis.
    """
    modelos = [
        ModeloCurriculo(
            id=1,
            nome="ClÃ¡ssico",
            descricao="Layout tradicional e profissional",
            template_html="""
            <!DOCTYPE html>
            <html lang="pt-BR">
            <head>
                <meta charset="UTF-8">
                <title>CurrÃ­culo - {nome}</title>
                <style>
                    body {{ font-family: Georgia, "Times New Roman", serif; color:#1f2937; margin:0; }}
                    .curriculo.classico {{ max-width: 820px; margin: 24px auto; padding: 28px; border: 1px solid #d8dde8; }}
                    .curriculo.classico header {{ text-align: center; border-bottom: 2px solid #1f2937; padding-bottom: 12px; margin-bottom: 18px; }}
                    .curriculo.classico h1 {{ margin: 0 0 6px 0; font-size: 28px; letter-spacing: 0.4px; }}
                    .curriculo.classico .contato {{ font-size: 13px; color:#374151; display:flex; flex-wrap:wrap; justify-content:center; gap:6px 12px; }}
                    .curriculo.classico .contato span {{ white-space: normal; overflow-wrap:anywhere; }}
                    .curriculo.classico section {{ margin-top: 14px; }}
                    .curriculo.classico h2 {{ margin: 0 0 8px 0; font-size: 16px; text-transform: uppercase; border-bottom: 1px solid #94a3b8; padding-bottom: 4px; }}
                    .curriculo.classico p {{ margin: 0 0 8px 0; line-height: 1.5; font-size: 14px; }}
                    .curriculo.classico h3 {{ margin: 10px 0 4px 0; font-size: 14px; }}
                    .curriculo.classico ul {{ margin: 0; padding-left: 18px; }}
                </style>
            </head>
            <body>
                <div class="curriculo classico">
                    <header>
                        <h1>{nome}</h1>
                        <div class="contato"><span>{cidade}</span><span>{telefone}</span><span>{email}</span></div>
                    </header>
                    <section>
                        <h2>Objetivo</h2>
                        <p>Atuar como {vagas}</p>
                    </section>
                    <section>
                        <h2>Escolaridade</h2>
                        <p>{escolaridade} - {nivel_escolar}</p>
                    </section>
                    <section>
                        <h2>ExperiÃªncias</h2>
                        {experiencias}
                    </section>
                    <section>
                        <h2>Habilidades</h2>
                        <ul>{habilidades}</ul>
                    </section>
                </div>
            </body>
            </html>
            """
        ),
        # Adicionar mais 4 modelos similares com variaÃ§Ãµes de CSS
        ModeloCurriculo(
            id=2,
            nome="Moderno",
            descricao="Design moderno com elementos visuais",
            template_html="""
            <div class="curriculo moderno" style="font-family: 'Trebuchet MS', Arial, sans-serif; max-width: 860px; margin: 0 auto; color:#0f172a;">
                <div class="header-moderno" style="background: linear-gradient(135deg,#1d4ed8,#2563eb); color:#fff; border-radius: 10px; padding: 18px 20px; margin-bottom: 14px;">
                    <h1 style="margin:0 0 6px 0; font-size: 28px;">{nome}</h1>
                    <div class="contato" style="font-size:13px; opacity: .95; display:flex; flex-wrap:wrap; gap:6px 12px;"><span>{cidade}</span><span>{telefone}</span><span>{email}</span></div>
                </div>
                <div class="conteudo" style="display:grid; grid-template-columns: 1.2fr 1fr; gap: 14px;">
                    <section style="background:#f8fafc; border:1px solid #dbe6ff; border-radius:10px; padding:12px;">
                        <h2 style="margin:0 0 8px 0; color:#1d4ed8;">Objetivo</h2>
                        <p style="margin:0;">Atuar como {vagas}</p>
                    </section>
                    <section style="background:#f8fafc; border:1px solid #dbe6ff; border-radius:10px; padding:12px;">
                        <h2 style="margin:0 0 8px 0; color:#1d4ed8;">Escolaridade</h2>
                        <p style="margin:0;">{escolaridade} - {nivel_escolar}</p>
                    </section>
                    <section style="grid-column:1 / -1; background:#fff; border:1px solid #dbe6ff; border-radius:10px; padding:12px;">
                        <h2 style="margin:0 0 8px 0; color:#1d4ed8;">ExperiÃªncias</h2>
                        {experiencias}
                    </section>
                    <section style="grid-column:1 / -1; background:#fff; border:1px solid #dbe6ff; border-radius:10px; padding:12px;">
                        <h2 style="margin:0 0 8px 0; color:#1d4ed8;">Habilidades</h2>
                        <ul style="margin:0; padding-left:18px;">{habilidades}</ul>
                    </section>
                </div>
            </div>
            """
        ),
        # Repetir para ids 3,4,5 com variaÃ§Ãµes
        ModeloCurriculo(id=3, nome="Minimalista", descricao="Layout clean e simples", template_html="""
            <div style="font-family: Arial, sans-serif; max-width: 800px; margin: 0 auto; padding: 20px;">
                <header style="text-align: center; margin-bottom: 30px;">
                    <h1>{nome}</h1>
                    <p style="display:flex; flex-wrap:wrap; justify-content:center; gap:6px 12px;"><span>{cidade}</span><span>{telefone}</span><span>{email}</span></p>
                    <p>Vagas: {vagas}</p>
                </header>
                <section style="margin-bottom: 20px;">
                    <h2>Escolaridade</h2>
                    <p>{escolaridade} - {nivel_escolar}</p>
                </section>
                <section style="margin-bottom: 20px;">
                    <h2>ExperiÃªncias</h2>
                    {experiencias}
                </section>
                <section>
                    <h2>Habilidades</h2>
                    <ul>{habilidades}</ul>
                </section>
            </div>
            """
        ),
        ModeloCurriculo(id=4, nome="Executivo", descricao="Para posiÃ§Ãµes de lideranÃ§a", template_html="""
            <div style="font-family: 'Times New Roman', serif; max-width: 800px; margin: 0 auto; padding: 20px;">
                <header style="text-align: center; margin-bottom: 30px; border-bottom: 2px solid #000; padding-bottom: 10px;">
                    <h1 style="font-size: 24px;">{nome}</h1>
                    <p style="display:flex; flex-wrap:wrap; justify-content:center; gap:6px 12px;"><span>{cidade}</span><span>{telefone}</span><span>{email}</span></p>
                    <p><strong>Vagas Pretendidas:</strong> {vagas}</p>
                </header>
                <section style="margin-bottom: 20px;">
                    <h2 style="border-bottom: 1px solid #000;">Escolaridade</h2>
                    <p>{escolaridade} - {nivel_escolar}</p>
                </section>
                <section style="margin-bottom: 20px;">
                    <h2 style="border-bottom: 1px solid #000;">ExperiÃªncias Profissionais</h2>
                    {experiencias}
                </section>
                <section>
                    <h2 style="border-bottom: 1px solid #000;">Habilidades</h2>
                    <ul>{habilidades}</ul>
                </section>
            </div>
            """
        ),
        ModeloCurriculo(id=5, nome="Criativo", descricao="Com toques de design", template_html="""
            <div style="font-family: 'Helvetica', sans-serif; max-width: 800px; margin: 0 auto; padding: 20px; background: linear-gradient(45deg, #f0f0f0, #e0e0e0);">
                <header style="text-align: center; margin-bottom: 30px; color: #333;">
                    <h1 style="font-size: 28px; color: #007bff;">{nome}</h1>
                    <p style="font-style: italic; display:flex; flex-wrap:wrap; justify-content:center; gap:6px 12px;"><span>{cidade}</span><span>{telefone}</span><span>{email}</span></p>
                    <p style="font-weight: bold;">Vaga pretendida: {vagas}</p>
                </header>
                <section style="margin-bottom: 20px; background: white; padding: 15px; border-radius: 8px;">
                    <h2 style="color: #007bff;">FormaÃ§Ã£o</h2>
                    <p>{escolaridade} - {nivel_escolar}</p>
                </section>
                <section style="margin-bottom: 20px; background: white; padding: 15px; border-radius: 8px;">
                    <h2 style="color: #007bff;">ExperiÃªncias</h2>
                    {experiencias}
                </section>
                <section style="background: white; padding: 15px; border-radius: 8px;">
                    <h2 style="color: #007bff;">Habilidades</h2>
                    <ul>{habilidades}</ul>
                </section>
            </div>
            """
        ),
    ]
    return modelos


def sugerir_habilidades(vagas: List[str]) -> List[str]:
    """
    Sugere habilidades baseadas nas vagas pretendidas.
    """
    habilidades = []
    for vaga in vagas:
        if vaga in HABILIDADES_POR_VAGA:
            habilidades.extend(HABILIDADES_POR_VAGA[vaga])
    return list(set(habilidades))  # Remover duplicatas


def _texto_ruidoso(texto: str) -> bool:
    txt = _normalizar_texto(texto or "")
    bloqueios = [
        "carteira de trabalho", "ctps", "documento assinado", "dados pessoais",
        "nome civil", "cpf", "data de emissao", "pagina", "anotacoes",
        "republica federativa", "ministerio do trabalho"
    ]
    return any(b in txt for b in bloqueios)


def _limpar_experiencias(experiencias: List[Dict]) -> List[Dict]:
    limpas = []
    melhores = {}
    for exp in experiencias or []:
        cargo = _normalizar_campo_profissional(exp.get("cargo") or "", titulo=True)
        empresa = _normalizar_campo_profissional(exp.get("empresa") or "", titulo=False)
        descricao = _normalizar_campo_profissional(exp.get("descricao") or "", titulo=False)
        periodo = _normalizar_periodo_texto((exp.get("periodo") or "").strip())

        if _texto_ruidoso(cargo) or _texto_ruidoso(descricao):
            continue
        if re.search(r"(?:\d{2}/\d{2}/\d{4}|\w{3}/\d{4})\s*-\s*(?:\d{2}/\d{2}/\d{4}|\w{3}/\d{4}|Presente|Aberto)", cargo, re.IGNORECASE):
            continue
        if "|" in cargo and sum(ch.isdigit() for ch in cargo) >= 4:
            continue
        if len(cargo) > 120:
            continue
        if len(descricao) > 280:
            descricao = descricao[:280].rsplit(" ", 1)[0].strip()
        if descricao:
            descricao = _polir_texto_pt(descricao)
        if not cargo and not empresa and not descricao:
            continue

        item = {
            "cargo": _polir_texto_pt(cargo),
            "empresa": empresa,
            "descricao": descricao,
            "periodo": periodo
        }

        chave = (_canon_cargo(item["cargo"]), _canon_empresa(item["empresa"]))
        ini, fim = _datas_periodo(item.get("periodo", ""))
        score = 0
        if fim:
            score += 3
        if ini:
            score += 2
        if item.get("descricao"):
            score += 1
        atual = melhores.get(chave)
        if not atual or score > atual["score"]:
            melhores[chave] = {"item": item, "score": score, "fim": fim, "ini": ini}

    limpas = [v["item"] for v in melhores.values()]
    limpas.sort(
        key=lambda exp: (
            (_datas_periodo(exp.get("periodo", ""))[1] is not None),
            _datas_periodo(exp.get("periodo", ""))[1] or _datas_periodo(exp.get("periodo", ""))[0]
        ),
        reverse=True,
    )
    return limpas[:10]


def _extrair_experiencias_ctps(texto: str) -> List[Dict]:
    experiencias = []

    # Estrategia 1: parse por bloco iniciado em periodo
    periodos = list(re.finditer(r"(\d{2}/\d{2}/\d{4})\s*-\s*(\d{2}/\d{2}/\d{4}|Presente|Aberto)", texto, re.IGNORECASE))
    for idx, match in enumerate(periodos):
        inicio_bloco = match.start()
        fim_bloco = periodos[idx + 1].start() if idx + 1 < len(periodos) else len(texto)
        bloco = texto[inicio_bloco:fim_bloco]

        emp = ""
        emp_match = re.search(r"Empregador\s+(.+?)\s+CNPJ(?:\s+RAIZ)?", bloco, re.IGNORECASE | re.DOTALL)
        if emp_match:
            emp = re.sub(r"\s+", " ", emp_match.group(1)).strip(" -:")

        cargo = ""
        cargo_match = re.search(r"Cargo\s+CBO\s+Cargo\s+(.+?)\s+\d{4}-\d{2}", bloco, re.IGNORECASE | re.DOTALL)
        if not cargo_match:
            cargo_match = re.search(r"CBO\s+Cargo\s+exercido\s+de\s+(.+?)\s+\d{4}-\d{2}", bloco, re.IGNORECASE | re.DOTALL)
        if cargo_match:
            cargo = re.sub(r"\s+", " ", cargo_match.group(1)).strip(" -:")

        if cargo and not _texto_ruidoso(cargo):
            experiencias.append({
                "cargo": cargo,
                "empresa": emp,
                "periodo": f"{match.group(1)} - {match.group(2)}",
                "descricao": _resumo_atividade_por_cargo(cargo)
            })

    # Estrategia 2: regex global (layout alternativo de CTPS)
    padrao_global = re.compile(
        r"(\d{2}/\d{2}/\d{4})\s*-\s*(\d{2}/\d{2}/\d{4}|Presente|Aberto)"
        r".{0,1200}?Empregador\s+(.+?)\s+CNPJ(?:\s+RAIZ)?"
        r".{0,1200}?(?:Cargo\s+CBO\s+Cargo|CBO\s+Cargo\s+exercido\s+de)\s+(.+?)\s+\d{4}-\d{2}",
        re.IGNORECASE | re.DOTALL,
    )
    for m in padrao_global.finditer(texto):
        periodo = f"{m.group(1)} - {m.group(2)}"
        emp = re.sub(r"\s+", " ", (m.group(3) or "")).strip(" -:")
        cargo = re.sub(r"\s+", " ", (m.group(4) or "")).strip(" -:")
        if cargo and not _texto_ruidoso(cargo):
            experiencias.append({
                "cargo": cargo,
                "empresa": emp,
                "periodo": periodo,
                "descricao": _resumo_atividade_por_cargo(cargo)
            })

    return mesclar_experiencias(experiencias)


def extrair_experiencias_relevantes(texto: str) -> List[Dict]:
    """
    Extrai experiencias relevantes diretamente do texto bruto como fallback.
    """
    experiencias = extrair_experiencias_curriculo_texto(texto)
    if experiencias:
        return experiencias
    experiencias = _extrair_experiencias_ctps(texto)
    if experiencias:
        return experiencias

    texto_norm = _normalizar_texto(texto)
    cargos = [
        "supervisor em logistica",
        "comprador",
        "analista de compras",
        "assistente de compras",
        "assistente administrativo",
        "analista financeiro",
        "auxiliar administrativo",
    ]
    encontrados = []
    for cargo in cargos:
        if cargo in texto_norm:
            encontrados.append({
                "cargo": cargo.title(),
                "empresa": "",
                "periodo": "",
                "descricao": f"Atuacao como {cargo}."
            })
    return _limpar_experiencias(encontrados)


def mesclar_experiencias(*listas: List[Dict]) -> List[Dict]:
    """
    Une experiências de diferentes fontes, removendo duplicadas.
    """
    unidas = []
    vistos = set()
    vistos_sem_periodo = {}

    def _score(exp: Dict) -> int:
        periodo = (exp.get("periodo") or "")
        score = 0
        if "/" in periodo:
            score += 2
        if re.search(r"\d{2}/\d{2}/\d{4}", periodo):
            score += 2
        if exp.get("empresa"):
            score += 1
        if exp.get("descricao"):
            score += 1
        return score

    for lista in listas:
        for exp in (lista or []):
            if not isinstance(exp, dict):
                continue
            cargo = (exp.get("cargo") or "").strip()
            empresa = (exp.get("empresa") or "").strip()
            periodo = (exp.get("periodo") or "").strip()
            chave = (_canon_cargo(cargo), _canon_empresa(empresa), _normalizar_texto(periodo))
            if chave in vistos:
                continue
            chave_sem_periodo = (_canon_cargo(cargo), _canon_empresa(empresa))
            if chave_sem_periodo in vistos_sem_periodo:
                idx_existente = vistos_sem_periodo[chave_sem_periodo]
                if _score(exp) > _score(unidas[idx_existente]):
                    unidas[idx_existente] = exp
                continue
            vistos.add(chave)
            vistos_sem_periodo[chave_sem_periodo] = len(unidas)
            unidas.append(exp)
    return _limpar_experiencias(unidas)


def gerar_curriculo_html(usuario: Usuario, modelo: ModeloCurriculo) -> str:
    """
    Gera o HTML do currÃ­culo baseado no modelo selecionado.
    """
    usuario = normalizar_usuario_geral(usuario)

    # Processar dados
    experiencias_base = []
    for exp in usuario.experiencias:
        if hasattr(exp, "model_dump"):
            experiencias_base.append(exp.model_dump())
        elif isinstance(exp, dict):
            experiencias_base.append(exp)

    # Respeita o que veio do formulario/edicao (etapa 6).
    # Fallback para upload so quando nao houver nenhuma experiencia informada.
    if len(experiencias_base) == 0:
        caminho_upload = (getattr(usuario, "curriculo_antigo", None) or getattr(usuario, "carteira_trabalho", None) or "").strip()
        if not caminho_upload:
            try:
                uploads_dir = UPLOADS_DIR
                if os.path.isdir(uploads_dir):
                    candidatos = [
                        os.path.join(uploads_dir, nome)
                        for nome in os.listdir(uploads_dir)
                        if nome.lower().endswith((".pdf", ".jpg", ".jpeg", ".png"))
                    ]
                    if candidatos:
                        caminho_upload = max(candidatos, key=os.path.getmtime)
            except Exception:
                caminho_upload = ""
        if caminho_upload:
            try:
                if os.path.exists(caminho_upload):
                    if caminho_upload.lower().endswith(".pdf"):
                        texto_upload = extrair_texto_pdf(caminho_upload)
                    else:
                        texto_upload = extrair_texto_imagem(caminho_upload)
                    experiencias_extra = extrair_experiencias_relevantes(texto_upload)
                    experiencias_base = mesclar_experiencias(experiencias_extra)
            except Exception as e:
                _safe_log(f"Falha no fallback de experiencias por upload: {e}")

    experiencias_limpas = _limpar_experiencias(experiencias_base)
    habilidades_sugeridas = sugerir_habilidades_contexto(usuario.vagas, experiencias_limpas)
    usuario.habilidades = _dedupe_preservando_ordem(
        ajustar_complexidade_por_escolaridade(
            usuario.escolaridade.value, usuario.nivel_escolar.value, habilidades_sugeridas + usuario.habilidades
        )
    )
    usuario.experiencias = ajustar_campos_por_salario(usuario.salario.value, experiencias_limpas)

    # Montar experiencias
    exp_html = ""
    for exp in usuario.experiencias:
        if hasattr(exp, "model_dump"):
            exp_data = exp.model_dump()
        elif isinstance(exp, dict):
            exp_data = exp
        else:
            exp_data = {}

        cargo = exp_data.get("cargo", "Cargo") or "Cargo"
        cargo = re.sub(r"^(?:CBO\s+)?Cargo\s+", "", cargo, flags=re.IGNORECASE).strip()
        empresa = exp_data.get("empresa", "")
        periodo = _normalizar_periodo_texto(exp_data.get("periodo", ""))
        descricao = exp_data.get("descricao", "")
        descricao_norm = _normalizar_texto(descricao)
        cargo_norm = _normalizar_texto(cargo)
        if not descricao or len(descricao.strip()) < 45 or cargo_norm in descricao_norm:
            descricao = _resumo_atividade_por_cargo(cargo)
        cargo = _polir_texto_pt(cargo)
        descricao = _polir_texto_pt(descricao)
        titulo = f"{cargo} - {empresa}" if empresa else cargo
        exp_html += f"<div><h3>{html_lib.escape(titulo or 'Experiencia')}</h3>"
        if periodo:
            exp_html += f"<p><strong>Período:</strong> {html_lib.escape(periodo)}</p>"
        if descricao:
            exp_html += f"<p>{html_lib.escape(descricao)}</p>"
        exp_html += "</div>"
    if not exp_html:
        exp_html = ""

    # Montar habilidades
    hab_html = "".join(f"<li>{html_lib.escape(_polir_texto_pt(h))}</li>" for h in usuario.habilidades)
    if not hab_html:
        hab_html = ""

    objetivo = ", ".join(_polir_texto_pt(v) for v in usuario.vagas) if usuario.vagas else ""
    dados = {
        "nome": html_lib.escape(usuario.nome or ""),
        "cidade": html_lib.escape(usuario.cidade or ""),
        "telefone": html_lib.escape(usuario.telefone or ""),
        "email": html_lib.escape(usuario.email or ""),
        "vagas": html_lib.escape(objetivo),
        "escolaridade": html_lib.escape(usuario.escolaridade.value),
        "nivel_escolar": html_lib.escape(usuario.nivel_escolar.value),
        "experiencias": exp_html,
        "habilidades": hab_html,
    }

    template = _corrigir_mojibake((modelo.template_html or "").strip())
    if not template:
        template = _corrigir_mojibake(gerar_modelos()[0].template_html.strip())
    html_final = _corrigir_mojibake(template.format(**dados))
    cursos_extras = _polir_texto_pt(getattr(usuario, "cursos_extras", "") or "")
    if cursos_extras:
        itens_cursos = [
            _polir_texto_pt(item)
            for item in re.split(r"[,\n;]+", cursos_extras)
            if (item or "").strip()
        ]
        cursos_li = "".join(f"<li>{html_lib.escape(item)}</li>" for item in itens_cursos)
        cursos_listado = f"<ul>{cursos_li}</ul>" if cursos_li else f"<p>{html_lib.escape(cursos_extras)}</p>"

        if modelo.id == 2:
            cursos_conteudo_2 = (
                f"<ul style=\"margin:0; padding-left:18px;\">{cursos_li}</ul>"
                if cursos_li
                else f"<p style=\"margin:0;\">{html_lib.escape(cursos_extras)}</p>"
            )
            secao_cursos = (
                '<section style="grid-column:1 / -1; background:#fff; border:1px solid #dbe6ff; border-radius:10px; padding:12px;">'
                '<h2 style="margin:0 0 8px 0; color:#1d4ed8;">Cursos ou experiencias nao registradas</h2>'
                f"{cursos_conteudo_2}"
                "</section>"
            )
        elif modelo.id == 3:
            secao_cursos = (
                '<section style="margin-bottom: 20px;">'
                "<h2>Cursos ou experiencias nao registradas</h2>"
                f"{cursos_listado}"
                "</section>"
            )
        elif modelo.id == 4:
            secao_cursos = (
                '<section style="margin-bottom: 20px;">'
                '<h2 style="border-bottom: 1px solid #000;">Cursos ou experiencias nao registradas</h2>'
                f"{cursos_listado}"
                "</section>"
            )
        elif modelo.id == 5:
            secao_cursos = (
                '<section style="background: white; padding: 15px; border-radius: 8px;">'
                '<h2 style="color: #007bff;">Cursos ou experiencias nao registradas</h2>'
                f"{cursos_listado}"
                "</section>"
            )
        else:
            secao_cursos = (
                "<section>"
                "<h2>Cursos ou experiencias nao registradas</h2>"
                f"{cursos_listado}"
                "</section>"
            )
        if re.search(r"(?is)</body>", html_final):
            html_final = re.sub(r"(?is)</body>", secao_cursos + "</body>", html_final, count=1)
        elif re.search(r"(?is)</div>\s*$", html_final):
            html_final = re.sub(r"(?is)</div>\s*$", secao_cursos + "</div>", html_final, count=1)
        else:
            html_final += secao_cursos
    return html_final


def gerar_pdf(html_content: str, nome: str) -> tuple[str, str]:
    """
    Gera PDF a partir do HTML usando weasyprint para renderizaÃ§Ã£o profissional.
    """
    os.makedirs(OUTPUTS_DIR, exist_ok=True)
    pdf_path = os.path.join(OUTPUTS_DIR, f"{nome}.pdf")

    try:
        from weasyprint import HTML, CSS

        css = CSS(string="""
        @page {
            size: A4;
            margin: 12mm;
        }
        html, body {
            margin: 0;
            padding: 0;
        }
        """)

        html_doc = HTML(string=html_content)
        html_doc.write_pdf(pdf_path, stylesheets=[css])

        _safe_log(f"PDF gerado com sucesso: {pdf_path}")
        return pdf_path, "weasyprint"
    except Exception as e:
        _safe_log(f"WeasyPrint indisponivel, usando fallback ReportLab: {e}")
        model_match = re.search(r'data-model-id=["\'](\d+)["\']', html_content or "", flags=re.IGNORECASE)
        model_id = int(model_match.group(1)) if model_match else 1

        html_src = html_content or ""
        html_src = re.sub(r"(?is)<style[^>]*>.*?</style>", " ", html_src)
        html_src = re.sub(r"(?is)<script[^>]*>.*?</script>", " ", html_src)
        html_src = re.sub(r"(?is)<head[^>]*>.*?</head>", " ", html_src)
        body_match = re.search(r"(?is)<body[^>]*>(.*)</body>", html_src)
        html_body = body_match.group(1) if body_match else html_src

        blocks = re.findall(r"(?is)<(h1|h2|h3|p|li)[^>]*>(.*?)</\1>", html_body)
        if not blocks:
            texto = re.sub(r"<[^>]+>", " ", html_body)
            texto = re.sub(r"\s+", " ", html_lib.unescape(texto)).strip()
            blocks = [("p", texto)]

        doc = SimpleDocTemplate(pdf_path, pagesize=letter)
        styles = getSampleStyleSheet()

        model_theme = {
            1: {"font": "Times-Roman", "title_font": "Times-Bold", "title_color": colors.HexColor("#1f2937"), "h2_color": colors.HexColor("#334155"), "title_align": 1, "h2_upper": True, "extra_space": 1.0, "bullet": "&bull;", "h2_prefix": ""},
            2: {"font": "Helvetica", "title_font": "Helvetica-Bold", "title_color": colors.HexColor("#1d4ed8"), "h2_color": colors.HexColor("#1d4ed8"), "title_align": 0, "h2_upper": False, "extra_space": 1.35, "bullet": "&#9632;", "h2_prefix": "■ "},
            3: {"font": "Helvetica", "title_font": "Helvetica-Bold", "title_color": colors.HexColor("#111827"), "h2_color": colors.HexColor("#6b7280"), "title_align": 0, "h2_upper": True, "extra_space": 0.9, "bullet": "-", "h2_prefix": ""},
            4: {"font": "Times-Roman", "title_font": "Times-Bold", "title_color": colors.HexColor("#111111"), "h2_color": colors.HexColor("#111111"), "title_align": 1, "h2_upper": True, "extra_space": 1.45, "bullet": "&bull;", "h2_prefix": ""},
            5: {"font": "Helvetica", "title_font": "Helvetica-Bold", "title_color": colors.HexColor("#0ea5e9"), "h2_color": colors.HexColor("#0ea5e9"), "title_align": 0, "h2_upper": False, "extra_space": 1.2, "bullet": "&#10148;", "h2_prefix": "▸ "},
        }.get(model_id, {"font": "Helvetica", "title_font": "Helvetica-Bold", "title_color": colors.HexColor("#1f2937"), "h2_color": colors.HexColor("#334155")})

        title_style = ParagraphStyle(
            "cv_title",
            parent=styles["Title"],
            fontName=model_theme["title_font"],
            textColor=model_theme["title_color"],
            alignment=model_theme["title_align"],
            fontSize=18,
            spaceAfter=10
        )
        h2_style = ParagraphStyle(
            "cv_h2",
            parent=styles["Heading2"],
            fontName=model_theme["title_font"],
            textColor=model_theme["h2_color"],
            fontSize=13,
            spaceBefore=8,
            spaceAfter=4
        )
        h3_style = ParagraphStyle("cv_h3", parent=styles["Heading3"], fontName=model_theme["title_font"], fontSize=11, spaceBefore=6 * model_theme["extra_space"], spaceAfter=2)
        normal = ParagraphStyle("cv_normal", parent=styles["Normal"], fontName=model_theme["font"], fontSize=10.5, leading=14, spaceAfter=4 * model_theme["extra_space"])
        bullet = ParagraphStyle("cv_bullet", parent=normal, leftIndent=14, bulletIndent=6)

        story = []
        for tag, raw in blocks:
            text = re.sub(r"<[^>]+>", " ", raw or "")
            text = _corrigir_mojibake(re.sub(r"\s+", " ", html_lib.unescape(text)).strip())
            text = re.sub(r"\bPerido\b", "Período", text, flags=re.IGNORECASE)
            text = re.sub(r"\bPeriodo\b", "Período", text, flags=re.IGNORECASE)
            text = text.replace("PerÃodo", "Período")
            if not text:
                continue
            tag_l = tag.lower()
            if tag_l == "h1":
                story.append(Paragraph(text, title_style))
                story.append(Spacer(1, 0.12 * inch))
            elif tag_l == "h2":
                text = f"{model_theme.get('h2_prefix','')}{text}"
                if model_theme["h2_upper"]:
                    text = text.upper()
                story.append(Paragraph(text, h2_style))
                if model_id in (2, 5):
                    story.append(Paragraph("<font color='#93c5fd'>______________________________</font>", normal))
            elif tag_l == "h3":
                story.append(Paragraph(text, h3_style))
            elif tag_l == "li":
                story.append(Paragraph(f"{model_theme.get('bullet','&bull;')} {text}", bullet))
            else:
                story.append(Paragraph(text, normal))

        if not story:
            raise ValueError("HTML sem conteudo renderizavel para PDF")
        doc.build(story)
        _safe_log(f"PDF fallback gerado com sucesso: {pdf_path}")
        return pdf_path, "reportlab"


def salvar_upload(file, filename: str) -> str:
    """
    Salva arquivo uploadado e retorna caminho.
    """
    os.makedirs(UPLOADS_DIR, exist_ok=True)
    caminho = os.path.join(UPLOADS_DIR, filename)
    with open(caminho, "wb") as f:
        f.write(file.file.read())
    return caminho


def extrair_texto_pdf(caminho_pdf: str) -> str:
    """
    Extrai texto de um arquivo PDF.
    """
    texto = ""
    try:
        with pdfplumber.open(caminho_pdf) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text:
                    texto += page_text + "\n"
        _safe_log(f"Texto extraÃ­do do PDF ({len(texto)} chars):", texto[:1000])  # Debug
    except Exception as e:
        _safe_log(f"Erro ao extrair texto do PDF: {e}")
    return texto


def extrair_texto_imagem(caminho_imagem: str) -> str:
    """
    Extrai texto de uma imagem usando OCR.
    """
    texto = ""
    try:
        import easyocr

        reader = easyocr.Reader(['en', 'pt'])
        result = reader.readtext(caminho_imagem)
        texto = ' '.join([item[1] for item in result])
        _safe_log(f"Texto extraÃ­do da imagem com EasyOCR ({len(texto)} chars):", texto[:1000])
        return texto
    except Exception as e:
        _safe_log(f"EasyOCR indisponivel/falhou, tentando Tesseract: {e}")

    try:
        import pytesseract
        from PIL import Image

        texto = pytesseract.image_to_string(Image.open(caminho_imagem), lang="por+eng")
        _safe_log(f"Texto extraÃ­do da imagem com Tesseract ({len(texto)} chars):", texto[:1000])
    except Exception as e:
        _safe_log(f"Erro ao extrair texto da imagem: {e}")
    return texto


def extrair_dados_curriculo(texto: str) -> Dict:
    """
    Extrai dados do currÃ­culo a partir do texto usando IA (OpenAI GPT).
    """
    try:
        try:
            import openai
        except Exception:
            _safe_log("Biblioteca openai indisponivel, usando extração manual")
            return extrair_dados_curriculo_manual(texto)

        # Configurar OpenAI (usar variÃ¡vel de ambiente para a chave)
        openai.api_key = os.getenv('OPENAI_API_KEY')
        if not openai.api_key:
            _safe_log("OPENAI_API_KEY nÃ£o configurada, usando extraÃ§Ã£o manual")
            return extrair_dados_curriculo_manual(texto)

        prompt = f"""
Extraia os dados pessoais, experiÃªncias profissionais, habilidades e escolaridade do seguinte texto de currÃ­culo.
Retorne apenas um JSON vÃ¡lido com a estrutura exata:

{{
    "nome": "Nome completo ou null",
    "telefone": "NÃºmero de telefone ou null",
    "email": "Email ou null",
    "cidade": "Cidade ou null",
    "escolaridade": "NÃ­vel de escolaridade ou null",
    "experiencias": [
        {{
            "cargo": "Cargo ocupado",
            "empresa": "Nome da empresa",
            "descricao": "DescriÃ§Ã£o das atividades",
            "periodo": "PerÃ­odo de trabalho"
        }}
    ],
    "habilidades": ["lista", "de", "habilidades"]
}}

Texto do currÃ­culo:
{texto[:4000]}  # Limitar tamanho para nÃ£o exceder token limits
"""

        response = openai.ChatCompletion.create(
            model="gpt-3.5-turbo",
            messages=[{"role": "user", "content": prompt}],
            max_tokens=1000,
            temperature=0.1
        )

        resultado = response.choices[0].message.content.strip()
        
        # Tentar parsear JSON
        try:
            dados = json.loads(resultado)
            dados = _validar_dados_contra_texto_fonte(dados, texto)
            _safe_log("Dados extraÃ­dos pela IA:", dados)
            return dados
        except json.JSONDecodeError:
            _safe_log("Erro ao parsear JSON da IA, usando extraÃ§Ã£o manual")
            return extrair_dados_curriculo_manual(texto)

    except Exception as e:
        _safe_log(f"Erro na extraÃ§Ã£o com IA: {e}, usando extraÃ§Ã£o manual")
        return extrair_dados_curriculo_manual(texto)


def extrair_dados_curriculo_manual(texto: str) -> Dict:
    """
    Extrai dados do curriculo com fallback por regex e heuristicas.
    """
    dados = {
        "nome": None,
        "telefone": None,
        "email": None,
        "cidade": None,
        "escolaridade": None,
        "experiencias": [],
        "habilidades": []
    }

    linhas = [linha.strip() for linha in texto.split("\n") if linha and linha.strip()]
    texto_norm = _normalizar_texto(texto)

    vagas_objetivo = extrair_vagas_objetivo(texto)
    if vagas_objetivo:
        dados["vagas"] = vagas_objetivo

    experiencias_curriculo = extrair_experiencias_curriculo_texto(texto)
    if experiencias_curriculo:
        dados["experiencias"] = experiencias_curriculo

    def _linha_nome_valida(linha: str) -> bool:
        linha_limpa = re.sub(r"[^A-Za-zÀ-ÿ\s]", " ", linha).strip()
        if not linha_limpa or any(ch.isdigit() for ch in linha):
            return False
        tokens = [t for t in linha_limpa.split() if len(t) > 1]
        if len(tokens) < 2 or len(tokens) > 5:
            return False
        texto_baixo = linha.lower()
        bloqueios = [
            "curriculo", "currículo", "dados pessoais", "objetivo", "resumo", "perfil",
            "experiencia", "experiência", "habilidade", "contato", "telefone",
            "email", "e-mail", "linkedin", "github", "rua", "avenida", "nome civil",
            "carteira de trabalho", "carteira de trabalho digital", "ctps",
            "republica federativa", "república federativa", "ministerio do trabalho",
            "ministério do trabalho", "documento", "identidade"
        ]
        return not any(b in texto_baixo for b in bloqueios)

    for linha in linhas[:25]:
        match_nome = re.search(r"(?:^|\b)nome\s*:\s*([A-Za-zÀ-ÿ\s]{5,})", linha, re.IGNORECASE)
        if match_nome:
            candidato = re.sub(r"\s+", " ", match_nome.group(1)).strip()
            if _linha_nome_valida(candidato):
                dados["nome"] = " ".join(p.capitalize() for p in candidato.split())
                break

    if not dados["nome"]:
        for linha in linhas[:25]:
            if _linha_nome_valida(linha):
                candidato = re.sub(r"\s+", " ", re.sub(r"[^A-Za-zÀ-ÿ\s]", " ", linha)).strip()
                dados["nome"] = " ".join(p.capitalize() for p in candidato.split())
                break

    if not dados["nome"]:
        nome_civil_match = re.search(r"nome\s+civil\s+([A-ZÀ-Ÿ\s]{6,})\s+CPF", texto, re.IGNORECASE)
        if nome_civil_match:
            candidato = re.sub(r"\s+", " ", nome_civil_match.group(1)).strip()
            if _linha_nome_valida(candidato):
                dados["nome"] = " ".join(p.capitalize() for p in candidato.split())

    telefone_patterns = [
        r"(?:\+55\s?)?\(?\d{2}\)?\s?9?\d{4}-?\d{4}",
        r"\(\d{2}\)\s?\d{4,5}-\d{4}"
    ]
    chaves_telefone = ("tel", "telefone", "fone", "cel", "celular", "whatsapp", "contato")
    for linha in linhas:
        linha_lower = linha.lower()
        if not any(chave in linha_lower for chave in chaves_telefone):
            continue
        for pattern in telefone_patterns:
            match = re.search(pattern, linha)
            if not match:
                continue
            tel = re.sub(r"[^\d]", "", match.group())
            if tel.startswith("55") and len(tel) > 11:
                tel = tel[2:]
            if len(tel) in (10, 11):
                dados["telefone"] = tel
                break
        if dados["telefone"]:
            break

    email_pattern = r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b"
    match = re.search(email_pattern, texto, re.IGNORECASE)
    if match:
        dados["email"] = match.group()

    cidade_patterns = [
        r"cidade\s*:\s*([A-Za-zÀ-ÿ\s]{3,})",
        r"^\s*([A-Za-zÀ-ÿ\s]{3,})\s*[-/]\s*([A-Z]{2})\s*$",
        r"^\s*([A-Za-zÀ-ÿ\s]{3,}),\s*([A-Z]{2})\s*$"
    ]
    for linha in linhas:
        if "@" in linha:
            continue
        for cidade_pattern in cidade_patterns:
            match = re.search(cidade_pattern, linha, re.IGNORECASE)
            if match:
                cidade = re.sub(r"\s+", " ", match.group(1)).strip()
                if 1 <= len(cidade.split()) <= 4 and not any(ch.isdigit() for ch in cidade):
                    dados["cidade"] = cidade
                    break
        if dados["cidade"]:
            break

    if not dados["cidade"]:
        match = re.search(r"\b([A-Za-zÀ-ÿ]{3,}(?:\s+[A-Za-zÀ-ÿ]{2,}){0,2})\s*[-/]\s*([A-Z]{2})\b", texto, re.IGNORECASE)
        if match:
            cidade = re.sub(r"\s+", " ", match.group(1)).strip()
            if 1 <= len(cidade.split()) <= 4:
                dados["cidade"] = cidade

    escolaridades = [
        "ensino fundamental", "ensino médio", "ensino medio", "ensino tecnico", "ensino técnico",
        "ensino superior", "graduação", "graduacao", "pós-graduação", "pos-graduacao",
        "mestrado", "doutorado", "bacharel"
    ]
    texto_lower = texto.lower()
    for esc in escolaridades:
        if esc in texto_lower:
            if "fundamental" in esc:
                dados["escolaridade"] = "Ensino Fundamental"
            elif "medio" in esc or "médio" in esc:
                dados["escolaridade"] = "Ensino Médio"
            elif "tecnico" in esc or "técnico" in esc:
                dados["escolaridade"] = "Ensino Técnico"
            elif "superior" in esc or "gradu" in esc or "bacharel" in esc:
                dados["escolaridade"] = "Ensino Superior"
            elif "mestrado" in esc:
                dados["escolaridade"] = "Mestrado"
            elif "doutorado" in esc:
                dados["escolaridade"] = "Doutorado"
            break

    exp_patterns = [r"experi[êe]ncia", r"trabalho", r"cargo", r"empresa", r"fun[çc][aã]o", r"atua[çc][aã]o"]

    # Parser dedicado para CTPS
    if "carteira de trabalho" in texto_norm or "contratos de trabalho" in texto_norm:
        dados["experiencias"] = _extrair_experiencias_ctps(texto) or dados["experiencias"]

    exp_section_start = None
    for i, linha in enumerate(linhas):
        if any(re.search(p, linha.lower(), re.IGNORECASE) for p in exp_patterns):
            exp_section_start = i + 1
            break

    if exp_section_start and not dados["experiencias"]:
        current_exp = {}
        for linha in linhas[exp_section_start:exp_section_start + 40]:
            linha = linha.strip()
            if not linha:
                if current_exp and (current_exp.get("cargo") or current_exp.get("empresa")):
                    dados["experiencias"].append(current_exp)
                    current_exp = {}
                continue

            if not current_exp.get("cargo") and len(linha.split()) <= 10 and not re.search(r"\d{4}", linha):
                current_exp["cargo"] = linha
            elif not current_exp.get("empresa") and ("ltda" in linha.lower() or "s.a" in linha.lower() or len(linha.split()) > 3):
                current_exp["empresa"] = linha
            elif not current_exp.get("periodo") and re.search(r"\d{1,2}/\d{4}|\d{4}", linha):
                current_exp["periodo"] = linha
            else:
                if not current_exp.get("descricao"):
                    current_exp["descricao"] = linha
                else:
                    current_exp["descricao"] += " " + linha

            if len(dados["experiencias"]) >= 5:
                break

        if current_exp and (current_exp.get("cargo") or current_exp.get("empresa")):
            dados["experiencias"].append(current_exp)

    hab_patterns = [r"habilidade", r"compet[êe]ncia", r"skill", r"conhecimento"]
    hab_section_start = None
    for i, linha in enumerate(linhas):
        if any(re.search(p, linha, re.IGNORECASE) for p in hab_patterns):
            hab_section_start = i + 1
            break

    if hab_section_start:
        for linha in linhas[hab_section_start:hab_section_start + 20]:
            linha = linha.strip()
            if linha and not linha.lower().startswith(("experi", "escola", "contato")):
                for hab in re.split(r"[;,.\n]", linha):
                    hab = hab.strip().lstrip("√- ").strip()
                    hab = _normalizar_campo_profissional(hab, titulo=True)
                    if hab and len(hab) > 2:
                        dados["habilidades"].append(hab)
                if len(dados["habilidades"]) >= 15:
                    break

    dados["experiencias"] = _limpar_experiencias(dados["experiencias"])
    _safe_log("Dados extraidos (manual):", dados)
    return dados









