import pdfplumber
import csv
import os
import sys
from datetime import datetime

def converter_pdf_para_csv_unificado(pdf_path):
    """
    Converte um PDF para um único arquivo CSV.
    Retorna o caminho do CSV unificado e o total de linhas do arquivo.
    """
    if not os.path.exists(pdf_path):
        print(f"Arquivo '{pdf_path}' não encontrado.")
        return None, 0

    # Cria a pasta 'output_<nome_do_pdf>' se não existir
    output_dir = "output_" + pdf_path.split('.')[0]
    os.makedirs(output_dir, exist_ok=True)

    # Define o arquivo CSV unificado
    nome_base = os.path.basename(pdf_path).replace('.pdf', '')
    csv_unificado = os.path.join(output_dir, f"{nome_base}_unificado.csv")

    header = None  # Variável para armazenar o cabeçalho
    total_linhas = 0  # Contador de linhas

    with open(csv_unificado, "w", newline="", encoding="utf-8") as f_out:
        writer = csv.writer(f_out)

        # Abre o PDF e percorre suas páginas
        with pdfplumber.open(pdf_path) as pdf:
            total_paginas = len(pdf.pages)

            for i, page in enumerate(pdf.pages, start=1):
                tables = page.extract_tables()
                if tables:
                    for table in tables:
                        for row in table:
                            if header is None:
                                header = row
                                writer.writerow(header)
                                total_linhas += 1
                            else:
                                # Evita duplicidade de cabeçalho
                                if row == header:
                                    continue
                                writer.writerow(row)
                                total_linhas += 1

                    sys.stdout.write(f"\rPágina {i} processada de {total_paginas} e seus dados adicionados ao CSV unificado.")
                else:
                    sys.stdout.write(f"\rAviso: Página {i} de {total_paginas} não contém tabelas estruturadas.")
                sys.stdout.flush()

    sys.stdout.write(f"\nArquivo PDF de {total_paginas} páginas convertido para CSV unificado gerado: {csv_unificado}\n")
    sys.stdout.write(f"Total de linhas no CSV unificado: {total_linhas}\n")

    return csv_unificado, total_linhas

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Uso: python pdfToCsv.py <caminho_do_arquivo.pdf>")
        sys.exit(1)

    pdf_path = sys.argv[1]
    converter_pdf_para_csv_unificado(pdf_path)
