# ADR-009: Distribuição de Executáveis Standalone com PyInstaller (`--onedir`) + Inno Setup

- **Status:** Aceita
- **Data:** 2026-12-30

## Contexto
Os lançadores `executar_suporte.bat` e `executar_suporte.sh` reduzem a barreira de uso, mas ainda exigem **Python 3.10+ instalado** no computador do usuário e acesso à internet na 1ª execução. Para compartilhar a Central de Suporte com integrantes não técnicos (inclusive em computadores institucionais sem permissão de administrador), tornou-se desejável oferecer pacotes **totalmente autocontidos** (zero Python, zero internet).

## Decisão
1. **PyInstaller em modo `--onedir` (e não `--onefile`):**
   - Bibliotecas nativas pesadas (`pandas`, `numpy`, `pypdfium2`, `rapidfuzz`, `customtkinter`) tornam o `--onefile` lento ao abrir (5–15 s de auto-extração em `%TEMP%` a cada execução) e propenso a falsos positivos de antivírus.
   - O modo `--onedir` abre em ~1–2 s e reduz significativamente alertas heurísticos.
2. **Windows (`setup.exe` + `portable.zip`) e Linux (`.tar.gz`):**
   - **Windows x64:** empacotar com **Inno Setup 6** (`PrivilegesRequired=lowest`, instalando em `%LocalAppData%\Programs\CentralSuporteGDS` sem exigir senha de administrador, em PT-BR) **e** também publicar o `.zip` portátil da mesma compilação.
   - **Linux x86_64:** distribuir a pasta `--onedir` em `.tar.gz` acompanhada de lançador `.desktop` e instruções rápidas.
   - **macOS:** continua coberto pelo `source.zip` + `executar_suporte.sh` (evita custo de runners macOS e bloqueio do Gatekeeper sem certificado Apple Developer pago).
3. **Configuração de build segura e reproduzível:**
   - Dependência isolada no grupo opcional `build = ["pyinstaller>=6.10"]` (travada no `uv.lock` e **fora** de `requirements.txt` e do ambiente de runtime).
   - Builds oficiais executados **exclusivamente em runners efêmeros do GitHub Actions** (`build-windows` e `build-linux`, sem `--extra dev` e excluindo `tests/`).
   - `upx=False` (evita falsos positivos de antivírus) e metadados `VSVersionInfo` no executável Windows.
   - `packaging/entrypoint.py` executa `multiprocessing.freeze_support()` antes de importar a GUI e fornece `--self-check`, validado em ambos os SOs antes de publicar qualquer release (incluindo spawn real de worker PDF).
   - Artefatos acompanhados de **`SHA256SUMS.txt`** unificado e **GitHub Artifact Attestation (SLSA / Sigstore)**.
4. **Resolução de caminhos congelados (`get_app_root()`):**
   - Centralizada em `src/support_utils/core/os_utils.py` para funcionar de forma idêntica em desenvolvimento e dentro do diretório `_internal/` do PyInstaller.

## Alternativas Descartadas
- **PyInstaller `--onefile`:** inicialização lenta e alta taxa de falso positivo no Windows Defender.
- **Nuitka:** tempo de compilação muito alto em CI gratuito para um conjunto grande de bibliotecas científicas.
- **Executável macOS não notarizado:** bloqueado pelo Gatekeeper sem assinatura comercial Apple Developer.

## Consequências
- **Positivas:** instalação em 1 clique sem Python/internet no Windows e Linux, verificação criptográfica de integridade e proveniência, e PRs normais continuam rápidos (o `build-smoke.yml` só roda quando arquivos de empacotamento/dependências mudam).
- **Negativas:** artefatos maiores (~70–120 MB); sem certificado comercial de *code signing*, o Windows Defender SmartScreen pode exibir aviso informativo inicial (*"Mais informações → Executar assim mesmo"*), documentado no `README.md` e no `TROUBLESHOOTING.md`.
