// js/main.js - Ponto de entrada da aplicacao
import { AppState } from "./state.js?v=20260302-01";
import { ApiService } from "./api.js?v=20260302-01";
import { UIUtils } from "./ui.js?v=20260302-01";
import { StepManager } from "./steps.js?v=20260302-01";
import { UploadManager } from "./upload.js?v=20260302-01";
import { EditorManager } from "./editor.js?v=20260302-01";
import { PdfManager } from "./pdf.js?v=20260302-01";

class App {
    constructor() {
        this.state = new AppState();
        this.stepManager = new StepManager(this.state, this);
        this.uploadManagerCurriculo = new UploadManager("curriculoAntigo", "upload-drop-zone");
        this.uploadManagerCarteira = new UploadManager("carteiraTrabalho", "upload-drop-zone-ctps");
        this.uploadedFiles = { curriculoAntigo: null, carteiraTrabalho: null };
        this.editor = new EditorManager("editorCurriculo");
        this.init();
    }

    async init() {
        try {
            await this.loadBuildInfo();
            await this.loadModelos();
            this.bindEvents();
            this.fillFormFromState();
            this.stepManager.updateUI();
            this.checkSavedData();
            this.setupAutoSave();
            this.setupBeforeUnload();
        } catch (error) {
            console.error("Erro na inicializacao:", error);
            UIUtils.showToast("Erro ao inicializar aplicacao", "error");
        }
    }

    async loadBuildInfo() {
        try {
            const resp = await fetch("/health");
            const data = await resp.json();
            const el = document.getElementById("buildInfo");
            if (el) el.textContent = `Build: ${data.build || "desconhecido"}`;
        } catch (_) {
            const el = document.getElementById("buildInfo");
            if (el) el.textContent = "Build: backend offline";
        }
    }

    async loadModelos() {
        try {
            this.state.modelos = await ApiService.fetchModelos();
        } catch (error) {
            UIUtils.showToast("Erro ao carregar modelos", "error");
        }
    }

    bindEvents() {
        const zerarBtn = document.getElementById("comecarZero");
        if (zerarBtn) {
            zerarBtn.addEventListener("click", () => {
                this.state.zeroMode = true;
                this.state.usuario.curriculo_antigo = null;
                this.state.usuario.carteira_trabalho = null;
                this.state.saveToStorage();
                this.stepManager.nextStep();
            });
        }

        const vagasTextarea = document.getElementById("vagasPretendidas");
        if (vagasTextarea) vagasTextarea.addEventListener("input", () => this.updateVagas());
        const salarioSelect = document.getElementById("salario");
        if (salarioSelect) salarioSelect.addEventListener("change", () => this.updateSalario());

        const nomeInput = document.getElementById("nome");
        if (nomeInput) nomeInput.addEventListener("input", () => this.updateNome());
        const cidadeInput = document.getElementById("cidade");
        if (cidadeInput) cidadeInput.addEventListener("input", () => this.updateCidade());
        const telefoneInput = document.getElementById("telefone");
        if (telefoneInput) telefoneInput.addEventListener("input", () => this.updateTelefone());
        const emailInput = document.getElementById("email");
        if (emailInput) emailInput.addEventListener("input", () => this.updateEmail());
        const escolaridadeSelect = document.getElementById("escolaridade");
        if (escolaridadeSelect) escolaridadeSelect.addEventListener("change", () => this.updateEscolaridade());
        const nivelEscolarSelect = document.getElementById("nivelEscolar");
        if (nivelEscolarSelect) nivelEscolarSelect.addEventListener("change", () => this.updateNivelEscolar());

        const sugerirSkillsBtn = document.getElementById("sugerirSkills");
        if (sugerirSkillsBtn) sugerirSkillsBtn.addEventListener("click", () => this.suggestSkills());
        const habilidadesInput = document.getElementById("habilidades");
        if (habilidadesInput) habilidadesInput.addEventListener("input", () => this.updateHabilidades());

        const gerarPreliminarBtn = document.getElementById("gerarPreliminar");
        if (gerarPreliminarBtn) gerarPreliminarBtn.addEventListener("click", () => this.generateCurriculum());

        this.renderModelos();

        const baixarPdfBtn = document.getElementById("baixarPdf");
        const enviarWhatsappBtn = document.getElementById("enviarWhatsapp");
        const copiarTextoBtn = document.getElementById("copiarTexto");
        if (baixarPdfBtn) baixarPdfBtn.addEventListener("click", () => this.downloadPdf());
        if (enviarWhatsappBtn) enviarWhatsappBtn.addEventListener("click", () => this.shareWhatsApp());
        if (copiarTextoBtn) copiarTextoBtn.addEventListener("click", () => this.copyText());

        document.querySelectorAll("input, select, textarea").forEach(field => {
            field.addEventListener("blur", () => UIUtils.validateField(field));
            field.addEventListener("input", () => this.updateUsuarioFromForm());
        });

        const semEmailCheckbox = document.getElementById("semEmail");
        if (semEmailCheckbox) {
            semEmailCheckbox.addEventListener("change", e => {
                const emailField = document.getElementById("email");
                if (!emailField) return;
                emailField.disabled = e.target.checked;
                if (e.target.checked) {
                    emailField.value = "";
                    this.state.usuario.email = "";
                    this.state.saveToStorage();
                }
            });
        }
    }

    mergeUniqueList(...listas) {
        const seen = new Set();
        const out = [];
        (listas || []).forEach(lista => {
            (Array.isArray(lista) ? lista : []).forEach(item => {
                const value = this.normalizePtText(String(item || "").trim());
                const key = value.toLowerCase();
                if (!value || seen.has(key)) return;
                seen.add(key);
                out.push(value);
            });
        });
        return out;
    }

