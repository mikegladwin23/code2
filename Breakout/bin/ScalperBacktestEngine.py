import os
import sys
import pandas as pd
import numpy as np
import json
import re
import csv
import datetime

# ==============================================================================
# STRICT ABSOLUTE PATH CONFIGURATION
# ==============================================================================
JSON_DIR = r"C:\Code\Breakout\JSON"
APP_SETTINGS_PATH = os.path.join(JSON_DIR, "appsettings.json")
CONFIG_PATH = os.path.join(JSON_DIR, "config.json")
# ==============================================================================

# --- HELPER FUNCTIONS ---
def load_json(path):
    with open(path, 'r') as f:
        return json.load(f)

def save_results(save_path, trade_data, filename):
    try:
        os.makedirs(save_path, exist_ok=True)
        df = pd.DataFrame(trade_data)
        if df.empty:
            print(f"[INFO] Trade list is empty; skipped saving report file for {filename}.")
            return True
            
        cols = ["TradeID", "Day", "PositionType", "EntryTime", "EntryPrice", "EntryThreshold", "ExitTime", "ExitPrice", "RealizedTicks", "NetPnL_USD", "ExitType"]
        df = df[cols] 
        
        out_file = os.path.join(save_path, filename)
        df.to_csv(out_file, index=False)
        return True
    except Exception as e:
        print(f"[ERROR] Could not save file: {e}")
        return False

def load_and_normalize_file(path, file_type):
    if path.lower().endswith('.parquet'):
        df = pd.read_parquet(path)
        if not isinstance(df.index, pd.RangeIndex):
            df = df.reset_index()
            
        df.columns = [str(c).strip() for c in df.columns]
        
        mapping = {}
        for col in df.columns:
            c_low = col.lower()
            if 'date' in c_low: mapping[col] = 'Date'
            elif 'time' in c_low: mapping[col] = 'Time'
            elif 'bid price' in c_low or c_low == 'bid' or 'bid_price' in c_low: mapping[col] = 'Bid Price'
            elif 'offer price' in c_low or 'ask price' in c_low or c_low in ['offer', 'ask'] or 'offer_price' in c_low: mapping[col] = 'Offer Price'
            elif 'traded price' in c_low or 'traded_price' in c_low or c_low in ['last', 'last price'] or (c_low == 'price' and file_type == 'tas'): mapping[col] = 'Traded Price'
            elif c_low == 'high': mapping[col] = 'High'
            elif c_low == 'low': mapping[col] = 'Low'
            elif c_low == 'open': mapping[col] = 'Open'
            elif c_low == 'close': mapping[col] = 'Close'
            
        df = df.rename(columns=mapping)
        
        required_check = {'bests': ['Time', 'Bid Price', 'Offer Price'], 'tas': ['Time', 'Traded Price'], 'ohlc': ['Time', 'High', 'Low']}[file_type]
        missing = [c for c in required_check if c not in df.columns]
        
        if missing and len(df) > 0:
            val_0 = str(df.iloc[0, 0]).strip()
            has_date = ('/' in val_0 or '-' in val_0) and len(val_0) >= 8
            if has_date:
                if file_type == 'bests': names = ['Date', 'Time', 'Bid Volume', 'Bid Price', 'Offer Price', 'Offer Volume']
                elif file_type == 'tas': names = ['Date', 'Time', 'Traded Volume', 'Traded Price', 'Hit or Take']
                elif file_type == 'ohlc': names = ['Date', 'Time', 'Open', 'High', 'Low', 'Close', 'Volume Traded']
                df.columns = names[:len(df.columns)]
            else:
                if file_type == 'bests': names = ['Time', 'Bid Volume', 'Bid Price', 'Offer Price', 'Offer Volume']
                elif file_type == 'tas': names = ['Time', 'Traded Volume', 'Traded Price', 'Hit or Take']
                elif file_type == 'ohlc': names = ['Time', 'Open', 'High', 'Low', 'Close', 'Volume Traded']
                df.columns = names[:len(df.columns)]
    else:
        df = pd.read_csv(path, header=None, skiprows=1)
        if df.empty: return pd.DataFrame()
        df.columns = [str(c).strip() for c in df.columns]
        
        val_0 = str(df.iloc[0, 0]).strip()
        has_date = ('/' in val_0 or '-' in val_0) and len(val_0) >= 8
        
        if has_date:
            if file_type == 'bests': names = ['Date', 'Time', 'Bid Volume', 'Bid Price', 'Offer Price', 'Offer Volume']
            elif file_type == 'tas': names = ['Date', 'Time', 'Traded Volume', 'Traded Price', 'Hit or Take']
            elif file_type == 'ohlc': names = ['Date', 'Time', 'Open', 'High', 'Low', 'Close', 'Volume Traded']
            df.columns = names[:len(df.columns)]
        else:
            if file_type == 'bests': names = ['Time', 'Bid Volume', 'Bid Price', 'Offer Price', 'Offer Volume']
            elif file_type == 'tas': names = ['Time', 'Traded Volume', 'Traded Price', 'Hit or Take']
            elif file_type == 'ohlc': names = ['Time', 'Open', 'High', 'Low', 'Close', 'Volume Traded']
            df.columns = names[:len(df.columns)]

    if 'Date' not in df.columns:
        folder_name = os.path.basename(os.path.dirname(path))
        date_match = re.search(r'(\d{4}-\d{2}-\d{2})', folder_name)
        df['Date'] = date_match.group(1) if date_match else "2025-09-01"
        
    return df

