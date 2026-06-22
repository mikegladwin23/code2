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
    df = pd.read_csv(path, header=None, skiprows=1)
    if df.empty:
        return pd.DataFrame()
        
    val_0 = str(df.iloc[0, 0]).strip()
    val_1 = str(df.iloc[0, 1]).strip() if len(df.columns) > 1 else ""
    has_date = ('/' in val_0 or '-' in val_0) and len(val_0) >= 8
    
    if has_date:
        if file_type == 'bests':
            names = ['Date', 'Time', 'Bid Volume', 'Bid Price', 'Offer Price', 'Offer Volume']
        elif file_type == 'tas':
            names = ['Date', 'Time', 'Traded Volume', 'Traded Price', 'Hit or Take']
        elif file_type == 'ohlc':
            names = ['Date', 'Time', 'Open', 'High', 'Low', 'Close', 'Volume Traded']
        df.columns = names[:len(df.columns)]
    else:
        if file_type == 'bests':
            names = ['Time', 'Bid Volume', 'Bid Price', 'Offer Price', 'Offer Volume']
        elif file_type == 'tas':
            names = ['Time', 'Traded Volume', 'Traded Price', 'Hit or Take']
        elif file_type == 'ohlc':
            names = ['Time', 'Open', 'High', 'Low', 'Close', 'Volume Traded']
        df.columns = names[:len(df.columns)]
        
        folder_name = os.path.basename(os.path.dirname(path))
        date_match = re.search(r'(\d{4}-\d{2}-\d{2})', folder_name)
        df['Date'] = date_match.group(1) if date_match else "2025-09-01"
        
    if 'Bid Price' in df.columns: df['Bid Price'] = pd.to_numeric(df['Bid Price'], errors='coerce')
    if 'Offer Price' in df.columns: df['Offer Price'] = pd.to_numeric(df['Offer Price'], errors='coerce')
    if 'Traded Price' in df.columns: df['Traded Price'] = pd.to_numeric(df['Traded Price'], errors='coerce')
    if 'High' in df.columns: df['High'] = pd.to_numeric(df['High'], errors='coerce')
    if 'Low' in df.columns: df['Low'] = pd.to_numeric(df['Low'], errors='coerce')
        
    return df