    mergeExtractedData(base = {}, extra = {}) {
        const merged = { ...base };
        const scalarFields = ["nome", "cidade", "telefone", "email", "escolaridade", "nivelEscolar", "nivel_escolar"];
        scalarFields.forEach(field => {
            if (!merged[field] && extra[field]) merged[field] = extra[field];
        });
        merged.vagas = this.mergeUniqueList(merged.vagas, extra.vagas);
        merged.habilidades = this.mergeUniqueList(merged.habilidades, extra.habilidades);
        const expBase = Array.isArray(merged.experiencias) ? merged.experiencias : [];
        const expExtra = Array.isArray(extra.experiencias) ? extra.experiencias : [];
        merged.experiencias = [...expBase, ...expExtra].filter(exp => exp && (exp.cargo || exp.empresa || exp.periodo || exp.descricao));
        if (extra.cursosExtras || extra.cursos_extras) {
            merged.cursosExtras = extra.cursosExtras || extra.cursos_extras;
        }
        return merged;
    }

    async startAutomaticExtraction() {
        const fileCurriculo = this.uploadManagerCurriculo?.getSelectedFile?.() || null;
        const fileCarteira = this.uploadManagerCarteira?.getSelectedFile?.() || null;
        if (!fileCurriculo && !fileCarteira && !this.state.zeroMode) {
            UIUtils.showToast("Envie pelo menos um arquivo para extracao automatica", "error");
            return;
        }
        this.stepManager.goToStep(2);
        await this.processUploads(fileCurriculo, fileCarteira);
    }

    async processUploads(fileCurriculo, fileCarteira) {
        try {
            this.state.zeroMode = false;
            let mergedData = {};
            let suggestedSkills = [];

            if (fileCurriculo) {
                this.uploadedFiles.curriculoAntigo = fileCurriculo;
                const dataCurriculo = await this.uploadManagerCurriculo.uploadFile(fileCurriculo);
                if (dataCurriculo?.dados_extraidos) {
                    mergedData = this.mergeExtractedData(mergedData, this.normalizeExtractedData(dataCurriculo.dados_extraidos));
                    mergedData.curriculo_antigo = dataCurriculo.caminho || "";
                }
                suggestedSkills = this.mergeUniqueList(suggestedSkills, dataCurriculo?.habilidades_sugeridas || []);
            }

            if (fileCarteira) {
                this.uploadedFiles.carteiraTrabalho = fileCarteira;
                const dataCarteira = await this.uploadManagerCarteira.uploadFile(fileCarteira);
                if (dataCarteira?.dados_extraidos) {
                    mergedData = this.mergeExtractedData(mergedData, this.normalizeExtractedData(dataCarteira.dados_extraidos));
                    mergedData.carteira_trabalho = dataCarteira.caminho || "";
                }
                suggestedSkills = this.mergeUniqueList(suggestedSkills, dataCarteira?.habilidades_sugeridas || []);
            }

            this.state.usuario = {
                ...this.state.usuario,
                ...mergedData,
                vagas: Array.isArray(mergedData.vagas) ? mergedData.vagas : this.state.usuario.vagas
            };
            this.state.uploadSuggestedSkills = suggestedSkills;
            this.state.saveToStorage();
            this.fillFormFromState();
            this.stepManager.goToStep(3);
        } catch (error) {
            console.error("Erro ao processar uploads:", error);
            UIUtils.showToast("Falha na extracao automatica dos arquivos", "error");
            this.stepManager.goToStep(1);
        }
    }

    updateVagas() {
        const vagasTextarea = document.getElementById("vagasPretendidas");
        const vagas = (vagasTextarea?.value || "")
            .split(",")
            .map(v => this.normalizePtText(v.trim()))
            .filter(Boolean);
        this.state.usuario.vagas = vagas;
        this.state.saveToStorage();
        this.stepManager.updateUI();
    }

    updateSalario() {
        const salarioSelect = document.getElementById("salario");
        this.state.usuario.salario = salarioSelect?.value || "";
        this.state.saveToStorage();
        this.stepManager.updateUI();
    }

    updateNome() {
        const nomeInput = document.getElementById("nome");
        this.state.usuario.nome = nomeInput?.value || "";
        this.state.saveToStorage();
        this.stepManager.updateUI();
    }

    updateCidade() {
        const cidadeInput = document.getElementById("cidade");
        this.state.usuario.cidade = cidadeInput?.value || "";
        this.state.saveToStorage();
        this.stepManager.updateUI();
    }

    updateTelefone() {
        const telefoneInput = document.getElementById("telefone");
        this.state.usuario.telefone = telefoneInput?.value || "";
        this.state.saveToStorage();
        this.stepManager.updateUI();
    }

    updateEmail() {
        const emailInput = document.getElementById("email");
        this.state.usuario.email = emailInput?.value || "";
        this.state.saveToStorage();
    }

    updateEscolaridade() {
        const escolaridadeSelect = document.getElementById("escolaridade");
        this.state.usuario.escolaridade = escolaridadeSelect?.value || "";
        this.state.saveToStorage();
    }

    updateNivelEscolar() {
        const nivelEscolarSelect = document.getElementById("nivelEscolar");
        this.state.usuario.nivelEscolar = nivelEscolarSelect?.value || "";
        this.state.saveToStorage();
    }

