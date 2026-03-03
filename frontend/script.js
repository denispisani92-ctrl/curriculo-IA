// script.js - Lógica do frontend para o Gerador de Currículos com IA (Multi-Step)

const API_BASE_URL = 'http://127.0.0.1:8000';

// Elementos DOM
const loader = document.getElementById('loader');
const mensagens = document.getElementById('mensagens');
const progressBar = document.querySelector('.progress div');
const steps = document.querySelectorAll('.step');
const stepContents = document.querySelectorAll('.step-content');
const prevBtn = document.getElementById('prevBtn');
const nextBtn = document.getElementById('nextBtn');
const restaurarArea = document.getElementById('restaurarArea');
const restaurarDados = document.getElementById('restaurarDados');

// Estado da aplicação
let currentStep = 1;
let usuario = {
    nome: '',
    cidade: '',
    telefone: '',
    email: '',
    semEmail: false,
    escolaridade: '',
    nivelEscolar: '',
    vagas: [],
    salario: '',
    experiencias: [{ cargo: '', empresa: '', periodo: '', descricao: '' }],
    atividadeInformal: false,
    descInformal: '',
    habilidades: [],
    modeloId: null
};
let modelos = [];
let curriculoHtml = '';
let curriculoPdfUrl = '';

// Lista de vagas comuns
const vagasComuns = [
    'Desenvolvedor Python', 'Analista de Dados', 'Designer Gráfico', 'Gerente de Projetos',
    'Marketing Digital', 'Vendedor', 'Atendente', 'Motorista', 'Cozinheiro', 'Professor',
    'Enfermeiro', 'Advogado', 'Contador', 'Administrador', 'Recepcionista'
];

// Inicialização
document.addEventListener('DOMContentLoaded', async () => {
    await carregarModelos();
    configurarEventos();
    verificarDadosSalvos();
    updateUI();
});

// Carregar modelos do backend
async function carregarModelos() {
    try {
        const response = await fetch(${API_BASE_URL}/modelos);
        if (!response.ok) throw new Error('Erro ao carregar modelos');
        modelos = await response.json();
    } catch (error) {
        mostrarMensagem('Erro ao carregar modelos: ' + error.message, 'erro');
    }
}

// Configurar eventos
function configurarEventos() {
    prevBtn.addEventListener('click', prevStep);
    nextBtn.addEventListener('click', nextStep);
    restaurarDados.addEventListener('click', carregarDadosSalvos);

    // Step 1
    document.getElementById('processarCurriculo').addEventListener('click', processarArquivo);
    document.getElementById('comecarZero').addEventListener('click', () => nextStep());

    // Step 2
    // renderizarVagas() chamado no updateUI

    // Step 4
    document.getElementById('outrasVagas').addEventListener('input', atualizarVagas);

    // Step 5
    document.getElementById('gerarPreliminar').addEventListener('click', gerarCurriculoPreliminar);

    // Step 8
    document.getElementById('baixarPdf').addEventListener('click', baixarPdf);
    document.getElementById('enviarWhatsapp').addEventListener('click', enviarWhatsapp);
    document.getElementById('copiarTexto').addEventListener('click', copiarTexto);

    // Autosave
    setInterval(saveData, 5000);
}

// Navegação
function nextStep() {
    if (validarStep(currentStep)) {
        if (currentStep < 8) {
            currentStep++;
            updateUI();
        }
    }
}

function prevStep() {
    if (currentStep > 1) {
        currentStep--;
        updateUI();
    }
}

function updateUI() {
    // Atualizar barra de progresso
    const progress = (currentStep / 9) * 100;
    progressBar.style.width = ${progress}%;

    // Atualizar steps
    steps.forEach((step, index) => {
        if (index + 1 === currentStep) {
            step.classList.add('active');
        } else {
            step.classList.remove('active');
        }
    });

    // Mostrar conteúdo do step
    stepContents.forEach((content, index) => {
        if (index + 1 === currentStep) {
            content.classList.add('active');
        } else {
            content.classList.remove('active');
        }
    });

    // Botões
    prevBtn.disabled = currentStep === 1;
    nextBtn.textContent = currentStep === 9 ? 'Finalizar' : 'Próximo';

    // Lógica específica por step
    switch (currentStep) {
        case 2:
            renderizarVagas();
            break;
        case 3:
            preencherDadosPessoais();
            break;
        case 4:
            sugerirHabilidades();
            break;
        case 6:
            editarCurriculo();
            break;
        case 7:
            renderizarModelos();
            break;
    }
}

