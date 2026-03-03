// js/pdf.js - Gerenciamento de PDF
import { UIUtils } from './ui.js';
import { ApiService } from './api.js';

export class PdfManager {
    static async generatePreview(state) {
        UIUtils.showLoader(true);
        try {
            const data = await ApiService.gerarCurriculo(state.usuario);
            state.curriculoHtml = data.html;
            state.curriculoPdfUrl = data.pdf_url;
            state.addToHistory('generate', { html: data.html, pdfUrl: data.pdf_url });
            UIUtils.showToast('Currículo gerado com sucesso!', 'success');
            return data;
        } catch (error) {
            UIUtils.showToast('Erro na geração: ' + error.message, 'error');
            throw error;
        } finally {
            UIUtils.showLoader(false);
        }
    }

    static showPreview(html, containerId) {
        const container = document.getElementById(containerId);
        container.innerHTML = html;
    }

    static download(pdfUrl) {
        ApiService.downloadPdf(pdfUrl);
    }

    static shareWhatsApp(text) {
        const url = `https://wa.me/?text=${encodeURIComponent(text)}`;
        window.open(url, '_blank');
    }

    static async copyToClipboard(text) {
        try {
            await navigator.clipboard.writeText(text);
            UIUtils.showToast('Texto copiado!', 'success');
        } catch (error) {
            UIUtils.showToast('Erro ao copiar', 'error');
        }
    }
}