    updateHabilidades() {
        const habilidadesInput = document.getElementById("habilidades");
        const habilidades = (habilidadesInput?.value || "")
            .split(",")
            .map(v => this.normalizePtText(v.trim()))
            .filter(Boolean);
        this.state.usuario.habilidades = habilidades;
        this.state.saveToStorage();
    }

    normalizePtText(text) {
        let t = String(text || "");
        const fixes = [
            [/\bPerido\b/gi, "Per\u00edodo"],
            [/\bPeriodo\b/gi, "Per\u00edodo"],
            [/\bCurriculo\b/gi, "Curr\u00edculo"],
            [/\bcurriculo\b/gi, "curr\u00edculo"],
            [/\bexperiencias\b/gi, "experi\u00eancias"],
            [/\bnegociacao\b/gi, "negocia\u00e7\u00e3o"],
            [/\banalise\b/gi, "an\u00e1lise"],
            [/\blogistica\b/gi, "log\u00edstica"],
            [/\borganizacao\b/gi, "organiza\u00e7\u00e3o"],
            [/\batuacao\b/gi, "atua\u00e7\u00e3o"],
            [/\btecnico\b/gi, "t\u00e9cnico"],
            [/\btecnicos\b/gi, "t\u00e9cnicos"]
        ];
        fixes.forEach(([re, rep]) => {
            t = t.replace(re, rep);
        });
        t = t.replace(/\s{2,}/g, " ").trim();
        return t;
    }

    saveExtractedData() {
        const extractedData = this.state.extractedData;
        if (!extractedData) {
            UIUtils.showToast("Nenhum dado extraido para salvar", "error");
            return;
        }
        Object.keys(extractedData).forEach(key => {
            const field = document.getElementById(key);
            if (field) field.value = extractedData[key];
        });
        this.updateUsuarioFromForm();
        UIUtils.showToast("Dados extraidos salvos com sucesso!", "success");
        this.stepManager.nextStep();
    }

    suggestSkills() {
        const vagas = Array.isArray(this.state.usuario.vagas) ? this.state.usuario.vagas : [];
        const experiencias = Array.isArray(this.state.usuario.experiencias) ? this.state.usuario.experiencias : [];
        if (vagas.length === 0 && experiencias.length === 0) {
            UIUtils.showToast("Informe vaga pretendida ou experiencias para sugerir habilidades", "warning");
            return;
        }

        const normalize = (txt) => (txt || "").toLowerCase();
        const textBase = normalize(
            vagas.length > 0
                ? vagas.join(" ")
                : [
                    ...vagas,
                    ...experiencias.map(exp => exp?.cargo || ""),
                    ...experiencias.map(exp => exp?.descricao || "")
                ].join(" ")
        );

        const keywordMap = {
            "python": ["Python", "APIs REST", "SQL"],
            "dados": ["Excel", "Power BI", "Analise de Dados"],
            "vendas": ["Negociacao", "Atendimento ao Cliente", "Metas Comerciais"],
            "atendimento": ["Atendimento ao Cliente", "Comunicacao", "Resolucao de Problemas"],
            "comprador": ["Negociacao com Fornecedores", "Compras", "Analise de Custos"],
            "logistica": ["Controle de Estoque", "Organizacao", "Logistica"],
            "compras": ["Compras", "Negociacao com Fornecedores", "Planejamento", "Analise de Custos"],
            "pcp": ["Planejamento de Materiais", "Controle de Producao", "Analise de Estoque"],
            "suprimentos": ["Compras", "Gestao de Suprimentos", "Negociacao com Fornecedores"],
            "administrativo": ["Pacote Office", "Organizacao", "Rotinas Administrativas"],
            "financeiro": ["Contas a Pagar", "Contas a Receber", "Conferencia de Documentos"],
            "rh": ["Recrutamento", "Triagem de Curriculos", "Rotinas de RH"],
            "marketing": ["Marketing Digital", "Redes Sociais", "Copywriting"],
            "suporte": ["Suporte Tecnico", "Informatica", "Resolucao de Incidentes"]
        };

        const suggestedSkills = [];
        const seen = new Set();
        const addSkill = (skill) => {
            const key = skill.toLowerCase();
            if (!seen.has(key)) {
                seen.add(key);
                suggestedSkills.push(skill);
            }
        };

        if (Array.isArray(this.state.uploadSuggestedSkills)) {
            this.state.uploadSuggestedSkills.forEach(addSkill);
        }

        Object.entries(keywordMap).forEach(([key, skills]) => {
            if (textBase.includes(key)) {
                skills.forEach(addSkill);
            }
        });

        if (suggestedSkills.length === 0) {
            ["Comunicacao", "Trabalho em equipe", "Organizacao", "Resolucao de problemas"].forEach(addSkill);
        }

        this.state.usuario.habilidades = suggestedSkills;
        const habilidadesEl = document.getElementById("habilidades");
        if (habilidadesEl) habilidadesEl.value = suggestedSkills.join(", ");
        this.state.saveToStorage();
        UIUtils.showToast("Habilidades sugeridas adicionadas!", "success");
    }