# --- HYPER-FAST PRE-PROCESSING LAYER ---
def prepare_daily_data(bests, tas, ohlc):
    """ Executes heavy pandas merging logic ONE time to save CPU overhead """
    ohlc['Time_Clean'] = ohlc['Time'].astype(str).str.replace('.', ':', regex=False).str[:8]
    ohlc_date = ohlc['Date'].astype(str).str.split(' ').str[0]
    ohlc['timestamp'] = pd.to_datetime(ohlc_date + ' ' + ohlc['Time_Clean'], dayfirst=True)
    ohlc = ohlc.sort_values('timestamp')
    
    bests['Time_Clean'] = bests['Time'].astype(str).str.replace('.', ':', regex=False).str[:8]
    bests_date = bests['Date'].astype(str).str.split(' ').str[0]
    bests['timestamp'] = pd.to_datetime(bests_date + ' ' + bests['Time_Clean'], dayfirst=True)
    
    tas['Time_Clean'] = tas['Time'].astype(str).str.replace('.', ':', regex=False).str[:8]
    tas_date = tas['Date'].astype(str).str.split(' ').str[0]
    tas['timestamp'] = pd.to_datetime(tas_date + ' ' + tas['Time_Clean'], dayfirst=True)
    
    bests_sub = bests[['timestamp', 'Date', 'Time', 'Bid Price', 'Offer Price']].copy()
    tas_sub = tas[['timestamp', 'Date', 'Time', 'Traded Price']].copy()
    
    base_unified = pd.concat([bests_sub, tas_sub], ignore_index=True)
    base_unified = base_unified.sort_values('timestamp', kind='mergesort')
    base_unified[['Bid Price', 'Offer Price', 'Traded Price']] = base_unified[['Bid Price', 'Offer Price', 'Traded Price']].ffill()
    
    # Pre-filter out the 00:00:00 setup hour entirely so the engine doesn't have to evaluate it
    base_unified = base_unified[base_unified['timestamp'].dt.hour != 0].copy()
    base_unified.columns = base_unified.columns.str.replace(' ', '_')
    
    return base_unified, ohlc