# --- ENGINE CORE ---
def execute_tick_simulation(bests_path, tas_path, ohlc_path, exec_cfg, bands_cfg, strategy_cfg, ms_delay, commission):
    bests = load_and_normalize_file(bests_path, 'bests')
    tas = load_and_normalize_file(tas_path, 'tas')
    ohlc = load_and_normalize_file(ohlc_path, 'ohlc')
    
    if bests.empty or tas.empty or ohlc.empty:
        return []
        
    band_5_min = float(bands_cfg.get('Band5_Min', 7.6))
    lookback_window = int(strategy_cfg.get('BreakoutLookbackMinutes', 120))
    cooldown_minutes = int(exec_cfg.get('EntryCooldownMinutes', 10))
        
    ohlc['Time_Clean'] = ohlc['Time'].astype(str).str.replace('.', ':', regex=False).str[:8]
    ohlc['timestamp'] = pd.to_datetime(ohlc['Date'] + ' ' + ohlc['Time_Clean'], dayfirst=True)
    ohlc = ohlc.sort_values('timestamp')
    ohlc['bar_range'] = ohlc['High'] - ohlc['Low']
    
    ohlc['h_th'] = ohlc['High'].rolling(window=lookback_window, min_periods=1).max()
    ohlc['l_th'] = ohlc['Low'].rolling(window=lookback_window, min_periods=1).min()
    
    bests['Time_Clean'] = bests['Time'].astype(str).str.replace('.', ':', regex=False).str[:8]
    bests['timestamp'] = pd.to_datetime(bests['Date'] + ' ' + bests['Time_Clean'], dayfirst=True)
    
    tas['Time_Clean'] = tas['Time'].astype(str).str.replace('.', ':', regex=False).str[:8]
    tas['timestamp'] = pd.to_datetime(tas['Date'] + ' ' + tas['Time_Clean'], dayfirst=True)
    
    bests_sub = bests[['timestamp', 'Date', 'Time', 'Bid Price', 'Offer Price']].copy()
    tas_sub = tas[['timestamp', 'Date', 'Time', 'Traded Price']].copy()
    
    unified = pd.concat([bests_sub, tas_sub], ignore_index=True)
    unified = unified.sort_values('timestamp', kind='mergesort')
    unified[['Bid Price', 'Offer Price', 'Traded Price']] = unified[['Bid Price', 'Offer Price', 'Traded Price']].ffill()
    
    unified = pd.merge_asof(unified, ohlc[['timestamp', 'h_th', 'l_th', 'bar_range']], on='timestamp', direction='backward')
    
    trades = []
    trade_id = 1
    state = "FLAT"
    entry_price, entry_time, entry_th = 0.0, None, 0.0
    wait_until, pos_type = None, ""
    
    highest_bid_since_entry = 0.0
    lowest_offer_since_entry = 999999.0
    cooldown_until = None
    
    for _, tick in unified.iterrows():
        h_th, l_th = tick['h_th'], tick['l_th']
        last_bar_range = tick['bar_range']
        if pd.isna(h_th) or pd.isna(l_th) or pd.isna(last_bar_range): 
            continue
            
        bid, offer = tick['Bid Price'], tick['Offer Price']
        traded_price = tick['Traded Price']
        
        if state == "FLAT":
            if cooldown_until is not None and tick['timestamp'] < cooldown_until:
                continue
            if tick['timestamp'].hour == 0:
                continue
                
            if last_bar_range >= band_5_min:
                if (bid >= h_th) or (not pd.isna(traded_price) and traded_price >= h_th):
                    state, pos_type = "LONG_WAIT", "LONG"
                    wait_until = tick['timestamp'] + pd.Timedelta(milliseconds=ms_delay)
                    trigger_price = bid if bid >= h_th else traded_price
                    entry_price, entry_time, entry_th = trigger_price, tick['timestamp'], h_th
                elif (offer <= l_th) or (not pd.isna(traded_price) and traded_price <= l_th):
                    state, pos_type = "SHORT_WAIT", "SHORT"
                    wait_until = tick['timestamp'] + pd.Timedelta(milliseconds=ms_delay)
                    trigger_price = offer if offer <= l_th else traded_price
                    entry_price, entry_time, entry_th = trigger_price, tick['timestamp'], l_th
        
        elif state in ["LONG_WAIT", "SHORT_WAIT"] and tick['timestamp'] >= wait_until:
            state = pos_type
            highest_bid_since_entry = bid
            lowest_offer_since_entry = offer
            
        elif state in ["LONG", "SHORT"]:
            exit_triggered = False
            exit_type = ""
            exit_price = 0.0
            
            if state == "LONG":
                highest_bid_since_entry = max(highest_bid_since_entry, bid)
                profit_target = entry_price + (exec_cfg['ProfitTargetTicks'] * 0.1)
                hard_stop = entry_price - (exec_cfg['HardStopTicks'] * 0.1)
                trailing_stop = highest_bid_since_entry - (exec_cfg['TrailingStopTicks'] * 0.1)
                
                if bid >= profit_target:
                    exit_triggered, exit_price, exit_type = True, bid, "PROFIT_TARGET"
                elif bid <= hard_stop:
                    exit_triggered, exit_price, exit_type = True, bid, "HARD_STOP"
                elif bid <= trailing_stop:
                    exit_triggered, exit_price, exit_type = True, bid, "TRAILING_STOP"
                    
            elif state == "SHORT":
                lowest_offer_since_entry = min(lowest_offer_since_entry, offer)
                profit_target = entry_price - (exec_cfg['ProfitTargetTicks'] * 0.1)
                hard_stop = entry_price + (exec_cfg['HardStopTicks'] * 0.1)
                trailing_stop = lowest_offer_since_entry + (exec_cfg['TrailingStopTicks'] * 0.1)
                
                if offer <= profit_target:
                    exit_triggered, exit_price, exit_type = True, offer, "PROFIT_TARGET"
                elif offer >= hard_stop:
                    exit_triggered, exit_price, exit_type = True, offer, "HARD_STOP"
                elif offer >= trailing_stop:
                    exit_triggered, exit_price, exit_type = True, offer, "TRAILING_STOP"
            
            if exit_triggered:
                ticks = (exit_price - entry_price) / 0.1 if state == "LONG" else (entry_price - exit_price) / 0.1
                
                trades.append({
                    "TradeID": trade_id, "Day": tick['Date'], "PositionType": state,
                    "EntryTime": entry_time.strftime("%H.%M.%S"), "EntryPrice": entry_price,
                    "EntryThreshold": entry_th, "ExitTime": tick['timestamp'].strftime("%H.%M.%S"),
                    "ExitPrice": exit_price, "RealizedTicks": ticks,
                    "NetPnL_USD": (ticks * 1.0) - commission, "ExitType": exit_type
                })
                trade_id += 1
                state = "FLAT"
                cooldown_until = tick['timestamp'] + pd.Timedelta(minutes=cooldown_minutes)
                
    return trades