    async renderModelos() {
        const modelosContainer = document.getElementById("modelosContainer");
        if (!modelosContainer) return;
        this.updateUsuarioFromForm();
        const htmlEditor = this.editor?.getContent?.();
        if (htmlEditor && htmlEditor.trim()) {
            this.state.generatedCurriculum = htmlEditor;
            this.state.curriculoHtml = htmlEditor;
        }

        const lista = Array.isArray(this.state.modelos) && this.state.modelos.length
            ? this.state.modelos
            : [
                { id: 1, nome: "Classico", descricao: "Layout tradicional e profissional" },
                { id: 2, nome: "Moderno", descricao: "Visual moderno com destaque para secoes" },
                { id: 3, nome: "Minimalista", descricao: "Layout limpo e objetivo" },
                { id: 4, nome: "Executivo", descricao: "Visual corporativo" },
                { id: 5, nome: "Criativo", descricao: "Layout com mais destaque visual" }
            ];

        modelosContainer.innerHTML = '<div class="loading">Gerando pre-visualizacoes...</div>';
        const previews = await this.buildModelPreviewMap(lista);
        const selecionado = Number(this.state.selectedModelo || this.state.usuario.modeloId || 1);
        modelosContainer.innerHTML = `
            <div class="modelo-grid">
                ${lista.map(modelo => `
                    <label class="modelo ${Number(modelo.id) === selecionado ? "selected" : ""}" data-id="${modelo.id}">
                        <input type="radio" name="modeloCurriculo" value="${modelo.id}" ${Number(modelo.id) === selecionado ? "checked" : ""} />
                        <div class="modelo-header">
                            <h4>${modelo.nome}</h4>
                            <span class="modelo-tag">Modelo ${modelo.id}</span>
                        </div>
                        <p class="modelo-descricao">${modelo.descricao || ""}</p>
                        <div class="modelo-preview modelo-preview-${modelo.id}">
                            <iframe class="modelo-preview-frame" title="Preview ${modelo.nome}" srcdoc="${this.escapeHtmlAttr(previews.get(Number(modelo.id)) || "<div style='padding:16px;font-family:Arial;'>Sem preview</div>")}"></iframe>
                        </div>
                    </label>
                `).join("")}
            </div>
            <p class="modelo-hint">Selecione um modelo para usar no PDF e no texto final da etapa 9.</p>
        `;

        modelosContainer.querySelectorAll('input[name="modeloCurriculo"]').forEach(input => {
            input.addEventListener("change", e => {
                const modeloId = Number(e.target.value || 1);
                this.state.selectedModelo = modeloId;
                this.state.usuario.modeloId = modeloId;
                this.state.saveToStorage();
                modelosContainer.querySelectorAll(".modelo").forEach(card => card.classList.remove("selected"));
                const card = e.target.closest(".modelo");
                if (card) card.classList.add("selected");
                UIUtils.showToast("Modelo selecionado com sucesso", "success");
            });
        });
    }

    async buildModelPreviewMap(modelos) {
        const map = new Map();
        const baseHtml = this.getCurrentCurriculumHtml() || this.buildCurriculumFromState();
        await Promise.all((modelos || []).map(async modelo => {
            const id = Number(modelo.id) || 1;
            try {
                const preview = await ApiService.gerarPreviewModelo(this.state.usuario, id);
                if (preview?.html && String(preview.html).trim()) {
                    map.set(id, preview.html);
                    return;
                }
            } catch (_) {}
            map.set(id, this.applyModelStyleToHtml(baseHtml, id));
        }));
        return map;
    }

    getModelCssById(modeloId) {
        const cssMap = {
            1: `
                body { font-family: Georgia, "Times New Roman", serif; color:#1f2937; margin:0; background:#ffffff; }
                .cv-wrap { max-width:820px; margin:16px auto; padding:26px; border:1px solid #d8dde8; }
                .cv-wrap h1 { text-align:center; margin:0 0 8px; border-bottom:2px solid #1f2937; padding-bottom:8px; font-size:28px; letter-spacing:.3px; }
                .cv-wrap .cv-contact { margin:0 0 10px; display:flex; flex-wrap:wrap; gap:6px 12px; justify-content:center; }
                .cv-wrap .cv-contact span { overflow-wrap:anywhere; }
                .cv-wrap h2 { text-transform:uppercase; font-size:15px; border-bottom:1px solid #94a3b8; padding-bottom:4px; margin-top:14px; }
                .cv-wrap h3 { font-size:14px; margin:10px 0 4px; }
                .cv-wrap p, .cv-wrap li { font-size:14px; line-height:1.5; }
            `,
            2: `
                body { font-family: "Trebuchet MS", Arial, sans-serif; color:#0f172a; margin:0; background:#eef4ff; }
                .cv-wrap { max-width:860px; margin:0 auto; padding:0; background:#fff; border:1px solid #dbe6ff; }
                .cv-wrap h1 { margin:0; font-size:30px; color:#ffffff; background:linear-gradient(120deg,#1d4ed8,#2563eb); padding:18px 20px; }
                .cv-wrap .cv-contact { margin:10px 16px 12px; display:flex; flex-wrap:wrap; gap:6px 12px; }
                .cv-wrap .cv-contact span { overflow-wrap:anywhere; }
                .cv-wrap h2 { color:#1d4ed8; margin:14px 16px 8px; font-size:16px; text-transform:none; }
                .cv-wrap h3, .cv-wrap p, .cv-wrap ul { margin-left:16px; margin-right:16px; }
                .cv-wrap h3 { border-left:3px solid #60a5fa; padding-left:8px; }
                .cv-wrap p, .cv-wrap li { font-size:14px; line-height:1.45; }
            `,
            3: `
                body { font-family: Arial, sans-serif; color:#111827; margin:0; background:#ffffff; }
                .cv-wrap { max-width:780px; margin:22px auto; padding:12px 4px; }
                .cv-wrap h1 { margin:0 0 14px; font-size:26px; text-align:left; font-weight:700; }
                .cv-wrap .cv-contact { margin:0 0 10px; display:flex; flex-wrap:wrap; gap:6px 12px; }
                .cv-wrap .cv-contact span { overflow-wrap:anywhere; }
                .cv-wrap h2 { margin:18px 0 6px; font-size:14px; letter-spacing:1px; text-transform:uppercase; color:#6b7280; }
                .cv-wrap h3 { font-size:14px; margin:10px 0 3px; }
                .cv-wrap p, .cv-wrap li { font-size:13px; line-height:1.6; color:#374151; }
            `,
            4: `
                body { font-family: "Times New Roman", serif; color:#111; margin:0; background:#f7f7f7; }
                .cv-wrap { max-width:800px; margin:16px auto; padding:22px 24px; border:2px solid #111; background:#fff; }
                .cv-wrap h1 { text-align:center; font-size:31px; margin:0 0 12px; text-transform:uppercase; letter-spacing:1px; }
                .cv-wrap .cv-contact { margin:0 0 10px; display:flex; flex-wrap:wrap; gap:6px 12px; justify-content:center; }
                .cv-wrap .cv-contact span { overflow-wrap:anywhere; }
                .cv-wrap h2 { border-top:1px solid #111; border-bottom:1px solid #111; padding:4px 0; margin-top:16px; font-size:15px; text-align:center; text-transform:uppercase; }
                .cv-wrap h3 { font-size:14px; margin:10px 0 4px; }
                .cv-wrap p, .cv-wrap li { font-size:14px; line-height:1.5; }
            `,
            5: `
                body { font-family: Helvetica, Arial, sans-serif; color:#1f2937; margin:0; background:linear-gradient(130deg,#0f172a,#1e293b); }
                .cv-wrap { max-width:820px; margin:16px auto; padding:20px; background:#ffffff; border-radius:14px; box-shadow:0 10px 24px rgba(0,0,0,.22); }
                .cv-wrap h1 { color:#0ea5e9; margin:0 0 8px; font-size:30px; text-transform:none; }
                .cv-wrap .cv-contact { margin:0 0 10px; display:flex; flex-wrap:wrap; gap:6px 12px; }
                .cv-wrap .cv-contact span { overflow-wrap:anywhere; }
                .cv-wrap h2 { color:#0ea5e9; margin:14px 0 8px; font-size:16px; position:relative; }
                .cv-wrap h2::after { content:""; display:block; height:2px; width:52px; background:#0ea5e9; margin-top:4px; }
                .cv-wrap h3 { font-size:14px; margin:10px 0 4px; color:#0f172a; }
                .cv-wrap p, .cv-wrap li { font-size:14px; line-height:1.45; }
            `
        };
        return cssMap[modeloId] || cssMap[1];
    }