# --- C-LEVEL NUMPY ENGINE CORE ---
def execute_tick_simulation(base_unified, ohlc, exec_cfg, bands_cfg, strategy_cfg, ms_delay, commission):
    band_5_min = float(bands_cfg.get('Band5_Min', 7.6))
    lookback_window = int(strategy_cfg.get('BreakoutLookbackMinutes', 120))
        
    # Dynamically roll OHLC bands
    ohlc_copy = ohlc[['timestamp', 'High', 'Low']].copy()
    ohlc_copy['bar_range'] = ohlc_copy['High'] - ohlc_copy['Low']
    ohlc_copy['h_th'] = ohlc_copy['High'].rolling(window=lookback_window, min_periods=1).max()
    ohlc_copy['l_th'] = ohlc_copy['Low'].rolling(window=lookback_window, min_periods=1).min()
    
    unified = pd.merge_asof(base_unified, ohlc_copy, on='timestamp', direction='backward')
    
    # EXTRACT TO PURE C-LEVEL NUMPY ARRAYS FOR 100x SPEED BOOST
    timestamps = unified['timestamp'].view(np.int64).values  # Epoch nanoseconds
    bids = unified['Bid_Price'].values
    offers = unified['Offer_Price'].values
    traded = unified['Traded_Price'].values
    h_ths = unified['h_th'].values
    l_ths = unified['l_th'].values
    bar_ranges = unified['bar_range'].values

    trades = []
    trade_id = 1
    state = "FLAT"
    entry_price = 0.0
    entry_time = 0
    entry_th = 0.0
    wait_until = 0
    pos_type = ""
    
    highest_bid_since_entry = 0.0
    lowest_offer_since_entry = 999999.0
    cooldown_until = 0
    
    # Calculate nanosecond thresholds based on config
    delay_ns = int(ms_delay * 1_000_000)
    cooldown_ns = int(exec_cfg.get('EntryCooldownMinutes', 10) * 60 * 1_000_000_000)
    
    pt_ticks = exec_cfg['ProfitTargetTicks'] * 0.1
    hs_ticks = exec_cfg['HardStopTicks'] * 0.1
    ts_ticks = exec_cfg['TrailingStopTicks'] * 0.1

    # Python range iteration over fast numpy arrays
    for i in range(len(timestamps)):
        h_th = h_ths[i]
        l_th = l_ths[i]
        last_bar_range = bar_ranges[i]
        
        if np.isnan(h_th) or np.isnan(l_th) or np.isnan(last_bar_range): 
            continue
            
        bid = bids[i]
        offer = offers[i]
        traded_price = traded[i]
        ts = timestamps[i]
        
        if state == "FLAT":
            if ts < cooldown_until: continue
                
            if last_bar_range >= band_5_min:
                if (bid >= h_th) or (not np.isnan(traded_price) and traded_price >= h_th):
                    state = "LONG_WAIT"
                    pos_type = "LONG"
                    wait_until = ts + delay_ns
                    entry_price = bid if bid >= h_th else traded_price
                    entry_time = ts
                    entry_th = h_th
                elif (offer <= l_th) or (not np.isnan(traded_price) and traded_price <= l_th):
                    state = "SHORT_WAIT"
                    pos_type = "SHORT"
                    wait_until = ts + delay_ns
                    entry_price = offer if offer <= l_th else traded_price
                    entry_time = ts
                    entry_th = l_th
        
        elif state == "LONG_WAIT" or state == "SHORT_WAIT":
            if ts >= wait_until:
                state = pos_type
                highest_bid_since_entry = bid
                lowest_offer_since_entry = offer
            
        elif state == "LONG":
            if bid > highest_bid_since_entry:
                highest_bid_since_entry = bid
                
            profit_target = entry_price + pt_ticks
            hard_stop = entry_price - hs_ticks
            trailing_stop = highest_bid_since_entry - ts_ticks
            
            exit_triggered = False
            if bid >= profit_target:
                exit_triggered = True; exit_price = bid; exit_type = "PROFIT_TARGET"
            elif bid <= hard_stop:
                exit_triggered = True; exit_price = bid; exit_type = "HARD_STOP"
            elif bid <= trailing_stop:
                exit_triggered = True; exit_price = bid; exit_type = "TRAILING_STOP"
                
            if exit_triggered:
                ticks = (exit_price - entry_price) / 0.1
                trades.append({
                    "TradeID": trade_id,
                    "PositionType": state,
                    "EntryTime": pd.Timestamp(entry_time).strftime("%H.%M.%S"),
                    "EntryPrice": entry_price,
                    "EntryThreshold": entry_th,
                    "ExitTime": pd.Timestamp(ts).strftime("%H.%M.%S"),
                    "ExitPrice": exit_price,
                    "RealizedTicks": ticks,
                    "NetPnL_USD": (ticks * 1.0) - commission,
                    "ExitType": exit_type,
                    "Day": pd.Timestamp(ts).strftime("%Y-%m-%d")
                })
                trade_id += 1
                state = "FLAT"
                cooldown_until = ts + cooldown_ns
                
        elif state == "SHORT":
            if offer < lowest_offer_since_entry:
                lowest_offer_since_entry = offer
                
            profit_target = entry_price - pt_ticks
            hard_stop = entry_price + hs_ticks
            trailing_stop = lowest_offer_since_entry + ts_ticks
            
            exit_triggered = False
            if offer <= profit_target:
                exit_triggered = True; exit_price = offer; exit_type = "PROFIT_TARGET"
            elif offer >= hard_stop:
                exit_triggered = True; exit_price = offer; exit_type = "HARD_STOP"
            elif offer >= trailing_stop:
                exit_triggered = True; exit_price = offer; exit_type = "TRAILING_STOP"
                
            if exit_triggered:
                ticks = (entry_price - exit_price) / 0.1
                trades.append({
                    "TradeID": trade_id,
                    "PositionType": state,
                    "EntryTime": pd.Timestamp(entry_time).strftime("%H.%M.%S"),
                    "EntryPrice": entry_price,
                    "EntryThreshold": entry_th,
                    "ExitTime": pd.Timestamp(ts).strftime("%H.%M.%S"),
                    "ExitPrice": exit_price,
                    "RealizedTicks": ticks,
                    "NetPnL_USD": (ticks * 1.0) - commission,
                    "ExitType": exit_type,
                    "Day": pd.Timestamp(ts).strftime("%Y-%m-%d")
                })
                trade_id += 1
                state = "FLAT"
                cooldown_until = ts + cooldown_ns
                
    return trades

