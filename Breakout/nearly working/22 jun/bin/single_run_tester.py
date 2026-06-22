import os
import sys
import pandas as pd
import numpy as np
import json
import re
import datetime

# ==============================================================================
# STRICT ABSOLUTE PATH CONFIGURATION FOR A SINGLE DAY'S DATA
# ==============================================================================
JSON_DIR = r"C:\Code\Breakout\JSON"
CONFIG_PATH = os.path.join(JSON_DIR, "config.json")
APP_SETTINGS_PATH = os.path.join(JSON_DIR, "appsettings.json")

BASE_TARGET_PATH = r"C:\Paraquet\Test\MarketTaSData_2025-09-01"
# ==============================================================================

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
            
        rename_map = {
            "ID": "TradeID", "Type": "PositionType", "EntryPx": "EntryPrice",
            "Thresh": "EntryThreshold", "ExitPx": "ExitPrice", "Ticks": "RealizedTicks"
        }
        df = df[rename_map.keys()].rename(columns=rename_map)
        df["Day"] = "01/09/2025"
        df["NetPnL_USD"] = (df["RealizedTicks"] * 1.0) - 0.5
        
        cols = ["TradeID", "Day", "PositionType", "EntryTime", "EntryPrice", "EntryThreshold", "ExitTime", "ExitPrice", "RealizedTicks", "NetPnL_USD", "ExitType"]
        for c in cols:
            if c not in df.columns: df[c] = np.nan
            
        df["EntryTime"] = [t["EntryTime"] for t in trade_data]
        df["ExitTime"] = [t["ExitTime"] for t in trade_data]
        df["ExitType"] = [t["ExitType"] for t in trade_data]
            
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
        parent_folder = os.path.basename(BASE_TARGET_PATH)
        date_match = re.search(r'(\d{4}-\d{2}-\d{2})', parent_folder)
        df['Date'] = date_match.group(1) if date_match else "2025-09-01"
        
    return df

