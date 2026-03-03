from enum import Enum
from typing import Any, Dict, List, Optional
import unicodedata

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator


class Escolaridade(str, Enum):
    fundamental = "Ensino Fundamental"
    medio = "Ensino M\u00e9dio"
    tecnico = "Ensino T\u00e9cnico"
    superior = "Ensino Superior"
    pos_graduacao = "P\u00f3s-Gradua\u00e7\u00e3o"
    mestrado = "Mestrado"
    doutorado = "Doutorado"


class NivelEscolar(str, Enum):
    incompleto = "Incompleto"
    completo = "Completo"
    cursando = "Cursando"


class FaixaSalarial(str, Enum):
    ate_2000 = "At\u00e9 R$ 2.000"
    de_2000_a_5000 = "R$ 2.000 - R$ 5.000"
    de_5000_a_10000 = "R$ 5.000 - R$ 10.000"
    acima_10000 = "Acima de R$ 10.000"


def _normalize_text(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    text = unicodedata.normalize("NFD", text)
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    return text.lower()


class Experiencia(BaseModel):
    """
    Modelo para experiencia profissional.
    """

    cargo: str = Field("", description="Cargo ocupado na empresa")
    empresa: str = Field("", description="Nome da empresa")
    descricao: str = Field("", description="Descricao das atividades realizadas")
    periodo: str = Field("", description="Periodo de trabalho (ex: Jan 2020 - Dez 2022)")


class Usuario(BaseModel):
    """
    Modelo principal para os dados do usuario para geracao de curriculo.
    """

    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    nome: str = Field(..., min_length=1, description="Nome completo do usuario")
    cidade: str = Field(..., description="Cidade de residencia")
    telefone: str = Field(..., description="Numero de telefone")
    email: Optional[str] = Field(None, description="Email opcional")

    escolaridade: Escolaridade = Field(Escolaridade.medio, description="Nivel de escolaridade")
    nivel_escolar: NivelEscolar = Field(
        NivelEscolar.completo,
        description="Status da escolaridade",
        validation_alias=AliasChoices("nivel_escolar", "nivelEscolar"),
    )

    vagas: List[str] = Field(default_factory=list, description="Lista de vagas pretendidas")
    salario: FaixaSalarial = Field(FaixaSalarial.ate_2000, description="Faixa salarial pretendida")

    habilidades: List[str] = Field(default_factory=list, description="Habilidades sugeridas ou adicionadas")
    cursos_extras: Optional[str] = Field(
        None,
        description="Cursos ou experiencias nao registradas (opcional)",
        validation_alias=AliasChoices("cursos_extras", "cursosExtras"),
    )
    experiencias: List[Experiencia] = Field(default_factory=list, description="Experiencias profissionais")

    atividade_informal: bool = Field(
        False,
        description="Se possui atividade informal",
        validation_alias=AliasChoices("atividade_informal", "atividadeInformal"),
    )
    descricao_informal: Optional[str] = Field(
        None,
        description="Descricao da atividade informal",
        validation_alias=AliasChoices("descricao_informal", "descInformal"),
    )

    curriculo_antigo: Optional[str] = Field(None, description="Caminho para curriculo antigo uploadado")
    carteira_trabalho: Optional[str] = Field(None, description="Caminho para carteira de trabalho uploadada")

    @field_validator("vagas", "habilidades", mode="before")
    @classmethod
    def normalizar_listas(cls, value: Any) -> List[str]:
        if value is None:
            return []
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item and item.strip()]
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        return []

    @field_validator("escolaridade", mode="before")
    @classmethod
    def normalizar_escolaridade(cls, value: Any) -> Any:
        normalized = _normalize_text(value)
        if not normalized:
            return Escolaridade.medio.value
        mapping = {
            "ensino fundamental": Escolaridade.fundamental.value,
            "ensino medio": Escolaridade.medio.value,
            "ensino tecnico": Escolaridade.tecnico.value,
            "ensino superior": Escolaridade.superior.value,
            "pos-graduacao": Escolaridade.pos_graduacao.value,
            "pos graduacao": Escolaridade.pos_graduacao.value,
            "mestrado": Escolaridade.mestrado.value,
            "doutorado": Escolaridade.doutorado.value,
        }
        return mapping.get(normalized, value)

    @field_validator("nivel_escolar", mode="before")
    @classmethod
    def normalizar_nivel_escolar(cls, value: Any) -> Any:
        normalized = _normalize_text(value)
        if not normalized:
            return NivelEscolar.completo.value
        mapping = {
            "incompleto": NivelEscolar.incompleto.value,
            "completo": NivelEscolar.completo.value,
            "cursando": NivelEscolar.cursando.value,
        }
        return mapping.get(normalized, value)

    @field_validator("salario", mode="before")
    @classmethod
    def normalizar_salario(cls, value: Any) -> Any:
        normalized = _normalize_text(value)
        if not normalized:
            return FaixaSalarial.ate_2000.value
        mapping = {
            "ate r$ 2.000": FaixaSalarial.ate_2000.value,
            "r$ 2.000 - r$ 5.000": FaixaSalarial.de_2000_a_5000.value,
            "r$ 5.000 - r$ 10.000": FaixaSalarial.de_5000_a_10000.value,
            "acima de r$ 10.000": FaixaSalarial.acima_10000.value,
        }
        return mapping.get(normalized, value)

    @field_validator("experiencias", mode="before")
    @classmethod
    def normalizar_experiencias(cls, value: Any) -> List[Dict[str, Any]]:
        if value is None or not isinstance(value, list):
            return []
        experiencias: List[Dict[str, Any]] = []
        for exp in value:
            if not isinstance(exp, dict):
                continue
            item = {
                "cargo": (exp.get("cargo") or "").strip(),
                "empresa": (exp.get("empresa") or "").strip(),
                "descricao": (exp.get("descricao") or "").strip(),
                "periodo": (exp.get("periodo") or "").strip(),
            }
            if item["cargo"] or item["empresa"] or item["descricao"] or item["periodo"]:
                experiencias.append(item)
        return experiencias


