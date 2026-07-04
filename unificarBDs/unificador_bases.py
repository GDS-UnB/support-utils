import pandas as pd
import glob
import os
import argparse
import logging
import json
from pathlib import Path

# Configuração de Log para garantir visibilidade do que está acontecendo
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def load_config(config_path: str) -> dict:
    """Carrega as configurações a partir de um arquivo JSON."""
    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        logger.error(f"Erro ao carregar arquivo de configuração {config_path}: {e}")
        return {}
def check_column_compatibility(reference_columns: set, current_columns: set, filename: str):
    """Verifica e avisa se há diferenças de colunas em relação ao arquivo de referência (GRASP: Alta Coesão)."""
    missing = reference_columns - current_columns
    extra = current_columns - reference_columns
    
    if missing:
        logger.warning(f"[{filename}] Aviso: Faltam colunas presentes na base de referência: {missing}")
    if extra:
        logger.warning(f"[{filename}] Aviso: Possui colunas extras não presentes na base de referência: {extra}")

def read_file(file_path: Path) -> pd.DataFrame:
    """Lê um arquivo suportado abstraindo o motor (SOLID: Open/Closed)."""
    try:
        if file_path.suffix.lower() == '.csv':
            # Encoding utf-8-sig lida melhor com arquivos gerados no Windows/Excel
            return pd.read_csv(file_path, encoding='utf-8-sig')
        elif file_path.suffix.lower() == '.xlsx':
            return pd.read_excel(file_path, engine='openpyxl')
        else:
            logger.warning(f"Formato não suportado ignorado: {file_path.name}")
            return pd.DataFrame()
    except Exception as e:
        logger.error(f"Erro ao ler {file_path.name}: {e}")
        return pd.DataFrame()

def process_files(input_dir: Path, include_origin: bool = True, column_mapping: dict = None) -> pd.DataFrame:
    """Orquestra a leitura e unificação dos arquivos (GRASP: Controller local)."""
    search_patterns = [input_dir / '*.csv', input_dir / '*.xlsx']
    files = []
    
    for pattern in search_patterns:
        # Pega os arquivos, ignorando os arquivos temporários do Excel
        files.extend([Path(f) for f in glob.glob(str(pattern)) if not Path(f).name.startswith('~$')])
    
    if not files:
        logger.warning(f"Nenhum arquivo .csv ou .xlsx encontrado em {input_dir}")
        return pd.DataFrame()
    
    logger.info(f"Encontrados {len(files)} arquivo(s) para unificação.")
    
    dfs = []
    reference_columns = None
    
    for file_path in files:
        df = read_file(file_path)
        if df.empty:
            continue
            
        logger.info(f"[{file_path.name}] Arquivo carregado com sucesso: {len(df)} linha(s) de dados.")
            
        # Padronizando cabeçalhos
        df.columns = df.columns.astype(str).str.strip().str.upper()
        
        # Mapeamento / De-Para de Colunas
        if column_mapping:
            rename_dict = {}
            for target_col, synonyms in column_mapping.items():
                for syn in synonyms:
                    rename_dict[str(syn).strip().upper()] = str(target_col).strip().upper()
            df = df.rename(columns=rename_dict)
        
        if include_origin:
            if 'ORIGEM' in df.columns:
                # Preserva a origem existente e preenche apenas os vazios com o nome do arquivo atual
                df['ORIGEM'] = df['ORIGEM'].replace(r'^\s*$', pd.NA, regex=True).fillna(file_path.name)
            else:
                df['ORIGEM'] = file_path.name
                
        # Atualiza a checagem de colunas para ocorrer APÓS a injeção da ORIGEM
        current_columns = set(df.columns)
        if reference_columns is None:
            reference_columns = current_columns
        else:
            check_column_compatibility(reference_columns, current_columns, file_path.name)
            
        dfs.append(df)
        
    if not dfs:
        return pd.DataFrame()
        
    return pd.concat(dfs, ignore_index=True)

