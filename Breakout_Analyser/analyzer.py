import os
import json
from datetime import datetime
import pandas as pd

def load_data_path():
    """Dynamically finds the folder where this script is saved to read Config.json."""
    current_folder = os.path.dirname(os.path.abspath(__file__))
    config_path = os.path.join(current_folder, "Config.json")
    
    if not os.path.exists(config_path):
        raise FileNotFoundError(f"Could not find the configuration file at {config_path}")
        
    with open(config_path, "r") as f:
        config = json.load(f)
    return config["data_path"]

def extract_contract_from_filename(filepath):
    """Extracts base contract string out of formats like MGC_Jun26_20250904.parquet"""
    filename = os.path.basename(filepath)
    name_no_ext = os.path.splitext(filename)[0]
    parts = name_no_ext.split('_')
    if len(parts) > 1 and parts[-1].isdigit() and len(parts[-1]) == 8:
        return "_".join(parts[:-1])
    return name_no_ext

def find_all_data_files():
    """Crawls the target directory structure to locate all parquet data archives."""
    root_path = load_data_path()
    found_files = []
    
    if not os.path.exists(root_path):
        print(f"[DEBUG] ERROR: Path '{root_path}' does not exist!")
        return []
        
    for root, dirs, files in os.walk(root_path):
        for file in files:
            if file.lower().endswith(('.parquet', '.pq')):
                found_files.append(os.path.join(root, file))
    return found_files

def load_tick_size(contract):
    """Reads ContractSpecs.csv and matches the target instrument configuration."""
    try:
        current_folder = os.path.dirname(os.path.abspath(__file__))
        csv_path = os.path.join(current_folder, "ContractSpecs.csv")
        
        if not os.path.exists(csv_path):
            print(f"[DEBUG] WARNING: ContractSpecs.csv missing at {csv_path}. Defaulting to 0.10.")
            return 0.10
            
        df_specs = pd.read_csv(csv_path)
        df_specs['ContractKey'] = df_specs['Product'].astype(str) + "_" + df_specs['Month'].astype(str).str.replace("-", "", regex=False)
        
        match_full = df_specs[df_specs['ContractKey'].str.lower() == contract.lower()]
        if not match_full.empty:
            tick_size = float(match_full['TickSize'].iloc[0])
            return tick_size
            
        product_prefix = contract.split('_')[0]
        match_prod = df_specs[df_specs['Product'].str.lower() == product_prefix.lower()]
        if not match_prod.empty:
            tick_size = float(match_prod['TickSize'].iloc[0])
            return tick_size
            
        return 0.10
    except Exception as e:
        print(f"[DEBUG] Error reading ContractSpecs.csv: {e}. Defaulting to 0.10.")
        return 0.10

def safe_stringify(series):
    """Decodes byte strings and normalizes series objects safely into clean text lines."""
    if series.empty:
        return series.astype(str)
    first_valid = series.dropna().iloc[0] if not series.dropna().empty else None
    if isinstance(first_valid, bytes):
        return series.str.decode('utf-8', errors='ignore').str.strip()
    return series.astype(str).str.strip()

def normalize_columns(df):
    """Resolves non-standard dot time encodings and structures key tracking headers."""
    columns_lower = {c.lower().strip(): c for c in df.columns}
    rename_map = {}
    
    if 'date' in columns_lower and 'time' in columns_lower:
        date_col = columns_lower['date']
        time_col = columns_lower['time']
        
        date_str = safe_stringify(df[date_col])
        time_str = safe_stringify(df[time_col])
        
        time_str_cleaned = time_str.str.replace(r'^(\d{2})\.(\d{2})\.(\d{2})', r'\1:\2:\3', regex=True)
        combined = date_str + ' ' + time_str_cleaned
        
        df['Timestamp'] = pd.to_datetime(combined, dayfirst=True, errors='coerce')
            
    elif 'timestamp' in columns_lower:
        rename_map[columns_lower['timestamp']] = 'Timestamp'
        
    if 'traded price' in columns_lower:
        rename_map[columns_lower['traded price']] = 'Price'
    elif 'price' in columns_lower:
        rename_map[columns_lower['price']] = 'Price'
        
    df = df.rename(columns=rename_map)
    return df

def get_available_contracts():
    """Crawls all data folders to list available options in the GUI menu."""
    files = find_all_data_files()
    contracts = set()
    for file in files: 
        try:
            contracts.add(extract_contract_from_filename(file))
        except Exception:
            continue
    return sorted(list(contracts))

