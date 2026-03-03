import asyncio
import json
import os
import re
import uuid
from typing import Dict, List, Optional

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError

from models.usuario import (
    Experiencia,
    GerarCurriculoRequest,
    GerarPdfRequest,
    ModeloCurriculo,
    UploadPdfResponse,
    Usuario,
)
from services.gerador import (
    extrair_dados_curriculo,
    extrair_experiencias_relevantes,
    extrair_texto_imagem,
    extrair_texto_pdf,
    gerar_curriculo_html,
    gerar_modelos,
    gerar_pdf,
    mesclar_experiencias,
    sanitizar_dados_extraidos,
    salvar_upload,
    sugerir_habilidades_contexto,
    sugerir_vagas_baseado_experiencias,
    normalizar_usuario_geral,
)

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOADS_DIR = os.path.join(BACKEND_DIR, "uploads")
OUTPUTS_DIR = os.path.join(BACKEND_DIR, "gerados")


def _norm(s: str) -> str:
    return " ".join((s or "").strip().lower().split())


def _safe_filename(value: str) -> str:
    base = (value or "curriculo").strip()
    base = "".join(ch if ch.isalnum() or ch in ("_", "-") else "_" for ch in base)
    base = "_".join(filter(None, base.split("_")))
    return base or "curriculo"


def _flatten_usuario(usuario: Usuario) -> Dict:
    data = usuario.model_dump()
    data["experiencias"] = [exp.model_dump() for exp in (usuario.experiencias or [])]
    return data


def _coercer_experiencias_model(experiencias_raw) -> List[Experiencia]:
    """
    Garante consistencia de tipagem: Usuario.experiencias deve ser sempre List[Experiencia].
    """
    experiencias_model: List[Experiencia] = []
    for exp in (experiencias_raw or []):
        if isinstance(exp, Experiencia):
            experiencias_model.append(exp)
            continue
        if hasattr(exp, "model_dump"):
            exp = exp.model_dump()
        if isinstance(exp, dict):
            experiencias_model.append(Experiencia.model_validate(exp))
    return experiencias_model


def _coletar_strings(value):
    if isinstance(value, str):
        yield value
        return
    if isinstance(value, list):
        for item in value:
            yield from _coletar_strings(item)
        return
    if isinstance(value, dict):
        for item in value.values():
            yield from _coletar_strings(item)


def _validar_usuario_para_geracao(usuario: Usuario):
    dados = _flatten_usuario(usuario)
    obrigatorios = {
        "nome": "Nome completo",
        "cidade": "Cidade",
        "telefone": "Telefone",
    }
    faltando = [label for key, label in obrigatorios.items() if not str(dados.get(key, "")).strip()]
    if faltando:
        raise HTTPException(
            status_code=422,
            detail=f"Dados obrigatorios ausentes para gerar curriculo: {', '.join(faltando)}",
        )

    tem_experiencia = bool(dados.get("experiencias"))
    tem_habilidades = bool(dados.get("habilidades"))
    tem_vagas = bool(dados.get("vagas"))
    if not (tem_experiencia or tem_habilidades or tem_vagas):
        raise HTTPException(
            status_code=422,
            detail="Nao ha dados profissionais suficientes para gerar curriculo (experiencias, habilidades ou vagas).",
        )

    for trecho in _coletar_strings(dados):
        texto = (trecho or "").strip().lower()
        if not texto:
            continue
        if "..." in texto:
            raise HTTPException(status_code=422, detail="Curriculo contem placeholders invalidos ('...').")


def _validar_html_gerado(html: str, usuario: Optional[Usuario] = None):
    texto = " ".join((html or "").replace("\n", " ").split()).strip().lower()
    if len(texto) < 300:
        raise HTTPException(status_code=422, detail="HTML do curriculo ficou vazio ou muito curto.")
    bloqueios = [
        "...",
        "sem conteudo disponivel",
        "nenhuma experiencia informada",
        "vaga em aberto",
    ]
    if any(b in texto for b in bloqueios):
        raise HTTPException(status_code=422, detail="HTML contem placeholders ou secoes vazias.")
    if usuario and (usuario.experiencias or []):
        # Se existem experiencias no modelo final, o HTML precisa conter blocos semanticos de experiencia.
        if not re.search(r"<h3[^>]*>.*?</h3>", html or "", flags=re.IGNORECASE | re.DOTALL):
            raise HTTPException(status_code=422, detail="HTML nao contem experiencias renderizadas.")


