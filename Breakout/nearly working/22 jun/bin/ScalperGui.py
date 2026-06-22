import os
import json
import csv
import sys
import tkinter as tk
from tkinter import ttk, messagebox

# ==============================================================================
# STRICT ABSOLUTE PATH CONFIGURATION
# ==============================================================================
CONFIG_DIR = r"C:\Scalper\Config"
JSON_DIR = r"C:\Code\Breakout\JSON"
CSV_PATH = os.path.join(CONFIG_DIR, "ContractSpecs.csv")
JSON_PATH = os.path.join(JSON_DIR, "config.json")
# ==============================================================================

class ScalperConfigGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("MECORA Volatility Breakout Configuration")
        self.root.geometry("480x750")  # Expanded height layout for extra frame row headroom
        self.root.resizable(False, False)
        
        if not os.path.exists(CSV_PATH):
            messagebox.showerror(
                "Fatal Path Error",
                f"CRITICAL SYSTEM FILE NOT FOUND!\n\n"
                f"Expected Path: {CSV_PATH}\n\n"
                f"Execution halted to prevent environment errors."
            )
            self.root.destroy()
            sys.exit(1)
            
        os.makedirs(JSON_DIR, exist_ok=True)
        
        self.contracts = {}
        self.load_contract_specs()
        
        self.selected_market = tk.StringVar()
        self.breakout_lookback = tk.IntVar(value=120)
        self.profit_target_ticks = tk.IntVar(value=20)
        self.trailing_stop_ticks = tk.IntVar(value=10)
        self.hard_stop_ticks = tk.IntVar(value=15)
        self.entry_cooldown_mins = tk.IntVar(value=10)  # Core variable tracking state
        
        # Band Range Variables
        self.band_1_min = tk.DoubleVar(value=0.0)
        self.band_1_max = tk.DoubleVar(value=1.5)
        self.band_2_min = tk.DoubleVar(value=1.5)
        self.band_2_max = tk.DoubleVar(value=3.0)
        self.band_3_min = tk.DoubleVar(value=3.0)
        self.band_3_max = tk.DoubleVar(value=4.5)
        self.band_4_min = tk.DoubleVar(value=4.5)
        self.band_4_max = tk.DoubleVar(value=6.0)
        self.band_5_min = tk.DoubleVar(value=7.6)
        
        self.create_widgets()
        
        if os.path.exists(JSON_PATH):
            self.load_settings_from_json()
        else:
            if self.contracts:
                self.selected_market.set(list(self.contracts.keys())[0])
                self.on_market_change()

    def load_contract_specs(self):
        try:
            with open(CSV_PATH, mode='r', newline='') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    product = row.get("Product")
                    if product:
                        self.contracts[product] = {
                            "TickSize": float(row.get("TickSize", 0.1)),
                            "TickValue": float(row.get("TickValue", 1.0)),
                            "Market": row.get("Market"),
                            "Month": row.get("Month")
                        }
        except Exception as e:
            messagebox.showerror("Error", f"Failed to parse CSV file:\n{str(e)}")

    def create_widgets(self):
        # Market Selection Frame
        m_frame = ttk.LabelFrame(self.root, text=" Market Selection ", padding=10)
        m_frame.pack(fill="x", padx=15, pady=5)
        
        ttk.Label(m_frame, text="Select Product:").grid(row=0, column=0, sticky="w", pady=5)
        market_dropdown = ttk.Combobox(m_frame, textvariable=self.selected_market, values=list(self.contracts.keys()), state="readonly")
        market_dropdown.grid(row=0, column=1, padx=10, pady=5, sticky="ew")
        market_dropdown.bind("<<ComboboxSelected>>", self.on_market_change)
        
        self.lbl_tick_size = ttk.Label(m_frame, text="Tick Size: --")
        self.lbl_tick_size.grid(row=1, column=0, columnspan=2, sticky="w", pady=2)
        self.lbl_tick_val = ttk.Label(m_frame, text="Tick Value: --")
        self.lbl_tick_val.grid(row=2, column=0, columnspan=2, sticky="w", pady=2)

        # Strategy Parameters Frame
        g_frame = ttk.LabelFrame(self.root, text=" Strategy Parameters ", padding=10)
        g_frame.pack(fill="x", padx=15, pady=5)
        
        ttk.Label(g_frame, text="Breakout Window (Minutes):").grid(row=0, column=0, sticky="w", pady=5)
        ttk.Entry(g_frame, textvariable=self.breakout_lookback, width=10).grid(row=0, column=1, padx=10, sticky="w")

        # Volatility Bands Frame
        b_frame = ttk.LabelFrame(self.root, text=" 1-Min Bar Ranges Entry Filters (Basis Points) ", padding=10)
        b_frame.pack(fill="x", padx=15, pady=5)
        
        ttk.Label(b_frame, text="Minimum", font=("TkDefaultFont", 9, "bold")).grid(row=0, column=1, padx=5, pady=2)
        ttk.Label(b_frame, text="Maximum", font=("TkDefaultFont", 9, "bold")).grid(row=0, column=2, padx=5, pady=2)
        
        # Bands Mapping Columns
        ttk.Label(b_frame, text="Band 1 Limit:").grid(row=1, column=0, sticky="w", pady=2)
        ttk.Entry(b_frame, textvariable=self.band_1_min, width=10).grid(row=1, column=1, padx=5, pady=2)
        ttk.Entry(b_frame, textvariable=self.band_1_max, width=10).grid(row=1, column=2, padx=5, pady=2)
        
        ttk.Label(b_frame, text="Band 2 Limit:").grid(row=2, column=0, sticky="w", pady=2)
        ttk.Entry(b_frame, textvariable=self.band_2_min, width=10).grid(row=2, column=1, padx=5, pady=2)
        ttk.Entry(b_frame, textvariable=self.band_2_max, width=10).grid(row=2, column=2, padx=5, pady=2)
        
        ttk.Label(b_frame, text="Band 3 Limit:").grid(row=3, column=0, sticky="w", pady=2)
        ttk.Entry(b_frame, textvariable=self.band_3_min, width=10).grid(row=3, column=1, padx=5, pady=2)
        ttk.Entry(b_frame, textvariable=self.band_3_max, width=10).grid(row=3, column=2, padx=5, pady=2)
        
        ttk.Label(b_frame, text="Band 4 Limit:").grid(row=4, column=0, sticky="w", pady=2)
        ttk.Entry(b_frame, textvariable=self.band_4_min, width=10).grid(row=4, column=1, padx=5, pady=2)
        ttk.Entry(b_frame, textvariable=self.band_4_max, width=10).grid(row=4, column=2, padx=5, pady=2)
        
        ttk.Label(b_frame, text="Band 5 (Active):", font=("TkDefaultFont", 9, "bold")).grid(row=5, column=0, sticky="w", pady=2)
        ttk.Entry(b_frame, textvariable=self.band_5_min, width=10).grid(row=5, column=1, padx=5, pady=2)
        ttk.Label(b_frame, text="Infinite (∞)", font=("TkDefaultFont", 10, "italic"), foreground="gray").grid(row=5, column=2, padx=5, pady=2, sticky="w")

        # Risk Management Settings Frame
        r_frame = ttk.LabelFrame(self.root, text=" Risk Management Settings ", padding=10)
        r_frame.pack(fill="x", padx=15, pady=5)
        
        ttk.Label(r_frame, text="Profit Target (Ticks):").grid(row=0, column=0, sticky="w", pady=5)
        ttk.Entry(r_frame, textvariable=self.profit_target_ticks, width=10).grid(row=0, column=1, padx=10, sticky="w")
        self.lbl_profit_currency = ttk.Label(r_frame, text="($0.00)")
        self.lbl_profit_currency.grid(row=0, column=2, sticky="w")
        
        ttk.Label(r_frame, text="Trailing Stop (Ticks):").grid(row=1, column=0, sticky="w", pady=5)
        ttk.Entry(r_frame, textvariable=self.trailing_stop_ticks, width=10).grid(row=1, column=1, padx=10, sticky="w")
        self.lbl_stop_currency = ttk.Label(r_frame, text="($0.00)")
        self.lbl_stop_currency.grid(row=1, column=2, sticky="w")
        
        ttk.Label(r_frame, text="Hard Stop (Ticks):").grid(row=2, column=0, sticky="w", pady=5)
        ttk.Entry(r_frame, textvariable=self.hard_stop_ticks, width=10).grid(row=2, column=1, padx=10, sticky="w")
        self.lbl_hard_stop_currency = ttk.Label(r_frame, text="($0.00)")
        self.lbl_hard_stop_currency.grid(row=2, column=2, sticky="w")
        
        # New Cooldown Selection Options Input Layout
        ttk.Label(r_frame, text="Entry Cooldown (Mins):", font=("TkDefaultFont", 9, "bold")).grid(row=3, column=0, sticky="w", pady=5)
        ttk.Entry(r_frame, textvariable=self.entry_cooldown_mins, width=10).grid(row=3, column=1, padx=10, sticky="w")

        self.profit_target_ticks.trace_add("write", self.update_monetary_values)
        self.trailing_stop_ticks.trace_add("write", self.update_monetary_values)
        self.hard_stop_ticks.trace_add("write", self.update_monetary_values)

        btn_frame = ttk.Frame(self.root, padding=10)
        btn_frame.pack(fill="x", padx=15, pady=5)
        
        ttk.Button(btn_frame, text="Save Settings", command=self.save_settings_to_json).pack(side="right", padx=5)
        ttk.Button(btn_frame, text="Reset Defaults", command=self.reset_defaults).pack(side="right", padx=5)

    def on_market_change(self, event=None):
        market = self.selected_market.get()
        if market in self.contracts:
            specs = self.contracts[market]
            self.lbl_tick_size.config(text=f"Tick Size: {specs['TickSize']}")
            self.lbl_tick_val.config(text=f"Tick Value: ${specs['TickValue']:.2f} USD")
            self.update_monetary_values()

    def update_monetary_values(self, *args):
        market = self.selected_market.get()
        if market not in self.contracts:
            return
        tick_val = self.contracts[market]["TickValue"]
        try:
            pt_ticks = self.profit_target_ticks.get()
            self.lbl_profit_currency.config(text=f"(${pt_ticks * tick_val:.2f})")
        except tk.TclError:
            self.lbl_profit_currency.config(text="($-- )")
        try:
            st_ticks = self.trailing_stop_ticks.get()
            self.lbl_stop_currency.config(text=f"(${st_ticks * tick_val:.2f})")
        except tk.TclError:
            self.lbl_stop_currency.config(text="($-- )")
        try:
            hs_ticks = self.hard_stop_ticks.get()
            self.lbl_hard_stop_currency.config(text=f"(${hs_ticks * tick_val:.2f})")
        except tk.TclError:
            self.lbl_hard_stop_currency.config(text="($-- )")

    def save_settings_to_json(self):
        market = self.selected_market.get()
        if not market:
            messagebox.showwarning("Warning", "Please select a market before saving.")
            return
        try:
            config_data = {
                "SelectedMarket": market,
                "Month": self.contracts[market]["Month"],
                "TickSize": self.contracts[market]["TickSize"],
                "TickValue": self.contracts[market]["TickValue"],
                "Strategy": {
                    "BreakoutLookbackMinutes": self.breakout_lookback.get()
                },
                "Execution": {
                    "ProfitTargetTicks": self.profit_target_ticks.get(),
                    "TrailingStopTicks": self.trailing_stop_ticks.get(),
                    "HardStopTicks": self.hard_stop_ticks.get(),
                    "EntryCooldownMinutes": self.entry_cooldown_mins.get()  # Dump configuration node parameters
                },
                "Bands": {
                    "Band1_Min": self.band_1_min.get(),
                    "Band1_Max": self.band_1_max.get(),
                    "Band2_Min": self.band_2_min.get(),
                    "Band2_Max": self.band_2_max.get(),
                    "Band3_Min": self.band_3_min.get(),
                    "Band3_Max": self.band_3_max.get(),
                    "Band4_Min": self.band_4_min.get(),
                    "Band4_Max": self.band_4_max.get(),
                    "Band5_Min": self.band_5_min.get()
                }
            }
            with open(JSON_PATH, "w") as jf:
                json.dump(config_data, jf, indent=4)
            messagebox.showinfo("Success", f"Configuration successfully saved to:\n{JSON_PATH}")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to save settings: {str(e)}")

    def load_settings_from_json(self):
        try:
            with open(JSON_PATH, "r") as jf:
                data = json.load(jf)
            market = data.get("SelectedMarket")
            if market in self.contracts:
                self.selected_market.set(market)
                self.on_market_change()
            s_data = data.get("Strategy", {})
            self.breakout_lookback.set(s_data.get("BreakoutLookbackMinutes", 120))
            
            e_data = data.get("Execution", {})
            self.profit_target_ticks.set(e_data.get("ProfitTargetTicks", 20))
            self.trailing_stop_ticks.set(e_data.get("TrailingStopTicks", 10))
            self.hard_stop_ticks.set(e_data.get("HardStopTicks", 15))
            self.entry_cooldown_mins.set(e_data.get("EntryCooldownMinutes", 10))  # Reload parameters from file map
            
            b_data = data.get("Bands", {})
            self.band_1_min.set(b_data.get("Band1_Min", 0.0))
            self.band_1_max.set(b_data.get("Band1_Max", 1.5))
            self.band_2_min.set(b_data.get("Band2_Min", 1.5))
            self.band_2_max.set(b_data.get("Band2_Max", 3.0))
            self.band_3_min.set(b_data.get("Band3_Min", 3.0))
            self.band_3_max.set(b_data.get("Band3_Max", 4.5))
            self.band_4_min.set(b_data.get("Band4_Min", 4.5))
            self.band_4_max.set(b_data.get("Band4_Max", 6.0))
            self.band_5_min.set(b_data.get("Band5_Min", 7.6))
            
            self.update_monetary_values()
        except Exception as e:
            print(f"Notice: Initial configuration mapping skipped: {e}")

    def reset_defaults(self):
        self.breakout_lookback.set(120)
        self.profit_target_ticks.set(20)
        self.trailing_stop_ticks.set(10)
        self.hard_stop_ticks.set(15)
        self.entry_cooldown_mins.set(10)
        self.band_1_min.set(0.0)
        self.band_1_max.set(1.5)
        self.band_2_min.set(1.5)
        self.band_2_max.set(3.0)
        self.band_3_min.set(3.0)
        self.band_3_max.set(4.5)
        self.band_4_min.set(4.5)
        self.band_4_max.set(6.0)
        self.band_5_min.set(7.6)
        self.update_monetary_values()

if __name__ == "__main__":
    root = tk.Tk()
    app = ScalperConfigGUI(root)
    root.mainloop()