# --- OPTUNA ENGINE INTEGRATION LAYER ---
def run_optuna_study(control_path, optuna_config_path, settings, strat_cfg, all_files_with_paths, target_token, ext):
    import time
    try:
        import optuna
    except ImportError:
        print("[ERROR] Optuna library missing from environment. Run 'pip install optuna'.")
        return

    # FORCIBLY OVERRIDE GUI CONTROL FILE TO PREVENT 'GHOST PAUSES'
    with open(control_path, 'w') as f:
        json.dump({"status": "running"}, f)

    optuna.logging.set_verbosity(optuna.logging.WARNING)
    optuna_cfg = load_json(optuna_config_path)
    trials_count = optuna_cfg.get("Trials", 100)
    max_cores = int(settings.get("MaxCores", 1))

    print(f"\n[OPTUNA] Pre-Loading & Pre-Merging datasets into RAM... this takes a moment.", flush=True)
    preloaded_memory_cache = []
    
    for root, f in all_files_with_paths:
        f_low = f.lower()
        if f_low.startswith('bests_') and target_token in f_low and f_low.endswith(ext):
            name_part, _ = os.path.splitext(f)
            base_name_clean = name_part[6:] if name_part.lower().startswith('bests_') else name_part
            
            tas_file = None
            ohlc_file = None
            for cand_root, candidate in all_files_with_paths:
                if cand_root == root:
                    c_low = candidate.lower()
                    if c_low.endswith(ext) and base_name_clean.lower() in c_low:
                        if c_low.startswith('tas_'):
                            if 'ohlc' in c_low: ohlc_file = candidate
                            else: tas_file = candidate
            
            if tas_file and ohlc_file:
                bests_df = load_and_normalize_file(os.path.join(root, f), 'bests')
                tas_df = load_and_normalize_file(os.path.join(root, tas_file), 'tas')
                ohlc_df = load_and_normalize_file(os.path.join(root, ohlc_file), 'ohlc')
                if not bests_df.empty and not tas_df.empty and not ohlc_df.empty:
                    base_uni, clean_ohlc = prepare_daily_data(bests_df, tas_df, ohlc_df)
                    preloaded_memory_cache.append((base_uni, clean_ohlc))
                
    print(f"[OPTUNA] RAM Caching complete. Cached {len(preloaded_memory_cache)} daily layout clusters.", flush=True)

    def objective(trial):
        while True:
            try:
                control = load_json(control_path)
                status = control.get("status", "running")
                if status == "stopped":
                    trial.study.stop()
                    return 0.0
                elif status == "paused":
                    time.sleep(1)
                    continue
                else:
                    break
            except:
                time.sleep(0.5)
                break

        p_lookback = trial.suggest_int("BreakoutLookbackMinutes", int(optuna_cfg["BreakoutLookbackMinutes"]["min"]), int(optuna_cfg["BreakoutLookbackMinutes"]["max"]))
        p_profit = trial.suggest_int("ProfitTargetTicks", int(optuna_cfg["ProfitTargetTicks"]["min"]), int(optuna_cfg["ProfitTargetTicks"]["max"]))
        p_trailing = trial.suggest_int("TrailingStopTicks", int(optuna_cfg["TrailingStopTicks"]["min"]), int(optuna_cfg["TrailingStopTicks"]["max"]))
        p_hard = trial.suggest_int("HardStopTicks", int(optuna_cfg["HardStopTicks"]["min"]), int(optuna_cfg["HardStopTicks"]["max"]))
        p_cooldown = trial.suggest_int("EntryCooldownMinutes", int(optuna_cfg["EntryCooldownMinutes"]["min"]), int(optuna_cfg["EntryCooldownMinutes"]["max"]))
        p_band5 = trial.suggest_float("Band5_Min", float(optuna_cfg["Band5_Min"]["min"]), float(optuna_cfg["Band5_Min"]["max"]))

        exec_cfg = {"ProfitTargetTicks": p_profit, "TrailingStopTicks": p_trailing, "HardStopTicks": p_hard, "EntryCooldownMinutes": p_cooldown}
        bands_cfg = {"Band5_Min": p_band5}
        strategy_cfg = {"BreakoutLookbackMinutes": p_lookback}

        total_net_pnl = 0.0
        
        for base_uni, clean_ohlc in preloaded_memory_cache:
            res = execute_tick_simulation(base_uni, clean_ohlc, exec_cfg, bands_cfg, strategy_cfg, settings['MillisecondsDelay'], 0.5)
            if res:
                total_net_pnl += sum(t['NetPnL_USD'] for t in res)
                
        return total_net_pnl

    print(f"\n[OPTUNA] Initiating Optimization Study Matrix using {max_cores} Core(s)...", flush=True)
    study = optuna.create_study(direction="maximize")
    try:
        study.enqueue_trial({
            "BreakoutLookbackMinutes": int(optuna_cfg["BreakoutLookbackMinutes"]["default"]),
            "ProfitTargetTicks": int(optuna_cfg["ProfitTargetTicks"]["default"]),
            "TrailingStopTicks": int(optuna_cfg["TrailingStopTicks"]["default"]),
            "HardStopTicks": int(optuna_cfg["HardStopTicks"]["default"]),
            "EntryCooldownMinutes": int(optuna_cfg["EntryCooldownMinutes"]["default"]),
            "Band5_Min": float(optuna_cfg["Band5_Min"]["default"])
        })
    except:
        pass

    # --- NEW REAL-TIME PROGRESS CALLBACK ---
    def progress_callback(study, trial):
        completed = len(study.trials)
        try:
            best_val = study.best_value
            best_str = f"${best_val:.2f}"
        except:
            best_str = "Calculating..."
        print(f" [Trial {completed}/{trials_count} Complete] Best Net Return: {best_str}", flush=True)

    try:
        # Pass the callback directly into the optimizer
        study.optimize(objective, n_trials=trials_count, n_jobs=max_cores, callbacks=[progress_callback])
        print(f"\n[OPTUNA] Matrix Simulation Complete. Processing master evaluations...", flush=True)
    except Exception as run_ex:
        print(f"[OPTUNA ERROR] Optimization failure: {run_ex}")

    print("\n" + "="*60 + "\nOPTUNA MATRIX STUDY SEARCH COMPLETE\n" + "="*60)
    if study.trials:
        best = study.best_trial
        print(f"Optimal Master Net PnL Return: ${best.value:.2f}\n")
        for k, v in best.params.items():
            print(f" -> {k}: {v}")
            
        user_choice = input("\n[?] Apply these optimal parameters to config.json? (y/n): ").strip().lower()
        if user_choice == 'y':
            try:
                strat_cfg["Strategy"]["BreakoutLookbackMinutes"] = int(best.params.get("BreakoutLookbackMinutes", strat_cfg["Strategy"]["BreakoutLookbackMinutes"]))
                strat_cfg["Execution"]["ProfitTargetTicks"] = int(best.params.get("ProfitTargetTicks", strat_cfg["Execution"]["ProfitTargetTicks"]))
                strat_cfg["Execution"]["TrailingStopTicks"] = int(best.params.get("TrailingStopTicks", strat_cfg["Execution"]["TrailingStopTicks"]))
                strat_cfg["Execution"]["HardStopTicks"] = int(best.params.get("HardStopTicks", strat_cfg["Execution"]["HardStopTicks"]))
                strat_cfg["Execution"]["EntryCooldownMinutes"] = int(best.params.get("EntryCooldownMinutes", strat_cfg["Execution"]["EntryCooldownMinutes"]))
                strat_cfg["Bands"]["Band5_Min"] = float(best.params.get("Band5_Min", strat_cfg["Bands"]["Band5_Min"]))
                with open(CONFIG_PATH, 'w') as jf:
                    json.dump(strat_cfg, jf, indent=4)
                print("\n[SUCCESS] Optimal parameter coefficients successfully inherited into config.json!")
            except Exception as se:
                print(f"[WARNING] Could not overwrite parameters: {se}")
        else:
            print("\n[INFO] Update skipped by user. Keeping original configuration parameters.")
    print("="*60 + "\n")

    try:
        study.optimize(objective, n_trials=trials_count, n_jobs=max_cores)
        print(f"\n[OPTUNA] Matrix Simulation Complete. Processing master evaluations...", flush=True)
    except Exception as run_ex:
        print(f"[OPTUNA ERROR] Optimization failure: {run_ex}")

    print("\n" + "="*60 + "\nOPTUNA MATRIX STUDY SEARCH COMPLETE\n" + "="*60)
    if study.trials:
        best = study.best_trial
        print(f"Optimal Master Net PnL Return: ${best.value:.2f}\n")
        for k, v in best.params.items():
            print(f" -> {k}: {v}")
            
        user_choice = input("\n[?] Apply these optimal parameters to config.json? (y/n): ").strip().lower()
        if user_choice == 'y':
            try:
                strat_cfg["Strategy"]["BreakoutLookbackMinutes"] = int(best.params.get("BreakoutLookbackMinutes", strat_cfg["Strategy"]["BreakoutLookbackMinutes"]))
                strat_cfg["Execution"]["ProfitTargetTicks"] = int(best.params.get("ProfitTargetTicks", strat_cfg["Execution"]["ProfitTargetTicks"]))
                strat_cfg["Execution"]["TrailingStopTicks"] = int(best.params.get("TrailingStopTicks", strat_cfg["Execution"]["TrailingStopTicks"]))
                strat_cfg["Execution"]["HardStopTicks"] = int(best.params.get("HardStopTicks", strat_cfg["Execution"]["HardStopTicks"]))
                strat_cfg["Execution"]["EntryCooldownMinutes"] = int(best.params.get("EntryCooldownMinutes", strat_cfg["Execution"]["EntryCooldownMinutes"]))
                strat_cfg["Bands"]["Band5_Min"] = float(best.params.get("Band5_Min", strat_cfg["Bands"]["Band5_Min"]))
                with open(CONFIG_PATH, 'w') as jf:
                    json.dump(strat_cfg, jf, indent=4)
                print("\n[SUCCESS] Optimal parameter coefficients successfully inherited into config.json!")
            except Exception as se:
                print(f"[WARNING] Could not overwrite parameters: {se}")
        else:
            print("\n[INFO] Update skipped by user. Keeping original configuration parameters.")
    print("="*60 + "\n")

