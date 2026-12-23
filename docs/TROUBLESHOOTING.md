# Resolucao de Problemas (Troubleshooting)

Guia rapido no formato **Sintoma → Causa Provavel → Diagnostico → Solucao**.

| Sintoma | Causa Provavel | Diagnostico | Solucao |
| --- | --- | --- | --- |
| `Python 3.10 ou superior nao foi encontrado` ao abrir `executar_suporte.bat` | Python nao instalado ou fora do `PATH` | Rode `py -3 --version` no PowerShell | Instale Python 3.10+ em `python.org/downloads` marcando **Add Python to PATH**. |
| Splash de preparacao falha ao baixar bibliotecas (`pip`) | Sem internet, firewall ou proxy institucional (ex.: rede UnB) | Clique em **Ver detalhes tecnicos** no splash e procure `SSLError`, `ProxyError` ou `Timeout` | Conecte em outra rede/hotspot para a 1a instalacao ou configure `HTTPS_PROXY` / certificados no ambiente. |
| `O arquivo '...' esta aberto no Excel` (`PermissionError`) | Planilha de destino aberta e travada pelo Excel | Feche o Excel e tente novamente | Feche a planilha aberta ou escolha outro nome/pasta de saida. |
| Acentos aparecem quebrados (`JoÃ£o`) no Excel | Arquivo salvo por ferramenta antiga sem UTF-8 BOM | Verifique os 3 primeiros bytes (`EF BB BF`) | Gere novamente o CSV pelo **PDF para Planilha** ou **Unificador** (ambos gravam `utf-8-sig`). |
| CSV salvo no Excel PT-BR (`;` e `cp1252`) nao carrega em script externo | Delimitador `;` ou encoding Windows-1252 | Abra no Bloco de Notas e veja se usa `;` | Use sempre os modulos atuais via `support_utils.core.io.CsvTabularReader` (detecta automaticamente). |
| `No module named '_tkinter'` no Linux | Pacote Tk nao instalado no Python do sistema | Rode `python3 -c "import tkinter"` | Instale `sudo apt install python3-tk` (Ubuntu/Debian) ou equivalente da distribuicao. |
| PDF retorna "Nenhuma tabela estruturada foi encontrada" | PDF digitalizado (imagem) ou sem linhas delimitadoras | Abra o PDF e tente selecionar texto com o mouse | Se houver texto selecionavel, tente estrategia `stream` no CLI (`--estrategia stream`). PDFs escaneados requerem OCR. |
| Aviso "encontramos notas acima de 10" no Fechamento GDS | Planilha exportada na escala `0–100` em vez de `0–10` | Observe a coluna `NOTA_ORIG` na previa | Mude **Escala** para `converter_0_100_para_0_10` e clique em **Gerar previa de arredondamentos**. |
| Erro `Conflito de decisao` na tela de Aprovacao | Dois candidatos diferentes marcados como `APROVAR` para a mesma pessoa | Confira as linhas destacadas para aquela matricula/nome | Deixe apenas **um** candidato como `APROVAR` e marque o outro como `REJEITAR`. |
| `git pull` reintroduz commit antigo apos purga LGPD | Clone local antigo criado antes do `force-push` | Rode `git log --oneline -n 5` e compare com `origin/main` | Execute `git fetch origin && git reset --hard origin/main` (nunca faca merge do historico antigo). |
| `executar_suporte.bat` abre e fecha imediatamente (ou não encontra `src/`) | Executado diretamente de dentro do `.zip` compactado sem extrair | Verifique se o caminho da janela contém `Temp` / `.zip` | Extraia **toda** a pasta do `.zip` para um local fixo (ex.: `Documentos/support-utils`) e execute novamente. |
| Aviso azul do Windows Defender SmartScreen ao abrir `executar_suporte.bat` | Arquivo `.bat` baixado da internet sem assinatura digital | Aparece tela *"O Windows protegeu o computador"* | Clique em **Mais informações → Executar assim mesmo**. |
| `Permission denied` ao rodar `./executar_suporte.sh` (Linux/macOS) | Flag de execução não preservada após baixar o `.zip` | Rode `ls -l executar_suporte.sh` | Execute `chmod +x executar_suporte.sh` uma única vez e depois `./executar_suporte.sh`. |
| CI falha em `uv lock --check` ou `scripts/sync_deps.py --check` | `pyproject.toml` foi alterado ou `requirements.txt` foi editado manualmente | Confira o diff exibido pelo log do job `quality-and-security` | Edite apenas `pyproject.toml`, rode `uv lock && python scripts/sync_deps.py` e commite os três arquivos juntos. |