def run_single_test():
    if not os.path.exists(CONFIG_PATH) or not os.path.exists(APP_SETTINGS_PATH):
        print("[FATAL ERROR] Setup configuration paths are invalid.")
        sys.exit(1)
        
    strat_cfg = load_json(CONFIG_PATH)
    settings = load_json(APP_SETTINGS_PATH)
    
    file_format = str(settings.get("FileFormat", "csv")).strip().lower()
    ext = f".{file_format}"
    
    selected_market = str(strat_cfg.get('SelectedMarket', 'MGC')).strip()
    month = str(strat_cfg.get('Month', 'Jul26')).strip()
    
    target_bests = os.path.join(BASE_TARGET_PATH, f"Bests_{selected_market} {month}{ext}")
    target_tas   = os.path.join(BASE_TARGET_PATH, f"TAS_{selected_market} {month}{ext}")
    target_ohlc  = os.path.join(BASE_TARGET_PATH, f"TAS_{selected_market} {month}_OHLC{ext}")
    
    for path in [target_bests, target_tas, target_ohlc]:
        if not os.path.exists(path):
            print(f"[FATAL ERROR] Target data file missing: '{path}'")
            sys.exit(1)
            
    exec_cfg = strat_cfg['Execution']
    bands_cfg = strat_cfg.get('Bands', {})
    strategy_cfg = strat_cfg.get('Strategy', {})
    
    band_5_min = float(bands_cfg.get('Band5_Min', 7.6))
    lookback_window = int(strategy_cfg.get('BreakoutLookbackMinutes', 120))
    cooldown_minutes = int(exec_cfg.get('EntryCooldownMinutes', 10))
    ms_delay = settings.get('MillisecondsDelay', 0)
    base_results_dir = settings['Results']
    
    now = datetime.datetime.now()
    session_run_path = os.path.join(base_results_dir, now.strftime("%Y-%m-%d"), now.strftime("%H-%M-%S"))
    
    print(f"[INIT] Loading clean single-day files ({file_format.upper()} format)...")
    bests = load_and_normalize_file(target_bests, 'bests')
    tas = load_and_normalize_file(target_tas, 'tas')
    ohlc = load_and_normalize_file(target_ohlc, 'ohlc')
    
    ohlc['Time_Clean'] = ohlc['Time'].astype(str).str.replace('.', ':', regex=False).str[:8]
    ohlc_date = ohlc['Date'].astype(str).str.split(' ').str[0]
    ohlc['timestamp'] = pd.to_datetime(ohlc_date + ' ' + ohlc['Time_Clean'], dayfirst=True)
    ohlc = ohlc.sort_values('timestamp')
    ohlc['bar_range'] = ohlc['High'] - ohlc['Low']
    ohlc['h_th'] = ohlc['High'].rolling(window=lookback_window, min_periods=1).max()
    ohlc['l_th'] = ohlc['Low'].rolling(window=lookback_window, min_periods=1).min()
    
    bests['Time_Clean'] = bests['Time'].astype(str).str.replace('.', ':', regex=False).str[:8]
    bests_date = bests['Date'].astype(str).str.split(' ').str[0]
    bests['timestamp'] = pd.to_datetime(bests_date + ' ' + bests['Time_Clean'], dayfirst=True)
    
    tas['Time_Clean'] = tas['Time'].astype(str).str.replace('.', ':', regex=False).str[:8]
    tas_date = tas['Date'].astype(str).str.split(' ').str[0]
    tas['timestamp'] = pd.to_datetime(tas_date + ' ' + tas['Time_Clean'], dayfirst=True)
    
    unified = pd.concat([bests[['timestamp', 'Date', 'Time', 'Bid Price', 'Offer Price']], 
                         tas[['timestamp', 'Date', 'Time', 'Traded Price']]], ignore_index=True)
    unified = unified.sort_values('timestamp', kind='mergesort').ffill()
    unified = pd.merge_asof(unified, ohlc[['timestamp', 'h_th', 'l_th', 'bar_range']], on='timestamp', direction='backward')
    
    print("[RUN] Simulating single run execution phase...")
    trades = []
    trade_id = 1
    state = "FLAT"
    entry_price, entry_time, entry_th = 0.0, None, 0.0
    wait_until, pos_type = None, ""
    highest_bid, lowest_offer = 0.0, 999999.0
    cooldown_until = None
    
    for _, tick in unified.iterrows():
        h_th, l_th = tick['h_th'], tick['l_th']
        last_bar_range = tick['bar_range']
        if pd.isna(h_th) or pd.isna(l_th) or pd.isna(last_bar_range): continue
        
        bid, offer, traded_price = tick['Bid Price'], tick['Offer Price'], tick['Traded Price']
        
        if state == "FLAT":
            if cooldown_until is not None and tick['timestamp'] < cooldown_until: continue
            if tick['timestamp'].hour == 0: continue 
            if last_bar_range >= band_5_min:
                if (bid >= h_th) or (not pd.isna(traded_price) and traded_price >= h_th):
                    state, pos_type = "LONG_WAIT", "LONG"
                    wait_until = tick['timestamp'] + pd.Timedelta(milliseconds=ms_delay)
                    entry_price, entry_time, entry_th = (bid if bid >= h_th else traded_price), tick['timestamp'], h_th
                elif (offer <= l_th) or (not pd.isna(traded_price) and traded_price <= l_th):
                    state, pos_type = "SHORT_WAIT", "SHORT"
                    wait_until = tick['timestamp'] + pd.Timedelta(milliseconds=ms_delay)
                    entry_price, entry_time, entry_th = (offer if offer <= l_th else traded_price), tick['timestamp'], l_th
                    
        elif state in ["LONG_WAIT", "SHORT_WAIT"] and tick['timestamp'] >= wait_until:
            state = pos_type
            highest_bid, lowest_offer = bid, offer
            
        elif state in ["LONG", "SHORT"]:
            exit_triggered = False
            exit_type, exit_price = "", 0.0
            
            if state == "LONG":
                highest_bid = max(highest_bid, bid)
                if bid >= entry_price + (exec_cfg['ProfitTargetTicks'] * 0.1): exit_triggered, exit_price, exit_type = True, bid, "PROFIT_TARGET"
                elif bid <= entry_price - (exec_cfg['HardStopTicks'] * 0.1): exit_triggered, exit_price, exit_type = True, bid, "HARD_STOP"
                elif bid <= highest_bid - (exec_cfg['TrailingStopTicks'] * 0.1): exit_triggered, exit_price, exit_type = True, bid, "TRAILING_STOP"
            elif state == "SHORT":
                lowest_offer = min(lowest_offer, offer)
                if offer <= entry_price - (exec_cfg['ProfitTargetTicks'] * 0.1): exit_triggered, exit_price, exit_type = True, offer, "PROFIT_TARGET"
                elif offer >= entry_price + (exec_cfg['HardStopTicks'] * 0.1): exit_triggered, exit_price, exit_type = True, offer, "HARD_STOP"
                elif offer >= lowest_offer + (exec_cfg['TrailingStopTicks'] * 0.1): exit_triggered, exit_price, exit_type = True, offer, "TRAILING_STOP"
                
            if exit_triggered:
                ticks = (exit_price - entry_price) / 0.1 if state == "LONG" else (entry_price - exit_price) / 0.1
                trades.append({"ID": trade_id, "Type": state, "EntryTime": entry_time.strftime("%d/%m/%Y %H:%M:%S"), "EntryPx": entry_price, "Thresh": entry_th, "ExitTime": tick['timestamp'].strftime("%H.%M.%S"), "ExitPx": exit_price, "Ticks": ticks, "ExitType": exit_type})
                trade_id += 1
                state = "FLAT"
                cooldown_until = tick['timestamp'] + pd.Timedelta(minutes=cooldown_minutes)
                
    print("\n" + "="*80 + "\nDIAGNOSTIC TEST RUN MATRIX TRADES DUMP\n" + "="*80)
    df_res = pd.DataFrame(trades)
    if not df_res.empty:
        print(df_res.to_string(index=False))
        parent_folder = os.path.basename(BASE_TARGET_PATH)
        date_match = re.search(r'(\d{4}-\d{2}-\d{2})', parent_folder)
        data_date_str = datetime.datetime.strptime(date_match.group(1), "%Y-%m-%d").strftime("%d%m%Y") if date_match else "00000000"
        out_filename = f"{data_date_str}_{selected_market}_{month}.csv"
        if save_results(session_run_path, trades, out_filename):
            print(f"\n[SUCCESS] Saved diagnostic out file into: '{os.path.join(session_run_path, out_filename)}'")
    else:
        print("[INFO] 0 trade execution constraints matched for this asset layer data day.")
    print("="*80 + "\n")

if __name__ == "__main__":
    run_single_test()