function validarStep(step) {
    // Validações básicas por step
    switch (step) {
        case 3:
            const nome = document.getElementById('nome').value;
            const cidade = document.getElementById('cidade').value;
            const telefone = document.getElementById('telefone').value;
            if (!nome || !cidade || !telefone) {
                mostrarMensagem('Preencha nome, cidade e telefone.', 'erro');
                return false;
            }
            break;
        case 2:
            if (usuario.vagas.length === 0) {
                mostrarMensagem('Selecione pelo menos uma vaga.', 'erro');
                return false;
            }
            break;
    }
    return true;
}

// Step 1: Processar arquivo
async function processarArquivo() {
    const fileInput = document.getElementById('curriculoAntigo');
    const file = fileInput.files[0];
    if (!file) {
        mostrarMensagem('Selecione um arquivo.', 'erro');
        return;
    }

    mostrarLoader(true);
    const formData = new FormData();
    formData.append('file', file);

    try {
        const response = await fetch(${API_BASE_URL}/upload_arquivo, {
            method: 'POST',
            body: formData
        });
        if (!response.ok) throw new Error('Erro no upload');
        const data = await response.json();
        console.log('Dados recebidos:', data);
        usuario = { ...usuario, ...data.dados_extraidos };
        usuario.vagasSugeridas = data.vagas_sugeridas || [];
        console.log('Usuario atualizado:', usuario);
        mostrarMensagem('Dados extraídos com sucesso!', 'sucesso');
        nextStep();
    } catch (error) {
        console.error('Erro no upload:', error);
        mostrarMensagem('Erro ao processar arquivo: ' + error.message, 'erro');
    } finally {
        mostrarLoader(false);
    }
}

// Step 3: Preencher dados pessoais extraídos
function preencherDadosPessoais() {
    if (usuario.nome) document.getElementById('nome').value = usuario.nome;
    if (usuario.cidade) document.getElementById('cidade').value = usuario.cidade;
    if (usuario.telefone) document.getElementById('telefone').value = usuario.telefone;
    if (usuario.email) document.getElementById('email').value = usuario.email;
    if (usuario.escolaridade) document.getElementById('escolaridade').value = usuario.escolaridade;
    if (usuario.nivelEscolar) document.getElementById('nivelEscolar').value = usuario.nivelEscolar;
}

// Step 2: Renderizar vagas
function renderizarVagas() {
    const container = document.getElementById('vagasContainer');
    container.innerHTML = '';

    // Vagas sugeridas baseadas em experiências
    const vagasSugeridas = usuario.vagasSugeridas || [];

    vagasSugeridas.forEach(vaga => {
        const label = document.createElement('label');
        label.innerHTML = `<input type='checkbox' value='${vaga}' checked> ${vaga}`;
        label.querySelector('input').addEventListener('change', atualizarVagas);
        container.appendChild(label);
    });

    // Atualizar usuario.vagas com as selecionadas
    atualizarVagas();
}

function atualizarVagas() {
    const checkboxes = document.querySelectorAll('#vagasContainer input[type=\"checkbox\"]');
    const outras = document.getElementById('outrasVagas').value.split(',').map(v => v.trim()).filter(v => v);
    usuario.vagas = Array.from(checkboxes).filter(cb => cb.checked).map(cb => cb.value).concat(outras);
}

// Step 5: Sugerir habilidades
function sugerirHabilidades() {
    // Sugestão baseada em vagas e habilidades extraídas
    const habilidadesSugeridas = [...(usuario.habilidades || [])];
    usuario.vagas.forEach(vaga => {
        if (vaga.includes('Python')) habilidadesSugeridas.push('Python', 'Django', 'Flask');
        if (vaga.includes('Dados')) habilidadesSugeridas.push('SQL', 'Pandas', 'Power BI');
        if (vaga.includes('Designer')) habilidadesSugeridas.push('Photoshop', 'Illustrator', 'Figma');
        if (vaga.includes('Marketing')) habilidadesSugeridas.push('Google Ads', 'SEO', 'Social Media');
        // Adicionar mais
    });

    const container = document.getElementById('habilidadesContainer');
    container.innerHTML = '';
    [...new Set(habilidadesSugeridas)].forEach(hab => {
        const label = document.createElement('label');
        label.innerHTML = `<input type='checkbox' value='${hab}' ${usuario.habilidades && usuario.habilidades.includes(hab) ? 'checked' : ''}> ${hab}`;
        container.appendChild(label);
    });
}