def _merge_unique_strings(*listas: Optional[List[str]]) -> List[str]:
    out = []
    seen = set()
    for lista in listas:
        for item in (lista or []):
            val = str(item or "").strip()
            key = val.lower()
            if not val or key in seen:
                continue
            seen.add(key)
            out.append(val)
    return out


def _merge_extracted_data(base: Dict, extra: Dict) -> Dict:
    merged = dict(base or {})
    extra = dict(extra or {})
    for campo in ["nome", "telefone", "email", "cidade", "escolaridade", "nivel_escolar"]:
        if not merged.get(campo) and extra.get(campo):
            merged[campo] = extra.get(campo)
    merged["experiencias"] = mesclar_experiencias(
        merged.get("experiencias", []),
        extra.get("experiencias", []),
    )
    merged["habilidades"] = _merge_unique_strings(merged.get("habilidades"), extra.get("habilidades"))
    merged["vagas"] = _merge_unique_strings(merged.get("vagas"), extra.get("vagas"))
    return sanitizar_dados_extraidos(merged)


def _processar_arquivo_upload(file: UploadFile) -> Dict:
    caminho = salvar_upload(file, file.filename)
    is_pdf = file.filename.lower().endswith(".pdf")
    texto = extrair_texto_pdf(caminho) if is_pdf else extrair_texto_imagem(caminho)
    dados_extraidos = sanitizar_dados_extraidos(extrair_dados_curriculo(texto))
    experiencias_fallback = extrair_experiencias_relevantes(texto)
    dados_extraidos["experiencias"] = mesclar_experiencias(
        dados_extraidos.get("experiencias", []), experiencias_fallback
    )
    vagas_sugeridas = sugerir_vagas_baseado_experiencias(dados_extraidos.get("experiencias", []))
    vagas_contexto = dados_extraidos.get("vagas", []) if dados_extraidos.get("vagas") else vagas_sugeridas
    habilidades_sugeridas = sugerir_habilidades_contexto(
        vagas_contexto, dados_extraidos.get("experiencias", [])
    )
    return {
        "caminho": caminho,
        "dados_extraidos": dados_extraidos,
        "vagas_sugeridas": vagas_sugeridas,
        "habilidades_sugeridas": habilidades_sugeridas,
    }


def _gerar_curriculo_core(usuario: Usuario, modelo_id: int):
    modelos = gerar_modelos()
    modelo = next((m for m in modelos if m.id == modelo_id), None)
    if not modelo:
        raise HTTPException(status_code=404, detail="Modelo nao encontrado")

    usuario = normalizar_usuario_geral(usuario)

    experiencias_atuais = []
    for exp in (usuario.experiencias or []):
        if isinstance(exp, Experiencia):
            experiencias_atuais.append(exp.model_dump())
        elif hasattr(exp, "model_dump"):
            experiencias_atuais.append(exp.model_dump())
        elif isinstance(exp, dict):
            experiencias_atuais.append(exp)

    if experiencias_atuais:
        experiencias_completas = experiencias_atuais
    else:
        experiencias_completas = _enriquecer_experiencias_por_upload(usuario)

    # Conversao explicita para manter a tipagem correta do Usuario (List[Experiencia]).
    usuario.experiencias = _coercer_experiencias_model(experiencias_completas)
    _validar_usuario_para_geracao(usuario)

    html = gerar_curriculo_html(usuario, modelo)
    print("HTML LENGTH:", len(html or ""))
    _validar_html_gerado(html, usuario=usuario)
    if not (html or "").strip():
        raise HTTPException(status_code=422, detail="HTML vazio antes da geracao de PDF.")

    pdf_path, _pdf_engine = gerar_pdf(html, _safe_filename(usuario.nome.replace(" ", "_")))
    if not os.path.exists(pdf_path):
        raise HTTPException(status_code=500, detail="Falha de renderizacao: PDF nao foi criado.")
    pdf_size = os.path.getsize(pdf_path)
    if pdf_size <= 5 * 1024:
        raise HTTPException(
            status_code=500,
            detail=f"Falha de renderizacao: PDF gerado com tamanho invalido ({pdf_size} bytes).",
        )
    return usuario, html, pdf_path, [exp.model_dump() for exp in usuario.experiencias]