def apply_validations(df: pd.DataFrame, validations: list) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Aplica regras de validação baseadas em regex, conforme definidas na configuração.
    Retorna dois DataFrames: (válidos, inválidos).
    """
    if not validations:
        return df.copy(), pd.DataFrame()
        
    df_valid = df.copy()
    
    # Criar estruturas para rastrear falhas
    failure_reasons = pd.Series("", index=df.index)
    is_invalid_mask = pd.Series(False, index=df.index)
    
    for rule in validations:
        keywords = rule.get('column_keywords', [])
        exact_column = rule.get('column', '')
        regex_pattern = rule.get('regex', '')
        error_msg = rule.get('error_message', 'Falha na validação Regex.')
        
        target_cols = []
        if exact_column and exact_column in df.columns:
            target_cols.append(exact_column)
        elif keywords:
            # Procura colunas que contenham qualquer uma das keywords
            target_cols = [col for col in df.columns if any(kw.upper() in col.upper() for kw in keywords)]
            
        if not target_cols:
            logger.warning(f"Nenhuma coluna encontrada para a regra: {rule}")
            continue
            
        for col in target_cols:
            # Limpeza preparatória
            df_valid[col] = df_valid[col].fillna('').astype(str).str.strip()
            df_valid[col] = df_valid[col].apply(lambda x: x.split('.')[0] if x.endswith('.0') else x)
            
            # Aplica a regex
            mask = df_valid[col].str.match(regex_pattern, na=False)
            current_invalid = ~mask
            
            is_invalid_mask = is_invalid_mask | current_invalid
            failure_reasons[current_invalid] += f"[{col}: {error_msg}] "
            
    if is_invalid_mask.any():
        df_invalid = df_valid[is_invalid_mask].copy()
        df_invalid['MOTIVO_FALHA'] = failure_reasons[is_invalid_mask].str.strip()
        df_valid = df_valid[~is_invalid_mask].copy()
        return df_valid, df_invalid
        
    return df_valid, pd.DataFrame()

def save_dataframe(df: pd.DataFrame, output_path: Path, output_format: str):
    """Salva o DataFrame persistindo em disco."""
    if df.empty:
        return
        
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    if output_format.lower() == 'csv':
        final_path = output_path.with_suffix('.csv')
        df.to_csv(final_path, index=False, encoding='utf-8-sig')
    else:
        final_path = output_path.with_suffix('.xlsx')
        df.to_excel(final_path, index=False, engine='openpyxl')
        
    logger.info(f"Arquivo salvo: {final_path} com {len(df)} linha(s).")

def main():
    parser = argparse.ArgumentParser(description="Utilitário genérico para unificar e validar bases de dados.")
    parser.add_argument('--config', type=str, help="Caminho para o arquivo JSON de configuração com as regras.")
    parser.add_argument('--input_dir', type=str, help="Caminho absoluto ou relativo da pasta contendo os arquivos.")
    parser.add_argument('--output_dir', type=str, help="Nome da pasta de saída ou caminho absoluto (padrão: 'output').")
    parser.add_argument('--output_format', type=str, choices=['csv', 'xlsx'], help="Formato de saída (csv ou xlsx).")
    parser.add_argument('--no_origin', action='store_true', help="Se passado, NÃO adiciona a coluna rastreadora de ORIGEM.")
    
    args = parser.parse_args()
    
    config = {}
    if args.config:
        config = load_config(args.config)
        if not config:
            logger.warning("Configuração inválida ou vazia. Prosseguindo com opções padrão/CLI.")
            
    # Resolve parâmetros (CLI > Config)
    input_dir_str = args.input_dir or config.get('input_dir')
    if not input_dir_str:
        logger.error("É obrigatório fornecer o diretório de entrada (--input_dir ou no JSON).")
        return
        
    input_dir = Path(input_dir_str)
    
    output_dir_str = args.output_dir or config.get('output_dir', 'output')
    output_dir_path = Path(output_dir_str)
    if output_dir_path.is_absolute():
        output_dir = output_dir_path
    else:
        output_dir = input_dir / output_dir_path
    
    output_format = args.output_format or config.get('output_format', 'xlsx')
    include_origin = False if args.no_origin else config.get('include_origin', True)
    validations = config.get('validations', [])
    column_mapping = config.get('column_mapping', {})
    
    # Fase 1: Leitura e Unificação
    df_consolidado = process_files(input_dir, include_origin=include_origin, column_mapping=column_mapping)
    
    if df_consolidado.empty:
        logger.error("A unificação não retornou dados. Finalizando.")
        return
        
    # Fase 2: Validação
    if validations:
        logger.info(f"Aplicando {len(validations)} regra(s) de validação configurada(s)...")
        df_valido, df_invalido = apply_validations(df_consolidado, validations)
    else:
        logger.info("Nenhuma regra de validação configurada. Todos os dados são considerados válidos.")
        df_valido, df_invalido = df_consolidado, pd.DataFrame()
    
    # Fase 3: Persistência
    logger.info("Gravando base consolidada com registros válidos...")
    save_dataframe(df_valido, output_dir / 'Base_Consolidada_Valida', output_format)
    
    if not df_invalido.empty:
        logger.warning(f"Foram encontradas {len(df_invalido)} linha(s) com inconformidades!")
        logger.info("Gravando base de inconformidades com MOTIVO_FALHA...")
        save_dataframe(df_invalido, output_dir / 'Inconformidades_Regras', output_format)

if __name__ == "__main__":
    main()