    getBodyInnerHtml(html) {
        const raw = String(html || "").trim();
        if (!raw) return "";
        const parser = new DOMParser();
        const doc = parser.parseFromString(raw, "text/html");
        doc.querySelectorAll("style,link").forEach(el => el.remove());
        return (doc.body?.innerHTML || raw).trim();
    }

    normalizeContentForModel(html) {
        const parser = new DOMParser();
        const doc = parser.parseFromString(`<div id="root">${this.getBodyInnerHtml(html)}</div>`, "text/html");
        const root = doc.getElementById("root");
        if (!root) return this.getBodyInnerHtml(html);

        root.querySelectorAll("*").forEach(el => {
            el.removeAttribute("style");
            el.removeAttribute("class");
            el.removeAttribute("id");
        });

        return root.innerHTML.trim();
    }

    applyModelStyleToHtml(html, modeloId) {
        const bodyHtml = this.normalizeContentForModel(html);
        return `<!doctype html><html><head><meta charset="utf-8"><style>${this.getModelCssById(modeloId)}</style></head><body data-model-id="${Number(modeloId) || 1}"><div class="cv-wrap model-${Number(modeloId) || 1}">${bodyHtml}</div></body></html>`;
    }

    escapeHtmlAttr(value) {
        return String(value || "")
            .replaceAll("&", "&amp;")
            .replaceAll('"', "&quot;")
            .replaceAll("<", "&lt;")
            .replaceAll(">", "&gt;");
    }

    getCurrentCurriculumHtml() {
        const htmlEditor = this.editor?.getContent?.() || "";
        if (htmlEditor.trim()) return htmlEditor;
        return this.state.generatedCurriculum || this.state.curriculoHtml || "";
    }

    async buildHtmlFromSelectedModelo(modeloId, htmlFallback) {
        try {
            const preview = await ApiService.gerarPreviewModelo(this.state.usuario, Number(modeloId) || 1);
            if (preview?.html && String(preview.html).trim()) {
                return preview.html;
            }
        } catch (_) {}
        return this.applyModelStyleToHtml(htmlFallback || this.buildCurriculumFromState(), modeloId);
    }

    extractReadableText(html) {
        const temp = document.createElement("div");
        temp.innerHTML = html || "";
        const lines = [];
        temp.querySelectorAll("h1,h2,h3,p,li").forEach(el => {
            const txt = (el.textContent || "").replace(/\s+/g, " ").trim();
            if (!txt) return;
            if (el.tagName.toLowerCase() === "li") {
                lines.push(`- ${txt}`);
            } else {
                lines.push(txt);
            }
            if (el.tagName.toLowerCase() === "h1" || el.tagName.toLowerCase() === "h2") {
                lines.push("");
            }
        });
        return lines.join("\n").replace(/\n{3,}/g, "\n\n").trim();
    }