def _enriquecer_experiencias_por_upload(usuario):
    atuais = []
    for exp in (usuario.experiencias or []):
        if hasattr(exp, "model_dump"):
            atuais.append(exp.model_dump())
        elif isinstance(exp, dict):
            atuais.append(exp)

    melhor = atuais
    nome_ref = _norm(getattr(usuario, "nome", ""))
    if not os.path.isdir(UPLOADS_DIR):
        return melhor

    arquivos = [
        os.path.join(UPLOADS_DIR, nome)
        for nome in os.listdir(UPLOADS_DIR)
        if nome.lower().endswith(".pdf")
    ]
    arquivos.sort(key=os.path.getmtime, reverse=True)

    for caminho in arquivos:
        try:
            texto = extrair_texto_pdf(caminho)
            if not texto:
                continue
            texto_norm = _norm(texto)
            if nome_ref and nome_ref not in texto_norm:
                continue
            extraidas = extrair_experiencias_relevantes(texto)
            mescladas = mesclar_experiencias(atuais, extraidas)
            if len(mescladas) > len(melhor):
                melhor = mescladas
        except Exception:
            continue
    return melhor

app = FastAPI(
    title="Gerador de Curriculos com IA",
    description="API para geracao inteligente de curriculos",
    version="1.0.0",
)
BUILD_ID = "2026-02-24-layout-cursos-style-fix-04"
UPLOAD_JOBS = {}

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory="../frontend"), name="static")


@app.get("/")
def home():
    return FileResponse("../frontend/index.html", media_type="text/html")


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return RedirectResponse(url="/static/favicon.svg")


@app.get("/modelos", response_model=List[ModeloCurriculo])
def get_modelos():
    return gerar_modelos()


@app.get("/health")
def health():
    return {"status": "ok", "build": BUILD_ID}


@app.post("/gerar_curriculo")
async def gerar_curriculo(request: Request):
    try:
        loop = asyncio.get_event_loop()
        content_type = (request.headers.get("content-type") or "").lower()

        def processar_json(payload_data: Dict):
            payload = GerarCurriculoRequest.model_validate(payload_data)
            usuario, html, pdf_path, experiencias = _gerar_curriculo_core(payload.usuario, payload.modelo_id)
            return {
                "dados_estruturados": _flatten_usuario(usuario),
                "html": html,
                "pdf_url": f"/download/{os.path.basename(pdf_path)}",
                "experiencias_utilizadas": experiencias,
            }

        def processar_multipart(form_data):
            usuario_raw = {}
            usuario_json = form_data.get("usuario_json")
            if usuario_json:
                try:
                    usuario_raw = json.loads(str(usuario_json))
                except Exception as e:
                    raise HTTPException(status_code=422, detail=f"usuario_json invalido: {e}")

            modelo_id_raw = form_data.get("modelo_id", 1)
            try:
                modelo_id = int(modelo_id_raw or 1)
            except Exception:
                modelo_id = 1

            vaga_pretendida = str(form_data.get("vaga_pretendida", "") or "").strip()
            dados_extraidos_merged = {}
            curriculo_path = ""
            carteira_path = ""

            for field in ["curriculo_antigo", "carteira_trabalho"]:
                arquivo = form_data.get(field)
                if not arquivo:
                    continue
                if not hasattr(arquivo, "filename"):
                    continue
                nome = (arquivo.filename or "").lower()
                if not nome.endswith((".pdf", ".jpg", ".jpeg", ".png")):
                    raise HTTPException(status_code=400, detail="Apenas PDF/JPG/PNG sao permitidos")
                proc = _processar_arquivo_upload(arquivo)
                dados_extraidos_merged = _merge_extracted_data(
                    dados_extraidos_merged, proc.get("dados_extraidos", {})
                )
                if field == "curriculo_antigo":
                    curriculo_path = proc.get("caminho", "")
                if field == "carteira_trabalho":
                    carteira_path = proc.get("caminho", "")

            usuario_raw = _merge_extracted_data(usuario_raw, dados_extraidos_merged)
            usuario_raw["curriculo_antigo"] = curriculo_path or usuario_raw.get("curriculo_antigo")
            usuario_raw["carteira_trabalho"] = carteira_path or usuario_raw.get("carteira_trabalho")
            obrigatorios_extraidos = ["nome", "cidade", "telefone"]
            faltantes = [campo for campo in obrigatorios_extraidos if not str(usuario_raw.get(campo, "")).strip()]
            if faltantes:
                raise HTTPException(
                    status_code=422,
                    detail="Dados obrigatórios não extraídos corretamente do arquivo",
                )

            if vaga_pretendida:
                vagas_atuais = usuario_raw.get("vagas", [])
                if not isinstance(vagas_atuais, list):
                    vagas_atuais = [str(vagas_atuais)]
                usuario_raw["vagas"] = _merge_unique_strings(vagas_atuais, [vaga_pretendida])

            try:
                usuario = Usuario.model_validate(usuario_raw)
            except ValidationError as e:
                raise HTTPException(status_code=422, detail=f"Dados insuficientes apos extracao automatica: {e}")
            usuario, html, pdf_path, experiencias = _gerar_curriculo_core(usuario, modelo_id)
            return {
                "dados_estruturados": _flatten_usuario(usuario),
                "html": html,
                "pdf_url": f"/download/{os.path.basename(pdf_path)}",
                "experiencias_utilizadas": experiencias,
                "dados_extraidos": dados_extraidos_merged,
            }

        if "multipart/form-data" in content_type:
            form = await request.form()
            response = await loop.run_in_executor(None, processar_multipart, form)
        else:
            body = await request.json()
            response = await loop.run_in_executor(None, processar_json, body)
        return response
    except HTTPException as e:
        raise e
    except ValidationError as e:
        raise HTTPException(status_code=422, detail=f"Payload invalido: {e}")
    except Exception as e:
        print("Erro:", e)
        raise HTTPException(status_code=500, detail=f"Erro ao gerar curriculo: {str(e)}")