# --- MAIN RUNNER ---
def run_backtest():
    try:
        if not os.path.exists(APP_SETTINGS_PATH): sys.exit(1)
        if not os.path.exists(CONFIG_PATH): sys.exit(1)
            
        settings = load_json(APP_SETTINGS_PATH)
        strat_cfg = load_json(CONFIG_PATH)
        
        base_results_dir = settings['Results']
        data_dir = settings['BacktestDataDir']
        
        file_format = str(settings.get("FileFormat", "csv")).strip().lower()
        ext = f".{file_format}"
        
        selected_market = str(strat_cfg.get('SelectedMarket', '')).strip()
        month = str(strat_cfg.get('Month', '')).strip()
        target_token = f"{selected_market} {month}".strip().lower()
        
        all_files_with_paths = []
        for root, dirs, files in os.walk(data_dir):
            for file in files:
                all_files_with_paths.append((root, file))
        
        control_path = os.path.join(JSON_DIR, "run_control.json")
        optuna_config_path = os.path.join(JSON_DIR, "optuna_config.json")
        if os.path.exists(control_path) and os.path.exists(optuna_config_path):
            try:
                if load_json(control_path).get("status") in ["running", "paused"]:
                    run_optuna_study(control_path, optuna_config_path, settings, strat_cfg, all_files_with_paths, target_token, ext)
                    return
            except:
                pass

        print(f"[INFO] Active Target Execution Filter: '{selected_market} {month}' [{file_format.upper()} Mode]", flush=True)
        print(f"[INFO] Scanning data directory: '{data_dir}'", flush=True)
        matched_any = False
        daily_summaries = []
        now = datetime.datetime.now()
        session_run_path = os.path.join(base_results_dir, now.strftime("%Y-%m-%d"), now.strftime("%H-%M-%S"))

        for root, f in all_files_with_paths:
            f_low = f.lower()
            if f_low.startswith('bests_') and target_token in f_low and f_low.endswith(ext):
                bests_path = os.path.join(root, f)
                
                name_part, _ = os.path.splitext(f)
                base_name_clean = name_part[6:] if name_part.lower().startswith('bests_') else name_part
                
                tas_file = None
                ohlc_file = None
                for cand_root, candidate in all_files_with_paths:
                    if cand_root == root:
                        c_low = candidate.lower()
                        if c_low.endswith(ext) and base_name_clean.lower() in c_low:
                            if c_low.startswith('tas_'):
                                if 'ohlc' in c_low: ohlc_file = candidate
                                else: tas_file = candidate
                
                if tas_file and ohlc_file:
                    matched_any = True
                    subfolder_name = os.path.basename(root)
                    date_match = re.search(r'(\d{4}-\d{2}-\d{2})', subfolder_name)
                    raw_date_str = date_match.group(1) if date_match else "0000-00-00"
                    data_date_str = datetime.datetime.strptime(raw_date_str, "%Y-%m-%d").strftime("%d%m%Y") if date_match else "00000000"
                    out_filename = f"{data_date_str}_{selected_market}_{month}.csv"
                    
                    bests_df = load_and_normalize_file(bests_path, 'bests')
                    tas_df = load_and_normalize_file(os.path.join(root, tas_file), 'tas')
                    ohlc_df = load_and_normalize_file(os.path.join(root, ohlc_file), 'ohlc')

                    if not bests_df.empty and not tas_df.empty and not ohlc_df.empty:
                        base_uni, clean_ohlc = prepare_daily_data(bests_df, tas_df, ohlc_df)
                        res = execute_tick_simulation(base_uni, clean_ohlc, strat_cfg['Execution'], strat_cfg.get('Bands', {}), strat_cfg.get('Strategy', {}), settings['MillisecondsDelay'], 0.5)
                        
                        if res:
                            save_results(session_run_path, res, out_filename)
                            print(f"[SUCCESS] Saved report file: '{out_filename}'", flush=True)
                            daily_summaries.append({"DayTested": raw_date_str, "GrossPnL": sum(t['RealizedTicks'] * 1.0 for t in res), "NetPnL": sum(t['NetPnL_USD'] for t in res), "NumTrades": len(res), "HighestClosed": max(t['NetPnL_USD'] for t in res), "LowestClosed": min(t['NetPnL_USD'] for t in res)})
                        else:
                            print(f"[INFO] Processed day '{base_name_clean}'. 0 trades generated.", flush=True)
                            daily_summaries.append({"DayTested": raw_date_str, "GrossPnL": 0.0, "NetPnL": 0.0, "NumTrades": 0, "HighestClosed": 0.0, "LowestClosed": 0.0})

        if matched_any and daily_summaries:
            daily_summaries.sort(key=lambda x: x["DayTested"])
            total_gross = sum(d["GrossPnL"] for d in daily_summaries)
            total_net = sum(d["NetPnL"] for d in daily_summaries)
            total_trades = sum(d["NumTrades"] for d in daily_summaries)
            master_high = max((d["HighestClosed"] for d in daily_summaries if d["NumTrades"] > 0), default=0.0)
            master_low = min((d["LowestClosed"] for d in daily_summaries if d["NumTrades"] > 0), default=0.0)
            
            fmt_currency = lambda val: f"${val:.2f}" if val >= 0 else f"$-{abs(val):.2f}"
            summary_output_path = os.path.join(session_run_path, f"Summary_Results_{selected_market}.csv")
            os.makedirs(session_run_path, exist_ok=True)
            with open(summary_output_path, mode='w', newline='') as sf:
                writer = csv.writer(sf)
                writer.writerow(["--- MASTER RUN TOTALS ---", "", "", "", "", ""])
                writer.writerow(["Total Gross PnL", fmt_currency(total_gross), "", "", "", ""])
                writer.writerow(["Total Net PnL", fmt_currency(total_net), "", "", "", ""])
                writer.writerow(["Total Trades", total_trades, "", "", "", ""])
                writer.writerow(["Highest Closed PnL (Single Trade)", fmt_currency(master_high), "", "", "", ""])
                writer.writerow(["Lowest Closed PnL (Single Trade)", fmt_currency(master_low), "", "", "", ""])
                writer.writerow([])
                writer.writerow(["Day Tested", "Gross PnL", "Net PnL", "Number of Trades", "Highest Closed PnL", "Lowest Closed PnL"])
                for day in daily_summaries:
                    writer.writerow([day["DayTested"], fmt_currency(day["GrossPnL"]), fmt_currency(day["NetPnL"]), day["NumTrades"], fmt_currency(day["HighestClosed"]), fmt_currency(day["LowestClosed"])])
            print(f"\n[SUCCESS] Master run summary generated: '{summary_output_path}'\n", flush=True)
    except Exception as e:
        print(f"[CRITICAL FAILURE] {e}")

if __name__ == "__main__":
    run_backtest()