class ModeloCurriculo(BaseModel):
    """
    Modelo para representar um layout de curriculo.
    """

    id: int = Field(..., description="ID unico do modelo")
    nome: str = Field(..., description="Nome do modelo")
    descricao: str = Field(..., description="Descricao breve do modelo")
    template_html: str = Field(..., description="Template HTML do modelo")


class GerarCurriculoRequest(BaseModel):
    """
    Request para gerar curriculo.
    """

    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    usuario: Usuario
    modelo_id: int = Field(
        1,
        description="ID do modelo selecionado",
        validation_alias=AliasChoices("modelo_id", "modeloId"),
    )


class GerarPdfRequest(BaseModel):
    """
    Request para gerar PDF a partir de HTML editado no frontend.
    """

    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    html_content: str = Field(
        ...,
        min_length=1,
        description="HTML do curriculo que sera renderizado no PDF",
        validation_alias=AliasChoices("html_content", "htmlContent"),
    )
    nome_arquivo: str = Field(
        "curriculo",
        description="Nome base do arquivo PDF",
        validation_alias=AliasChoices("nome_arquivo", "nomeArquivo"),
    )


class UploadPdfResponse(BaseModel):
    """
    Response para upload de PDF.
    """

    caminho: str = Field(..., description="Caminho do arquivo salvo")
    dados_extraidos: Optional[Dict] = Field(None, description="Dados extraidos do PDF")
    vagas_sugeridas: Optional[List[str]] = Field(
        None, description="Vagas sugeridas baseadas nas experiencias"
    )
    habilidades_sugeridas: Optional[List[str]] = Field(
        None, description="Habilidades sugeridas com base em vagas e experiencias"
    )