    updateUsuarioFromForm() {
        const vagasRaw = document.getElementById("vagasPretendidas")?.value || "";
        const habilidadesRaw = document.getElementById("habilidades")?.value || "";
        const cursosExtrasEl = document.getElementById("cursosExtras");
        const cursosExtrasRaw = cursosExtrasEl ? cursosExtrasEl.value : (this.state.usuario.cursosExtras || "");
        this.state.usuario = {
            ...this.state.usuario,
            nome: this.normalizePtText(document.getElementById("nome")?.value || this.state.usuario.nome || ""),
            cidade: this.normalizePtText(document.getElementById("cidade")?.value || this.state.usuario.cidade || ""),
            telefone: document.getElementById("telefone")?.value || this.state.usuario.telefone || "",
            email: document.getElementById("email")?.value || "",
            escolaridade: document.getElementById("escolaridade")?.value || this.state.usuario.escolaridade || "",
            nivelEscolar: document.getElementById("nivelEscolar")?.value || this.state.usuario.nivelEscolar || "",
            salario: document.getElementById("salario")?.value || this.state.usuario.salario || "",
            vagas: vagasRaw.split(",").map(v => this.normalizePtText(v.trim())).filter(Boolean),
            habilidades: habilidadesRaw.split(",").map(v => this.normalizePtText(v.trim())).filter(Boolean),
            cursosExtras: this.normalizePtText(cursosExtrasRaw)
        };
        this.state.saveToStorage();
    }

    normalizeExtractedData(rawData = {}) {
        const habilidades = Array.isArray(rawData.habilidades)
            ? rawData.habilidades
            : String(rawData.habilidades || "").split(",").map(v => v.trim()).filter(Boolean);
        const vagas = Array.isArray(rawData.vagas)
            ? rawData.vagas
            : String(rawData.vagas || "").split(",").map(v => v.trim()).filter(Boolean);

        return {
            nome: rawData.nome || "",
            cidade: rawData.cidade || "",
            telefone: rawData.telefone || "",
            email: rawData.email || "",
            escolaridade: rawData.escolaridade || "",
            nivelEscolar: rawData.nivel_escolar || rawData.nivelEscolar || "",
            habilidades,
            vagas,
            cursosExtras: rawData.cursos_extras || rawData.cursosExtras || "",
            experiencias: Array.isArray(rawData.experiencias) ? rawData.experiencias : this.state.usuario.experiencias
        };
    }

    fillFormFromState() {
        const u = this.state.usuario || {};
        const setValue = (id, value) => {
            const el = document.getElementById(id);
            if (el && value !== undefined && value !== null && String(value).trim() !== "") {
                el.value = value;
            }
        };

        setValue("nome", u.nome);
        setValue("cidade", u.cidade);
        setValue("telefone", u.telefone);
        setValue("email", u.email);
        setValue("escolaridade", u.escolaridade);
        setValue("nivelEscolar", u.nivelEscolar || u.nivel_escolar);
        setValue("salario", u.salario);
        setValue("vagasPretendidas", Array.isArray(u.vagas) ? u.vagas.join(", ") : u.vagas);
        setValue("habilidades", Array.isArray(u.habilidades) ? u.habilidades.join(", ") : u.habilidades);
        setValue("cursosExtras", u.cursosExtras || u.cursos_extras);
    }

    validateStep(stepNumber) {
        const requiredFields = {
            1: [],
            2: [],
            3: ["vagasPretendidas", "salario"],
            4: ["nome", "telefone", "cidade"],
            5: ["habilidades"],
            6: [],
            7: [],
            8: [],
            9: []
        };
        const fieldsToCheck = requiredFields[stepNumber] || [];
        for (const fieldId of fieldsToCheck) {
            const field = document.getElementById(fieldId);
            if (!field || !field.value.trim()) return false;
        }
        return true;
    }

    generateCurriculum() {
        if (!this.validateStep(5)) {
            UIUtils.showToast("Preencha todos os campos obrigatorios", "error");
            return;
        }

        this.updateUsuarioFromForm();
        UIUtils.showLoader(true);

        const vagaPretendida = Array.isArray(this.state.usuario?.vagas) ? this.state.usuario.vagas.join(", ") : "";
        ApiService.gerarCurriculo(
            this.state.usuario,
            this.state.selectedModelo || this.state.usuario.modeloId || 1,
            this.uploadedFiles,
            vagaPretendida
        )
            .then(result => {
                if (result?.dados_estruturados) {
                    this.state.usuario = {
                        ...this.state.usuario,
                        ...this.normalizeExtractedData(result.dados_estruturados)
                    };
                }
                if (Array.isArray(result.experiencias_utilizadas) && result.experiencias_utilizadas.length > 0) {
                    this.state.usuario.experiencias = result.experiencias_utilizadas;
                }
                const htmlApi = result.html || "";
                this.state.generatedCurriculum = this.ensureAllExperiencesInHtml(htmlApi);
                this.state.curriculoHtml = this.state.generatedCurriculum;
                this.state.pdfUrl = result.pdf_url || "";
                this.renderGeneratedCurriculum();
                this.editor.setContent(this.state.generatedCurriculum);
                this.state.saveToStorage();
                UIUtils.showLoader(false);
                UIUtils.showToast("Curriculo gerado com sucesso!", "success");
                this.stepManager.nextStep();
            })
            .catch(error => {
                console.error("Erro ao gerar curriculo:", error);
                UIUtils.showLoader(false);
                UIUtils.showToast("Erro ao gerar curriculo", "error");
            });
    }

    escapeHtml(value) {
        return String(value || "")
            .replaceAll("&", "&amp;")
            .replaceAll("<", "&lt;")
            .replaceAll(">", "&gt;")
            .replaceAll('"', "&quot;")
            .replaceAll("'", "&#39;");
    }

