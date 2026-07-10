import pandas as pd
import json
import argparse
import logging
import unicodedata
import re
from pathlib import Path
try:
    from rapidfuzz import process, fuzz
    HAS_RAPIDFUZZ = True
except ImportError:
    HAS_RAPIDFUZZ = False

# Configuração de Log
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def load_config(config_path: str) -> dict:
    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        logger.error(f"Erro ao carregar {config_path}: {e}")
        return {}

def read_file(file_path: Path) -> pd.DataFrame:
    try:
        if file_path.suffix.lower() == '.csv':
            try:
                return pd.read_csv(file_path, encoding='utf-8-sig', dtype=str)
            except UnicodeDecodeError:
                return pd.read_csv(file_path, encoding='latin-1', dtype=str)
        elif file_path.suffix.lower() == '.xlsx':
            return pd.read_excel(file_path, engine='openpyxl', dtype=str)
        else:
            logger.warning(f"Formato não suportado: {file_path.name}")
            return pd.DataFrame()
    except Exception as e:
        logger.error(f"Erro ao ler {file_path.name}: {e}")
        return pd.DataFrame()

def normalize_text(text) -> str:
    """Limpa e padroniza strings para matching."""
    if pd.isna(text):
        return ""
    text = str(text).strip().upper()
    # Remove acentos
    text = ''.join(c for c in unicodedata.normalize('NFD', text) if unicodedata.category(c) != 'Mn')
    # Remove pontuações e espaços extras
    text = re.sub(r'[^\w\s]', '', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return text

def clean_col_value(val) -> str:
    """Limpa valores de coluna (remove .0 de floats convertidos)."""
    if pd.isna(val):
        return ""
    v = str(val).strip()
    if v.endswith(".0"):
        v = v[:-2]
    return v.upper()

def perform_cascading_match(df_target: pd.DataFrame, df_ref: pd.DataFrame, config: dict):
    target_key = str(config['join_keys']['target']).strip().upper()
    ref_key = str(config['join_keys']['reference']).strip().upper()
    
    update_cols = {str(k).strip().upper(): str(v).strip().upper() for k, v in config.get('columns_to_update', {}).items()}
    if not update_cols:
        logger.error("Nenhuma coluna definida em columns_to_update no config.")
        return df_target, pd.DataFrame(), pd.DataFrame()

    fuzzy_threshold = config.get('fuzzy_threshold', 90)
    use_fuzzy = config.get('fuzzy_matching', True) and HAS_RAPIDFUZZ

    if not HAS_RAPIDFUZZ and config.get('fuzzy_matching', True):
        logger.warning("rapidfuzz não está instalado. Match Fuzzy ignorado. Instale com 'pip install rapidfuzz'.")

    # Copiando para não alterar original
    target = df_target.copy()
    ref = df_ref.copy()
    
    # Adicionando chaves normalizadas
    target['__norm_key'] = target[target_key].apply(normalize_text)
    ref['__norm_key'] = ref[ref_key].apply(normalize_text)

    # Filtrar linhas vazias da chave
    target = target[target['__norm_key'] != '']
    ref = ref[ref['__norm_key'] != '']
    
    # Criar um dict de referência para buscas rápidas (usando a primeira ocorrência se houver duplicata)
    # Recomendado que a base de gabarito não tenha nomes duplicados para a chave
    ref_dict = ref.drop_duplicates(subset=['__norm_key'], keep='first').set_index('__norm_key').to_dict('index')
    ref_keys_list = list(ref_dict.keys())
    # Dicionário com conjuntos de valores válidos (gabarito) para validação prévia
    valid_ref_values = {
        r_col: set(ref[r_col].apply(clean_col_value))
        for r_col in update_cols.values()
    }
    # Remover string vazia do set se existir
    for s in valid_ref_values.values():
        s.discard("")

    # Preparar colunas de log
    target['MATCH_METHOD'] = 'Sem Match'
    target['MATCH_CONFIDENCE'] = 0.0
    target['MATCHED_NAME_IN_REF'] = ''

    for idx, row in target.iterrows():
        t_name = row['__norm_key']
        
        # Verificar se as colunas a serem alteradas já possuem valores correspondentes ao gabarito
        already_synced = False
        if update_cols:
            synced_count = 0
            for t_col, r_col in update_cols.items():
                t_val = row.get(t_col)
                val_str = clean_col_value(t_val)
                if val_str and val_str in valid_ref_values[r_col]:
                    synced_count += 1
            
            # Se todas as colunas de update desta linha já contêm valores válidos presentes no gabarito
            if synced_count > 0 and synced_count == len(update_cols):
                already_synced = True
                
        if already_synced:
            target.at[idx, 'MATCH_METHOD'] = 'Já Preenchido (Gabarito)'
            target.at[idx, 'MATCH_CONFIDENCE'] = 100.0
            target.at[idx, 'MATCHED_NAME_IN_REF'] = 'Validação direta da coluna'
            continue
        
        # Passo 1: Exact Match
        if t_name in ref_dict:
            target.at[idx, 'MATCH_METHOD'] = 'Exato'
            target.at[idx, 'MATCH_CONFIDENCE'] = 100.0
            target.at[idx, 'MATCHED_NAME_IN_REF'] = t_name
            for t_col, r_col in update_cols.items():
                target.at[idx, t_col] = ref_dict[t_name].get(r_col, row.get(t_col))
            continue
            
        # Passo 2: Substring / Contenção Match
        # Verifica se o nome alvo está contido em apenas um nome de referência (ou vice-versa)
        substring_matches = [r_name for r_name in ref_keys_list if t_name in r_name or r_name in t_name]
        
        # Se encontrou exatamente UM match de substring, assume como válido (evita ambiguidade)
        if len(substring_matches) == 1:
            best_match = substring_matches[0]
            # Uma heurística simples para garantir que a substring seja significativa (ex: mais de 5 caracteres)
            if len(t_name) > 5 and len(best_match) > 5:
                target.at[idx, 'MATCH_METHOD'] = 'Substring'
                target.at[idx, 'MATCH_CONFIDENCE'] = 95.0
                target.at[idx, 'MATCHED_NAME_IN_REF'] = best_match
                for t_col, r_col in update_cols.items():
                    target.at[idx, t_col] = ref_dict[best_match].get(r_col, row.get(t_col))
                continue
                
        # Passo 3: Fuzzy Match (se habilitado)
        if use_fuzzy:
            # extractOne retorna (match_string, score, index)
            best = process.extractOne(t_name, ref_keys_list, scorer=fuzz.WRatio)
            if best:
                match_str, score, _ = best
                if score >= fuzzy_threshold:
                    target.at[idx, 'MATCH_METHOD'] = 'Fuzzy'
                    target.at[idx, 'MATCH_CONFIDENCE'] = score
                    target.at[idx, 'MATCHED_NAME_IN_REF'] = match_str
                    for t_col, r_col in update_cols.items():
                        target.at[idx, t_col] = ref_dict[match_str].get(r_col, row.get(t_col))
                    continue
                    
    # Separa os resultados
    matched_mask = target['MATCH_METHOD'] != 'Sem Match'
    df_matched = target[matched_mask].copy()
    df_unmatched = target[~matched_mask].copy()
    
    # Remover colunas temporárias
    cols_to_drop = ['__norm_key']
    df_matched = df_matched.drop(columns=cols_to_drop, errors='ignore')
    df_unmatched = df_unmatched.drop(columns=cols_to_drop, errors='ignore')
    
    # O df_matched mantém as colunas de auditoria (MATCH_METHOD, MATCHED_NAME_IN_REF) como parte da rastreabilidade
    return target.drop(columns=cols_to_drop, errors='ignore'), df_matched, df_unmatched

def save_dataframe(df: pd.DataFrame, output_path: Path):
    if df.empty:
        return
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_excel(output_path, index=False, engine='openpyxl')
    logger.info(f"Salvo: {output_path} com {len(df)} linha(s).")

def main():
    parser = argparse.ArgumentParser(description="Corretor de bases usando Record Linkage.")
    parser.add_argument('--config', type=str, required=True, help="Caminho para o config.json")
    args = parser.parse_args()
    
    config = load_config(args.config)
    if not config:
        return
        
    # Resolve caminhos relativos de forma inteligente (a partir da pasta onde o JSON está)
    config_path = Path(args.config).resolve()
    base_dir = config_path.parent
    
    t_file = Path(config['target_file'])
    if not t_file.is_absolute():
        t_file = base_dir / t_file
        
    r_file = Path(config['reference_file'])
    if not r_file.is_absolute():
        r_file = base_dir / r_file
    
    logger.info(f"Lendo Tabela Alvo: {t_file.name}")
    df_target = read_file(t_file)
    logger.info(f"Lendo Tabela Gabarito: {r_file.name}")
    df_ref = read_file(r_file)
    
    # Padronizando cabeçalhos para maiúsculo e sem espaços sobrando (evita KeyErrors bestas)
    if not df_target.empty:
        df_target.columns = df_target.columns.astype(str).str.strip().str.upper()
    if not df_ref.empty:
        df_ref.columns = df_ref.columns.astype(str).str.strip().str.upper()
    
    if df_target.empty or df_ref.empty:
        logger.error("Uma das bases está vazia ou não foi encontrada. Cancelando.")
        return
        
    logger.info("Iniciando processo de Sincronização e Record Linkage (Exato -> Substring -> Fuzzy)...")
    df_completo, df_resolvidos, df_conflitos = perform_cascading_match(df_target, df_ref, config)
    
    output_dir = t_file.parent / 'sincronizacao_output'
    
    logger.info("Processo concluído. Salvando relatórios...")
    # Salva apenas os registros que tiveram match na base consolidada, separando totalmente os conflitos.
    save_dataframe(df_resolvidos, output_dir / f"{t_file.stem}_Resolvidos_com_Auditoria.xlsx")
    save_dataframe(df_conflitos, output_dir / "Conflitos_Revisao_Manual.xlsx")
    
if __name__ == "__main__":
    main()
