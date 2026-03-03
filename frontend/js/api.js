// js/api.js - Integracao com backend
const API_BASE_URL = window.location.origin;

export class ApiService {
    static normalizeList(value) {
        if (Array.isArray(value)) {
            return value.map(item => String(item).trim()).filter(Boolean);
        }
        if (typeof value === "string") {
            return value.split(",").map(item => item.trim()).filter(Boolean);
        }
        return [];
    }

    static normalizeUsuario(usuario) {
        const experiencias = Array.isArray(usuario.experiencias)
            ? usuario.experiencias
                .map(exp => ({
                    cargo: exp?.cargo || "",
                    empresa: exp?.empresa || "",
                    descricao: exp?.descricao || "",
                    periodo: exp?.periodo || ""
                }))
                .filter(exp => exp.cargo || exp.empresa || exp.descricao || exp.periodo)
            : [];

        return {
            nome: usuario.nome || "",
            cidade: usuario.cidade || "",
            telefone: usuario.telefone || "",
            email: usuario.email || "",
            escolaridade: usuario.escolaridade || "Ensino M\u00e9dio",
            nivel_escolar: usuario.nivel_escolar || usuario.nivelEscolar || "Completo",
            vagas: this.normalizeList(usuario.vagas),
            salario: usuario.salario || "At\u00e9 R$ 2.000",
            habilidades: this.normalizeList(usuario.habilidades),
            cursos_extras: String(usuario.cursos_extras || usuario.cursosExtras || "").trim() || null,
            experiencias,
            atividade_informal: Boolean(usuario.atividade_informal ?? usuario.atividadeInformal),
            descricao_informal: usuario.descricao_informal || usuario.descInformal || null,
            curriculo_antigo: usuario.curriculo_antigo || null,
            carteira_trabalho: usuario.carteira_trabalho || null
        };
    }

    static async fetchModelos() {
        const response = await fetch(`${API_BASE_URL}/modelos`);
        if (!response.ok) throw new Error("Erro ao carregar modelos");
        return await response.json();
    }

    static async uploadArquivo(file) {
        const formData = new FormData();
        formData.append("file", file);
        const start = await fetch(`${API_BASE_URL}/upload_arquivo_async`, {
            method: "POST",
            body: formData
        });
        if (!start.ok) throw new Error("Erro ao iniciar upload");
        const started = await start.json();
        const jobId = started.job_id;
        if (!jobId) throw new Error("Job nao iniciado");

        const timeoutMs = 15 * 60 * 1000;
        const pollMs = 1500;
        const startedAt = Date.now();
        while (Date.now() - startedAt < timeoutMs) {
            await new Promise(resolve => setTimeout(resolve, pollMs));
            const statusResp = await fetch(`${API_BASE_URL}/upload_status/${jobId}`);
            if (!statusResp.ok) throw new Error("Falha ao consultar status do upload");
            const statusData = await statusResp.json();
            if (statusData.status === "done") return statusData.result;
            if (statusData.status === "error") throw new Error(statusData.error || "Erro no processamento do arquivo");
        }
        throw new Error("Tempo limite excedido ao processar arquivo");
    }

    static async gerarCurriculo(usuario, modeloId = 1, arquivos = {}, vagaPretendida = "") {
        const usuarioNormalizado = this.normalizeUsuario(usuario);
        const formData = new FormData();
        formData.append("usuario_json", JSON.stringify(usuarioNormalizado));
        formData.append("modelo_id", String(Number(modeloId) || 1));
        if (vagaPretendida) {
            formData.append("vaga_pretendida", String(vagaPretendida));
        }
        if (arquivos?.curriculoAntigo instanceof File) {
            formData.append("curriculo_antigo", arquivos.curriculoAntigo);
        }
        if (arquivos?.carteiraTrabalho instanceof File) {
            formData.append("carteira_trabalho", arquivos.carteiraTrabalho);
        }

        const response = await fetch(`${API_BASE_URL}/gerar_curriculo`, {
            method: "POST",
            body: formData
        });
        if (!response.ok) {
            let detail = "Erro na geracao";
            try {
                const err = await response.json();
                detail = err?.detail || detail;
            } catch (_) {}
            throw new Error(detail);
        }
        return await response.json();
    }

    static async gerarPreviewModelo(usuario, modeloId = 1) {
        const usuarioNormalizado = this.normalizeUsuario(usuario);
        const response = await fetch(`${API_BASE_URL}/preview_modelo`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                usuario: usuarioNormalizado,
                modelo_id: Number(modeloId) || 1
            })
        });
        if (!response.ok) throw new Error("Erro no preview");
        return await response.json();
    }

    static async gerarPdfHtml(htmlContent, nomeArquivo = "curriculo") {
        const response = await fetch(`${API_BASE_URL}/gerar_pdf`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                html_content: htmlContent,
                nome_arquivo: nomeArquivo
            })
        });
        if (!response.ok) throw new Error("Erro ao gerar PDF");
        return await response.json();
    }

    static downloadPdf(url) {
        window.open(`${API_BASE_URL}${url}`);
    }
}