    buildCurriculumFromState() {
        const u = this.state.usuario || {};
        const nome = this.escapeHtml(u.nome || "");
        const cidade = this.escapeHtml(u.cidade || "");
        const telefone = this.escapeHtml(u.telefone || "");
        const email = this.escapeHtml(u.email || "");
        const escolaridade = this.escapeHtml(u.escolaridade || "");
        const nivelEscolar = this.escapeHtml(u.nivelEscolar || u.nivel_escolar || "");
        const vagas = Array.isArray(u.vagas) ? u.vagas.filter(Boolean) : [];
        const habilidades = Array.isArray(u.habilidades) ? u.habilidades.filter(Boolean) : [];
        const cursosExtras = this.escapeHtml((u.cursosExtras || u.cursos_extras || "").trim());
        const cursosExtrasItens = (u.cursosExtras || u.cursos_extras || "")
            .split(/[,;\n]+/)
            .map(item => this.normalizePtText(item.trim()))
            .filter(Boolean);
        const experiencias = Array.isArray(u.experiencias)
            ? u.experiencias.filter(exp => exp && (exp.cargo || exp.empresa || exp.periodo || exp.descricao))
            : [];

        const expHtml = experiencias.length
            ? experiencias.map(exp => {
                const cargo = this.escapeHtml(exp.cargo || "");
                const empresa = this.escapeHtml(exp.empresa || "");
                const periodo = this.escapeHtml(exp.periodo || "");
                const descricao = this.escapeHtml(exp.descricao || "");
                const titulo = empresa ? `${cargo} - ${empresa}` : cargo;
                return `<div><h3>${titulo}</h3>${periodo ? `<p><strong>Per\u00edodo:</strong> ${periodo}</p>` : ""}${descricao ? `<p>${descricao}</p>` : ""}</div>`;
            }).join("")
            : "";

        const habHtml = habilidades.length
            ? habilidades.map(h => `<li>${this.escapeHtml(h)}</li>`).join("")
            : "";
        const cursosHtml = cursosExtrasItens.length
            ? cursosExtrasItens.map(c => `<li>${this.escapeHtml(c)}</li>`).join("")
            : "";

        const objetivo = vagas.length ? this.escapeHtml(vagas.join(", ")) : "";
        return `
            <div style="font-family: Arial, sans-serif; max-width: 820px; margin: 0 auto; padding: 24px; color:#1f2937;">
                <h1 style="margin-bottom: 6px;">${nome}</h1>
                <p class="cv-contact" style="margin: 0 0 10px 0; display: flex; flex-wrap: wrap; gap: 6px 12px;">
                    <span>${cidade}</span>
                    <span>${telefone}</span>
                    <span>${email}</span>
                </p>
                ${objetivo ? `<p style="margin: 0 0 20px 0;"><strong>Objetivo:</strong> ${objetivo}</p>` : ""}
                ${(escolaridade || nivelEscolar) ? `<h2 style="margin-top: 18px;">Escolaridade</h2><p>${escolaridade}${escolaridade && nivelEscolar ? " - " : ""}${nivelEscolar}</p>` : ""}
                ${expHtml ? `<h2 style="margin-top: 18px;">Experiencias Profissionais</h2>${expHtml}` : ""}
                ${habHtml ? `<h2 style="margin-top: 18px;">Habilidades</h2><ul>${habHtml}</ul>` : ""}
                ${cursosExtras ? `<h2 style="margin-top: 18px;">Cursos ou experiencias nao registradas</h2><ul>${cursosHtml || `<li>${cursosExtras}</li>`}</ul>` : ""}
            </div>
        `;
    }

    ensureAllExperiencesInHtml(html) {
        const experiencias = Array.isArray(this.state.usuario?.experiencias)
            ? this.state.usuario.experiencias.filter(exp => exp && (exp.cargo || exp.empresa || exp.periodo || exp.descricao))
            : [];
        if (experiencias.length === 0) return html || "";

        const renderedCount = (html || "").match(/<h3>/g)?.length || 0;
        if (renderedCount >= experiencias.length) return html || "";

        return this.buildCurriculumFromState();
    }

    prepareEditorStep() {
        const html = this.ensureAllExperiencesInHtml(this.state.generatedCurriculum || "");
        this.state.generatedCurriculum = html || this.buildCurriculumFromState();
        this.state.curriculoHtml = this.state.generatedCurriculum;
        const experiencias = Array.isArray(this.state.usuario?.experiencias)
            ? this.state.usuario.experiencias.filter(exp => exp && (exp.cargo || exp.empresa || exp.periodo || exp.descricao))
            : [];
        const contador = document.getElementById("experienciasContador");
        if (contador) {
            contador.textContent = `Experiencias carregadas: ${experiencias.length}`;
        }
        this.renderGeneratedCurriculum();
        this.editor.setContent(this.state.generatedCurriculum);
        this.state.saveToStorage();
    }

    renderGeneratedCurriculum() {
        const container = document.getElementById("curriculoPreliminar");
        if (!container || !this.state.generatedCurriculum) return;
        container.innerHTML = `
            <div class="curriculum-preview">
                <h3>Curriculo Gerado</h3>
                <div class="curriculum-content">${this.state.generatedCurriculum}</div>
            </div>
        `;
    }