@app.post("/preview_modelo")
async def preview_modelo(request: GerarCurriculoRequest):
    try:
        loop = asyncio.get_event_loop()

        def processar():
            modelos = gerar_modelos()
            modelo = next((m for m in modelos if m.id == request.modelo_id), None)
            if not modelo:
                raise HTTPException(status_code=404, detail="Modelo nao encontrado")

            request.usuario = normalizar_usuario_geral(request.usuario)

            experiencias_atuais = []
            for exp in (request.usuario.experiencias or []):
                if isinstance(exp, Experiencia):
                    experiencias_atuais.append(exp.model_dump())
                elif hasattr(exp, "model_dump"):
                    experiencias_atuais.append(exp.model_dump())
                elif isinstance(exp, dict):
                    experiencias_atuais.append(exp)

            if experiencias_atuais:
                request.usuario.experiencias = _coercer_experiencias_model(experiencias_atuais)
            else:
                request.usuario.experiencias = _coercer_experiencias_model(
                    _enriquecer_experiencias_por_upload(request.usuario)
                )

            html = gerar_curriculo_html(request.usuario, modelo)
            return html

        html = await loop.run_in_executor(None, processar)
        return {"html": html}
    except HTTPException as e:
        raise e
    except Exception as e:
        print("Erro preview_modelo:", e)
        raise HTTPException(status_code=500, detail=f"Erro ao gerar preview: {str(e)}")


@app.post("/gerar_pdf")
async def gerar_pdf_editado(request: GerarPdfRequest):
    try:
        loop = asyncio.get_event_loop()

        def processar():
            nome = _safe_filename(request.nome_arquivo)
            html = request.html_content or ""
            if not html.strip():
                raise HTTPException(status_code=422, detail="HTML vazio para geracao de PDF.")
            _validar_html_gerado(html)
            pdf_path, engine = gerar_pdf(html, nome)
            if not os.path.exists(pdf_path):
                raise HTTPException(status_code=500, detail="Falha de renderizacao: PDF nao foi criado.")
            pdf_size = os.path.getsize(pdf_path)
            if pdf_size <= 5 * 1024:
                raise HTTPException(
                    status_code=500,
                    detail=f"Falha de renderizacao: PDF gerado com tamanho invalido ({pdf_size} bytes).",
                )
            return pdf_path, engine

        pdf_path, engine = await loop.run_in_executor(None, processar)
        return {"pdf_url": f"/download/{os.path.basename(pdf_path)}", "engine": engine}
    except Exception as e:
        print("Erro gerar_pdf:", e)
        raise HTTPException(status_code=500, detail=f"Erro ao gerar PDF: {str(e)}")