// Step 6: Gerar currículo preliminar
async function gerarCurriculoPreliminar() {
    // Coletar dados
    usuario.escolaridade = document.getElementById('escolaridade').value;
    usuario.nivelEscolar = document.getElementById('nivelEscolar').value;
    usuario.salario = document.getElementById('salario').value;

    mostrarLoader(true);
    try {
        const response = await fetch(${API_BASE_URL}/gerar_curriculo, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ usuario: usuario, modelo_id: 1 })
        });
        if (!response.ok) throw new Error('Erro na geração');
        const data = await response.json();
        curriculoHtml = data.html;
        curriculoPdfUrl = data.pdf_url;
        document.getElementById('curriculoPreliminar').innerHTML = curriculoHtml;
        mostrarMensagem('Currículo gerado!', 'sucesso');
    } catch (error) {
        mostrarMensagem('Erro: ' + error.message, 'erro');
    } finally {
        mostrarLoader(false);
    }
}

// Step 7: Edição
function editarCurriculo() {
    const editor = document.getElementById('editorCurriculo');
    editor.innerHTML = <textarea id='htmlEditor' rows='20'></textarea><button id='salvarEdicao'>Salvar Edição</button>;
    document.getElementById('salvarEdicao').addEventListener('click', () => {
        curriculoHtml = document.getElementById('htmlEditor').value;
        nextStep();
    });
}

// Step 8: Renderizar modelos
function renderizarModelos() {
    const container = document.getElementById('modelosContainer');
    container.innerHTML = '';
    modelos.forEach(modelo => {
        const div = document.createElement('div');
        div.className = 'modelo';
        div.innerHTML = <h3></h3><p></p>;
        div.addEventListener('click', () => {
            usuario.modeloId = modelo.id;
            document.querySelectorAll('.modelo').forEach(m => m.classList.remove('selected'));
            div.classList.add('selected');
        });
        container.appendChild(div);
    });
}

// Step 9: Download e compartilhar
async function baixarPdf() {
    if (!curriculoPdfUrl) {
        await gerarCurriculoPreliminar();
    }
    window.open(${API_BASE_URL});
}

function enviarWhatsapp() {
    const texto = curriculoHtml.replace(/<[^>]*>/g, '');
    const url = https://wa.me/?text=;
    window.open(url);
}

function copiarTexto() {
    const texto = curriculoHtml.replace(/<[^>]*>/g, '');
    navigator.clipboard.writeText(texto).then(() => {
        mostrarMensagem('Texto copiado!', 'sucesso');
    });
}

// Utilitários
function mostrarLoader(show) {
    loader.style.display = show ? 'block' : 'none';
}

function mostrarMensagem(msg, tipo) {
    mensagens.innerHTML = <div class='mensagem '></div>;
    setTimeout(() => mensagens.innerHTML = '', 5000);
}

function saveData() {
    localStorage.setItem('curriculoData', JSON.stringify({ currentStep, usuario, curriculoHtml, curriculoPdfUrl }));
}

function loadData() {
    const data = JSON.parse(localStorage.getItem('curriculoData') || '{}');
    if (data.currentStep) currentStep = data.currentStep;
    if (data.usuario) usuario = { ...usuario, ...data.usuario };
    if (data.curriculoHtml) curriculoHtml = data.curriculoHtml;
    if (data.curriculoPdfUrl) curriculoPdfUrl = data.curriculoPdfUrl;
}

function verificarDadosSalvos() {
    if (localStorage.getItem('curriculoData')) {
        restaurarArea.style.display = 'block';
    }
}

function carregarDadosSalvos() {
    loadData();
    updateUI();
    restaurarArea.style.display = 'none';
}
