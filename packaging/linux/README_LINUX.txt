Central de Suporte — Guardiões da Saúde (UnB) — Pacote Linux (x86_64)
=======================================================================

Este pacote já inclui Python e todas as bibliotecas necessárias.
Não é necessário criar ambiente virtual (.venv) nem instalar pacotes Python.

Como executar:
1. Extraia o arquivo .tar.gz em uma pasta fixa (ex.: ~/Aplicativos/CentralSuporteGDS).
2. Abra o terminal dentro da pasta extraída e execute:

   chmod +x CentralSuporteGDS instalar_atalho.sh
   ./CentralSuporteGDS

Opcional — criar atalho no menu de aplicativos com caminho absoluto:
   ./instalar_atalho.sh

Observações:
- Em distribuições Linux mínimas, se faltar a biblioteca gráfica X11/Tk, instale:
  sudo apt install libtk8.6 libx11-6
- Se a interface parecer pequena em telas HiDPI/4K, use o seletor "Zoom" no canto
  inferior direito da barra de status ou defina:
  SUPPORT_UTILS_SCALE=1.25 ./CentralSuporteGDS
- Todo o processamento ocorre 100% localmente; seus arquivos originais nunca são alterados.