def run_backtest(contract, lookback, trailing_ticks, tick_size=None):
    """Executes the closed bar breakout strategy logic across chronological transaction streams."""
    if tick_size is None:
        tick_size = load_tick_size(contract)
        
    files = find_all_data_files()
    all_dfs = []
    
    for file in files:
        try:
            if extract_contract_from_filename(file) != contract:
                continue
            df = pd.read_parquet(file)
            df = normalize_columns(df)
            
            if not df.empty:
                # --- DYNAMIC DATE PATH PARSING ---
                # Extracts folder label (e.g., "MarketTaSData_2025-09-04")
                folder_name = os.path.basename(os.path.dirname(file))
                
                if 'MarketTaSData_' in folder_name:
                    data_date = folder_name.split('MarketTaSData_')[-1]
                else:
                    # Fallback pattern extraction if directory naming style changes
                    filename = os.path.basename(file)
                    name_no_ext = os.path.splitext(filename)[0]
                    parts = name_no_ext.split('_')
                    if len(parts) > 1 and parts[-1].isdigit() and len(parts[-1]) == 8:
                        d = parts[-1]
                        data_date = f"{d[:4]}-{d[4:6]}-{d[6:]}"
                    else:
                        data_date = "Unknown"
                        
                # Tag this specific file's exact dataset date onto its data rows
                df['File_Data_Date'] = data_date
                all_dfs.append(df)
        except Exception as e:
            print(f"[DEBUG] Error reading file {os.path.basename(file)}: {e}")
            continue
        
    if not all_dfs:
        return pd.DataFrame()
        
    data = pd.concat(all_dfs)
    data = data.dropna(subset=['Timestamp', 'Price']).sort_values("Timestamp").reset_index(drop=True)
    
    if data.empty:
        return pd.DataFrame()
    
    data['Minute_Floor'] = data['Timestamp'].dt.floor('min')
    
    print(f"\n======== [STRATEGY ENGINE: CLOSED BAR BREAKOUT] ========")
    print(f" Total transaction rows loaded: {len(data):,}")
    
    bars = data.groupby('Minute_Floor').agg(
        Bar_High=('Price', 'max'),
        Bar_Low=('Price', 'min')
    ).sort_index()
    
    bars['Rolling_High'] = bars['Bar_High'].shift(1).rolling(window=lookback).max()
    bars['Rolling_Low'] = bars['Bar_Low'].shift(1).rolling(window=lookback).min()
    bars['Bar_Size'] = bars['Bar_High'] - bars['Bar_Low']
    
    data = data.merge(bars[['Rolling_High', 'Rolling_Low', 'Bar_Size']], left_on='Minute_Floor', right_index=True, how='left')
    
    trades = []
    in_position = False
    pos_type = None
    entry_price = 0
    entry_time = None
    max_onside = 0
    opened_bar_range = 0
    highest_seen = 0
    lowest_seen = 0
    last_exit_minute = None 
    
    for i, row in data.iterrows():
        if pd.isna(row['Rolling_High']) or pd.isna(row['Rolling_Low']):
            continue
            
        price = row['Price']
        current_minute = row['Minute_Floor']
        
        if not in_position:
            if last_exit_minute is not None and current_minute == last_exit_minute:
                continue
                
            if price > row['Rolling_High']:
                in_position = True
                pos_type = 'LONG'
                entry_price = price
                entry_time = row['Timestamp']
                highest_seen = price
                max_onside = 0
                opened_bar_range = row['Bar_Size']
                
            elif price < row['Rolling_Low']:
                in_position = True
                pos_type = 'SHORT'
                entry_price = price
                entry_time = row['Timestamp']
                lowest_seen = price
                max_onside = 0
                opened_bar_range = row['Bar_Size']
                
        else:
            if pos_type == 'LONG':
                if price > highest_seen:
                    highest_seen = price
                
                max_onside = max(max_onside, highest_seen - entry_price)
                trailing_stop = highest_seen - (trailing_ticks * tick_size)
                
                if price <= trailing_stop:
                    trades.append({
                        "Date_Tested": row['File_Data_Date'],  # Captures the historical date from the folder name
                        "Entry_Time": entry_time.strftime('%H:%M:%S'),
                        "Exit_Time": row['Timestamp'].strftime('%H:%M:%S'),
                        "Max_Onside_Amount": round(max_onside, 2),
                        "Opened_Bar_Tick_Size": round(opened_bar_range, 2)
                    })
                    in_position = False
                    last_exit_minute = current_minute
                    
            elif pos_type == 'SHORT':
                if price < lowest_seen:
                    lowest_seen = price
                    
                max_onside = max(max_onside, entry_price - lowest_seen)
                trailing_stop = lowest_seen + (trailing_ticks * tick_size)
                
                if price >= trailing_stop:
                    trades.append({
                        "Date_Tested": row['File_Data_Date'],  # Captures the historical date from the folder name
                        "Entry_Time": entry_time.strftime('%H:%M:%S'),
                        "Exit_Time": row['Timestamp'].strftime('%H:%M:%S'),
                        "Max_Onside_Amount": round(max_onside, 2),
                        "Opened_Bar_Tick_Size": round(opened_bar_range, 2)
                    })
                    in_position = False
                    last_exit_minute = current_minute

    return pd.DataFrame(trades)

def save_backtest_results(df_results, contract, lookback, trailing_ticks):
    """Saves backtest data records with dynamic timestamps format: results_HHMM.csv"""
    if df_results.empty:
        return None
        
    base_results_dir = r"C:\Code\Breakout_Analyser\Results"
    now = datetime.today()
    today_folder = now.strftime('%Y-%m-%d')
    param_folder = f"{contract}_LB{lookback}_TB{trailing_ticks}"
    
    target_directory = os.path.join(base_results_dir, today_folder, param_folder)
    os.makedirs(target_directory, exist_ok=True)
    
    time_stamp_str = now.strftime('%H%M')
    csv_filename = f"results_{time_stamp_str}.csv"
    
    final_csv_path = os.path.join(target_directory, csv_filename)
    df_results.to_csv(final_csv_path, index=False)
    print(f"[DEBUG] Successfully exported trade data to: {final_csv_path}")
    return final_csv_path