# --- MAIN RUNNER ---
def run_backtest():
    try:
        if not os.path.exists(APP_SETTINGS_PATH):
            print(f"[FATAL PATH ERROR] Configuration file not found at absolute target path:\n -> '{APP_SETTINGS_PATH}'")
            sys.exit(1)
        if not os.path.exists(CONFIG_PATH):
            print(f"[FATAL PATH ERROR] Strategy parameters file not found at absolute target path:\n -> '{CONFIG_PATH}'")
            sys.exit(1)
            
        settings = load_json(APP_SETTINGS_PATH)
        strat_cfg = load_json(CONFIG_PATH)
        
        base_results_dir = settings['Results']
        data_dir = settings['BacktestDataDir']
        
        selected_market = str(strat_cfg.get('SelectedMarket', '')).strip()
        month = str(strat_cfg.get('Month', '')).strip()
        target_token = f"{selected_market} {month}".strip().lower()
        
        bands_cfg = strat_cfg.get('Bands', {})
        strategy_cfg = strat_cfg.get('Strategy', {})
        
        now = datetime.datetime.now()
        session_run_path = os.path.join(base_results_dir, now.strftime("%Y-%m-%d"), now.strftime("%H-%M-%S"))
        
        print(f"[INFO] Active Target Execution Filter: '{selected_market} {month}'")
        print(f"[INFO] Scanning data directory: '{data_dir}'")
        
        all_files_with_paths = []
        for root, dirs, files in os.walk(data_dir):
            for file in files:
                all_files_with_paths.append((root, file))
        
        print(f"[INFO] Identified {len(all_files_with_paths)} elements inside target directory structure.")
        matched_any = False
        
        # Container to hold metadata rows to compute master reports
        daily_summaries = []
        
        for root, f in all_files_with_paths:
            f_low = f.lower()
            if f_low.startswith('bests_') and target_token in f_low and f_low.endswith('.csv'):
                bests_path = os.path.join(root, f)
                ident = f[6:] if f.lower().startswith('bests_') else f[5:]
                base_name = ident[:-4]
                
                tas_file = None
                ohlc_file = None
                for cand_root, candidate in all_files_with_paths:
                    if cand_root == root:
                        c_low = candidate.lower()
                        if c_low.startswith('tas_') and base_name.lower() in c_low:
                            if 'ohlc' in c_low: ohlc_file = candidate
                            else: tas_file = candidate
                
                if tas_file and ohlc_file:
                    matched_any = True
                    tas_path = os.path.join(root, tas_file)
                    ohlc_path = os.path.join(root, ohlc_file)
                    
                    subfolder_name = os.path.basename(root)
                    subfolder_display = os.path.relpath(root, data_dir)
                    print(f"\n[PROCESSING] Evaluating file cluster inside folder: '{subfolder_display}'")
                    
                    # Extract date tag formatting explicitly from the subfolder string
                    date_match = re.search(r'(\d{4}-\d{2}-\d{2})', subfolder_name)
                    if date_match:
                        raw_date_str = date_match.group(1) # YYYY-MM-DD template token requirement
                        folder_dt = datetime.datetime.strptime(raw_date_str, "%Y-%m-%d")
                        data_date_str = folder_dt.strftime("%d%m%Y")
                    else:
                        raw_date_str = "0000-00-00"
                        data_date_str = "00000000"
                    
                    out_filename = f"{data_date_str}_{selected_market}_{month}.csv"
                    
                    res = execute_tick_simulation(
                        bests_path, tas_path, ohlc_path, 
                        strat_cfg['Execution'], bands_cfg, strategy_cfg, settings['MillisecondsDelay'], 0.5
                    )
                    
                    if res:
                        if save_results(session_run_path, res, out_filename):
                            print(f"[SUCCESS] Consolidated and logged {len(res)} trade rows inside text report: '{out_filename}'")
                        
                        # Calculate structural metrics across the parsed list elements
                        net_pnls = [t['NetPnL_USD'] for t in res]
                        gross_pnls = [t['RealizedTicks'] * 1.0 for t in res]
                        
                        daily_summaries.append({
                            "DayTested": raw_date_str,
                            "GrossPnL": sum(gross_pnls),
                            "NetPnL": sum(net_pnls),
                            "NumTrades": len(res),
                            "HighestClosed": max(net_pnls),
                            "LowestClosed": min(net_pnls)
                        })
                    else:
                        print(f"[INFO] Finished processing day data '{base_name}'. 0 entry triggers met.")
                        daily_summaries.append({
                            "DayTested": raw_date_str, "GrossPnL": 0.0, "NetPnL": 0.0,
                            "NumTrades": 0, "HighestClosed": 0.0, "LowestClosed": 0.0
                        })
                        
        # ==============================================================================
        # MASTER RUN REPORT GENERATOR NODE (WRITES DIRECTLY TO RUN FOLDER SUBDIRECTORIES)
        # ==============================================================================
        if matched_any and daily_summaries:
            # Sort the summaries chronologically by date
            daily_summaries.sort(key=lambda x: x["DayTested"])
            
            # Compute system-wide totals
            total_gross = sum(d["GrossPnL"] for d in daily_summaries)
            total_net = sum(d["NetPnL"] for d in daily_summaries)
            total_trades = sum(d["NumTrades"] for d in daily_summaries)
            
            # Safely capture extreme single-trade boundaries
            master_high = max((d["HighestClosed"] for d in daily_summaries if d["NumTrades"] > 0), default=0.0)
            master_low = min((d["LowestClosed"] for d in daily_summaries if d["NumTrades"] > 0), default=0.0)
            
            summary_filename = f"Summary_Results_{selected_market}.csv"
            summary_output_path = os.path.join(session_run_path, summary_filename)
            
            # Helper logic to format negative values to sign preceding currency placement match (e.g., $-69.00)
            def fmt_currency(val):
                return f"${val:.2f}" if val >= 0 else f"$-{abs(val):.2f}"
                
            with open(summary_output_path, mode='w', newline='') as sf:
                writer = csv.writer(sf)
                
                # Part 1: Write header master blocks
                writer.writerow(["--- MASTER RUN TOTALS ---", "", "", "", "", ""])
                writer.writerow(["Total Gross PnL", fmt_currency(total_gross), "", "", "", ""])
                writer.writerow(["Total Net PnL", fmt_currency(total_net), "", "", "", ""])
                writer.writerow(["Total Trades", total_trades, "", "", "", ""])
                writer.writerow(["Highest Closed PnL (Single Trade)", fmt_currency(master_high), "", "", "", ""])
                writer.writerow(["Lowest Closed PnL (Single Trade)", fmt_currency(master_low), "", "", "", ""])
                writer.writerow([]) # Line Break spacing matching template
                
                # Part 2: Write column grid parameters
                writer.writerow(["Day Tested", "Gross PnL", "Net PnL", "Number of Trades", "Highest Closed PnL", "Lowest Closed PnL"])
                
                # Part 3: Populate sorted breakdown rows
                for day in daily_summaries:
                    writer.writerow([
                        day["DayTested"],
                        fmt_currency(day["GrossPnL"]),
                        fmt_currency(day["NetPnL"]),
                        day["NumTrades"],
                        fmt_currency(day["HighestClosed"]),
                        fmt_currency(day["LowestClosed"])
                    ])
                    
            print(f"\n[SUCCESS] Master run summary generated and saved successfully:\n -> '{summary_output_path}'\n")
            
        elif not matched_any:
            print(f"\n[ERROR] Execution aborted. No file structures found matching parameter scope: '{selected_market} {month}'")
            
    except Exception as e:
        print(f"[CRITICAL SYSTEM FAILURE] {e}")

if __name__ == "__main__":
    run_backtest()