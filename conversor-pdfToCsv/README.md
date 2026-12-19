# Conversor de PDF para Planilha (CSV / Excel)

Esta ferramenta transforma **listas de presenca e tabelas em PDF** (como listas geradas pelo SIGAA) em planilhas prontas para abrir no Excel sem quebrar acentos.

## Modo mais facil de usar (sem digitar comandos)

1. Na pasta principal do repositorio, de um **duplo clique** em **`executar_suporte.bat`** (Windows) ou **`executar_suporte.sh`** (Linux/macOS).
2. No menu lateral, clique em **PDF para Planilha**.
3. Escolha um **arquivo PDF** ou uma **pasta inteira com varios PDFs**, selecione o formato (**CSV**, **Excel** ou **Ambos**) e clique em **Converter**.

## O que a ferramenta faz automaticamente

- Remove quebras de linha estranhas dentro das celulas do PDF.
- Evita repetir o cabecalho quando a tabela ocupa varias paginas.
- Salva CSVs com acentuacao compativel com o Microsoft Excel (`UTF-8 BOM`).
- Gera Excel estilizado com aba `Resumo` e aba `Dados_Extraidos`.

## Uso avancado (terminal / automacoes)

```powershell
..\.venv\Scripts\python.exe converter_pdf.py --input "caminho\lista.pdf" --formato ambos
```

Para detalhes tecnicos e como adicionar outro extrator PDF (ex.: PyMuPDF ou Docling), consulte [`docs/modulos/conversor-pdf.md`](../docs/modulos/conversor-pdf.md).