@app.post("/upload_arquivo", response_model=UploadPdfResponse)
async def upload_arquivo(file: UploadFile = File(...)):
    try:
        if not file.filename.lower().endswith((".pdf", ".jpg", ".jpeg", ".png")):
            raise HTTPException(status_code=400, detail="Apenas PDF/JPG/PNG sao permitidos")

        loop = asyncio.get_event_loop()

        def processar():
            caminho = salvar_upload(file, file.filename)
            if file.filename.lower().endswith(".pdf"):
                texto = extrair_texto_pdf(caminho)
            else:
                texto = extrair_texto_imagem(caminho)

            dados_extraidos = sanitizar_dados_extraidos(extrair_dados_curriculo(texto))
            experiencias_fallback = extrair_experiencias_relevantes(texto)
            dados_extraidos["experiencias"] = mesclar_experiencias(
                dados_extraidos.get("experiencias", []), experiencias_fallback
            )

            vagas_sugeridas = sugerir_vagas_baseado_experiencias(dados_extraidos.get("experiencias", []))
            vagas_base = dados_extraidos.get("vagas", []) if isinstance(dados_extraidos.get("vagas", []), list) else []
            vagas_contexto = vagas_base if vagas_base else vagas_sugeridas
            habilidades_sugeridas = sugerir_habilidades_contexto(
                vagas_contexto, dados_extraidos.get("experiencias", [])
            )
            return caminho, dados_extraidos, vagas_sugeridas, habilidades_sugeridas

        caminho, dados_extraidos, vagas_sugeridas, habilidades_sugeridas = await loop.run_in_executor(None, processar)
        return UploadPdfResponse(
            caminho=caminho,
            dados_extraidos=dados_extraidos,
            vagas_sugeridas=vagas_sugeridas,
            habilidades_sugeridas=habilidades_sugeridas,
        )
    except HTTPException:
        raise
    except Exception as e:
        print("Erro upload:", e)
        raise HTTPException(status_code=500, detail=f"Erro no upload/extracao: {str(e)}")


def _processar_upload_caminho(caminho: str, is_pdf: bool):
    if is_pdf:
        texto = extrair_texto_pdf(caminho)
    else:
        texto = extrair_texto_imagem(caminho)

    dados_extraidos = sanitizar_dados_extraidos(extrair_dados_curriculo(texto))
    experiencias_fallback = extrair_experiencias_relevantes(texto)
    dados_extraidos["experiencias"] = mesclar_experiencias(
        dados_extraidos.get("experiencias", []), experiencias_fallback
    )
    vagas_sugeridas = sugerir_vagas_baseado_experiencias(dados_extraidos.get("experiencias", []))
    vagas_base = dados_extraidos.get("vagas", []) if isinstance(dados_extraidos.get("vagas", []), list) else []
    vagas_contexto = vagas_base if vagas_base else vagas_sugeridas
    habilidades_sugeridas = sugerir_habilidades_contexto(
        vagas_contexto, dados_extraidos.get("experiencias", [])
    )
    return UploadPdfResponse(
        caminho=caminho,
        dados_extraidos=dados_extraidos,
        vagas_sugeridas=vagas_sugeridas,
        habilidades_sugeridas=habilidades_sugeridas,
    ).model_dump()


@app.post("/upload_arquivo_async")
async def upload_arquivo_async(file: UploadFile = File(...)):
    try:
        if not file.filename.lower().endswith((".pdf", ".jpg", ".jpeg", ".png")):
            raise HTTPException(status_code=400, detail="Apenas PDF/JPG/PNG sao permitidos")

        caminho = salvar_upload(file, file.filename)
        job_id = str(uuid.uuid4())
        UPLOAD_JOBS[job_id] = {"status": "processing"}
        loop = asyncio.get_event_loop()

        def worker():
            try:
                result = _processar_upload_caminho(caminho, file.filename.lower().endswith(".pdf"))
                UPLOAD_JOBS[job_id] = {"status": "done", "result": result}
            except Exception as e:
                UPLOAD_JOBS[job_id] = {"status": "error", "error": str(e)}

        loop.run_in_executor(None, worker)
        return {"job_id": job_id}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erro ao iniciar upload: {str(e)}")


@app.get("/upload_status/{job_id}")
def upload_status(job_id: str):
    data = UPLOAD_JOBS.get(job_id)
    if not data:
        raise HTTPException(status_code=404, detail="Job nao encontrado")
    return data


@app.get("/download/{filename}")
def download_pdf(filename: str):
    file_path = os.path.join(OUTPUTS_DIR, filename)
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="Arquivo nao encontrado")
    return FileResponse(file_path, media_type="application/pdf", filename=filename)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