    async downloadPdf() {
        this.updateUsuarioFromForm();
        const modeloSelecionado = Number(this.state.selectedModelo || this.state.usuario.modeloId || 1);
        const htmlAtual = this.getCurrentCurriculumHtml();
        if (!htmlAtual) {
            UIUtils.showToast("Gere o curriculo primeiro", "warning");
            return;
        }
        try {
            UIUtils.showLoader(true);
            const nomeBase = `${(this.state.usuario?.nome || "curriculo").replace(/\s+/g, "_")}_${Date.now()}`;
            const htmlComModelo = await this.buildHtmlFromSelectedModelo(modeloSelecionado, htmlAtual);
            const result = await ApiService.gerarPdfHtml(htmlComModelo, nomeBase);
            if (!result?.pdf_url) throw new Error("pdf_url ausente");

            if (result.engine === "weasyprint") {
                this.state.pdfUrl = result.pdf_url;
                this.state.saveToStorage();
                ApiService.downloadPdf(result.pdf_url);
                UIUtils.showToast("PDF gerado com o modelo selecionado", "success");
                return;
            }

            await this.downloadPdfInBrowser(htmlComModelo, nomeBase);
            UIUtils.showToast("PDF gerado no navegador para manter o layout escolhido", "success");
        } catch (error) {
            console.error("Erro ao gerar PDF:", error);
            UIUtils.showToast("Erro ao gerar PDF", "error");
        } finally {
            UIUtils.showLoader(false);
        }
    }

    async ensureHtml2PdfLoaded() {
        if (window.html2pdf) return;
        const existing = document.querySelector('script[data-lib="html2pdf"]');
        if (existing) {
            await new Promise((resolve, reject) => {
                existing.addEventListener("load", resolve, { once: true });
                existing.addEventListener("error", reject, { once: true });
            });
            return;
        }

        const script = document.createElement("script");
        script.src = "https://cdnjs.cloudflare.com/ajax/libs/html2pdf.js/0.10.1/html2pdf.bundle.min.js";
        script.async = true;
        script.dataset.lib = "html2pdf";
        const loaded = new Promise((resolve, reject) => {
            script.addEventListener("load", resolve, { once: true });
            script.addEventListener("error", reject, { once: true });
        });
        document.head.appendChild(script);
        await loaded;
    }

    async downloadPdfInBrowser(html, nomeBase) {
        await this.ensureHtml2PdfLoaded();
        const parser = new DOMParser();
        const doc = parser.parseFromString(String(html || ""), "text/html");
        const styles = Array.from(doc.querySelectorAll("style"))
            .map(el => el.textContent || "")
            .join("\n");
        const bodyHtml = (doc.body?.innerHTML || String(html || "")).trim();
        const renderHtml = `${styles ? `<style>${styles}</style>` : ""}<div class="pdf-render-root">${bodyHtml}</div>`;

        const host = document.createElement("div");
        host.style.position = "fixed";
        host.style.left = "0";
        host.style.top = "0";
        host.style.width = "794px";
        host.style.opacity = "0";
        host.style.pointerEvents = "none";
        host.style.zIndex = "-1";
        host.innerHTML = renderHtml;
        document.body.appendChild(host);
        try {
            const target = host.querySelector(".pdf-render-root") || host;
            const opt = {
                margin: 8,
                filename: `${nomeBase}.pdf`,
                image: { type: "jpeg", quality: 0.98 },
                html2canvas: { scale: 2, useCORS: true },
                jsPDF: { unit: "mm", format: "a4", orientation: "portrait" },
                pagebreak: { mode: ["css", "legacy"] }
            };
            await window.html2pdf().set(opt).from(target).save();
        } finally {
            host.remove();
        }
    }

    shareWhatsApp() {
        const html = this.getCurrentCurriculumHtml();
        if (!html) {
            UIUtils.showToast("Gere o curriculo primeiro", "warning");
            return;
        }
        const textoLimpo = this.extractReadableText(html);
        const text = encodeURIComponent(`Confira meu curriculo:\n\n${textoLimpo}`);
        window.open(`https://wa.me/?text=${text}`, "_blank");
    }

    async copyText() {
        const html = this.getCurrentCurriculumHtml();
        if (!html) {
            UIUtils.showToast("Gere o curriculo primeiro", "warning");
            return;
        }
        const textoLimpo = this.extractReadableText(html);
        try {
            if (window.ClipboardItem && navigator.clipboard?.write) {
                const item = new ClipboardItem({
                    "text/plain": new Blob([textoLimpo], { type: "text/plain" }),
                    "text/html": new Blob([html], { type: "text/html" })
                });
                await navigator.clipboard.write([item]);
            } else {
                await navigator.clipboard.writeText(textoLimpo);
            }
            UIUtils.showToast("Curriculo copiado com formato e texto", "success");
        } catch (_) {
            UIUtils.showToast("Erro ao copiar", "error");
        }
    }

    checkSavedData() {
        const restoreBtn = document.getElementById("restaurarDados");
        if (!restoreBtn) return;

        const raw = localStorage.getItem("curriculoAppState");
        if (!raw) {
            restoreBtn.parentNode.style.display = "none";
            return;
        }

        restoreBtn.parentNode.style.display = "block";
        restoreBtn.addEventListener("click", () => {
            this.state.loadFromStorage();
            this.fillFormFromState();
            this.stepManager.updateUI();
            if (this.state.generatedCurriculum) {
                this.renderGeneratedCurriculum();
                this.editor.setContent(this.state.generatedCurriculum);
            }
            UIUtils.showToast("Dados restaurados!", "success");
        });
    }

    setupAutoSave() {
        this.autoSaveInterval = setInterval(() => this.state.saveToStorage(), 30000);
    }

    setupBeforeUnload() {
        window.addEventListener("beforeunload", () => this.state.saveToStorage());
    }
}

document.addEventListener("DOMContentLoaded", () => {
    window.PdfManager = PdfManager;
    new App();
});



