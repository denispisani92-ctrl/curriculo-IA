import io
import os
from fastapi.testclient import TestClient

import main


def _run_case(client: TestClient, pdf_name: str, nome: str, telefone: str, email: str, vagas: list[str], min_exp: int) -> None:
    path = os.path.join("uploads", pdf_name)
    if not os.path.exists(path):
        raise AssertionError(f"Arquivo nao encontrado: {path}")

    with open(path, "rb") as f:
        upload = client.post(
            "/upload_arquivo",
            files={"file": (pdf_name, io.BytesIO(f.read()), "application/pdf")},
        )
    assert upload.status_code == 200, f"upload falhou: {upload.status_code} {upload.text}"
    up = upload.json()
    exps = (up.get("dados_extraidos") or {}).get("experiencias") or []
    assert len(exps) >= min_exp, f"{pdf_name}: extraidas={len(exps)} esperado>={min_exp}"

    payload = {
        "usuario": {
            "nome": nome,
            "cidade": "Sao Paulo SP",
            "telefone": telefone,
            "email": email,
            "escolaridade": "Ensino Medio",
            "nivel_escolar": "Completo",
            "vagas": vagas,
            "salario": "R$ 2.000 - R$ 5.000",
            "habilidades": up.get("habilidades_sugeridas") or [],
            "experiencias": exps[:1],  # simula falha do frontend
        },
        "modelo_id": 1,
    }
    gerar = client.post("/gerar_curriculo", json=payload)
    assert gerar.status_code == 200, f"geracao falhou: {gerar.status_code} {gerar.text}"
    body = gerar.json()
    exps_usadas = body.get("experiencias_utilizadas") or []
    html = body.get("html") or ""
    h3_count = html.count("<h3>")

    assert len(exps_usadas) >= min_exp, f"{pdf_name}: experiencias_utilizadas={len(exps_usadas)} esperado>={min_exp}"
    assert h3_count >= min_exp, f"{pdf_name}: h3_count={h3_count} esperado>={min_exp}"

    print(f"[OK] {pdf_name}: extraidas={len(exps)} usadas={len(exps_usadas)} h3={h3_count}")


def main_debug() -> None:
    client = TestClient(main.app)
    _run_case(
        client,
        "CTPSContratosDigitais_355.318.128-17_02-02-2026.pdf",
        "Marcelo Henrique Do Nascimento",
        "11 9 55366569",
        "celinhodoflu@gmail.com",
        ["Vendedor"],
        3,
    )
    _run_case(
        client,
        "CTPSContratosDigitais_042.291.481-94_02-02-2026 (1).pdf",
        "Denis Pulquerio Alves Pisani",
        "11 9 52369299",
        "denispisani92@gmail.com",
        ["comprador", "analista PCP", "Supervisor logistico"],
        5,
    )
    print("DEBUG E2E OK")


if __name__ == "__main__":
    main_debug()
