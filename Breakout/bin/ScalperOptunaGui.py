import tkinter as tk
from tkinter import ttk, messagebox
import json
import os
import subprocess
import sys

# Hardcoded absolute paths ensuring there is zero path confusion inside the environment
OPTUNA_CONFIG_PATH = r"C:\Code\Breakout\JSON\optuna_config.json"
USER_CONFIG_PATH = r"C:\Code\Breakout\JSON\config.json"
CONTROL_PATH = r"C:\Code\Breakout\JSON\run_control.json"
ENGINE_SCRIPT_PATH = r"C:\Code\Breakout\bin\ScalperBacktestEngine.py"

class OptunaMatrixGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("MECORA Institutional Flow Matrix")
        self.root.geometry("650x600") 
        self.root.resizable(False, False)
        
        os.makedirs(os.path.dirname(OPTUNA_CONFIG_PATH), exist_ok=True)
        
        self.optuna_config = self.load_optuna_config()
        self.user_config = self.load_user_config()
        self.engine_process = None
        self.is_paused = False
        
        self.set_control_state("stopped")
        self.create_widgets()

    def load_optuna_config(self):
        default_config = {
            "BreakoutLookbackMinutes": {"min": 10, "max": 300, "default": 120},
            "ProfitTargetTicks": {"min": 10, "max": 150, "default": 50},
            "TrailingStopTicks": {"min": 5, "max": 50, "default": 10},
            "HardStopTicks": {"min": 5, "max": 50, "default": 15},
            "EntryCooldownMinutes": {"min": 1, "max": 60, "default": 10},
            "Band5_Min": {"min": 1.0, "max": 25.0, "default": 7.6},
            "Trials": 100
        }
        if os.path.exists(OPTUNA_CONFIG_PATH):
            try:
                with open(OPTUNA_CONFIG_PATH, 'r') as f:
                    loaded = json.load(f)
                    for k in default_config.keys():
                        if k in loaded:
                            default_config[k] = loaded[k]
            except Exception as e:
                print(f"Error loading optuna_config.json: {e}")
        return default_config

    def load_user_config(self):
        user_defaults = {
            "BreakoutLookbackMinutes": 120,
            "ProfitTargetTicks": 50,
            "TrailingStopTicks": 10,
            "HardStopTicks": 15,
            "EntryCooldownMinutes": 10,
            "Band5_Min": 7.6
        }
        if os.path.exists(USER_CONFIG_PATH):
            try:
                with open(USER_CONFIG_PATH, 'r') as f:
                    self.raw_user_config = json.load(f)
                    
                    strat = self.raw_user_config.get("Strategy", {})
                    user_defaults["BreakoutLookbackMinutes"] = strat.get("BreakoutLookbackMinutes", user_defaults["BreakoutLookbackMinutes"])
                    
                    exe = self.raw_user_config.get("Execution", {})
                    user_defaults["ProfitTargetTicks"] = exe.get("ProfitTargetTicks", user_defaults["ProfitTargetTicks"])
                    user_defaults["TrailingStopTicks"] = exe.get("TrailingStopTicks", user_defaults["TrailingStopTicks"])
                    user_defaults["HardStopTicks"] = exe.get("HardStopTicks", user_defaults["HardStopTicks"])
                    user_defaults["EntryCooldownMinutes"] = exe.get("EntryCooldownMinutes", user_defaults["EntryCooldownMinutes"])
                    
                    bands = self.raw_user_config.get("Bands", {})
                    user_defaults["Band5_Min"] = bands.get("Band5_Min", user_defaults["Band5_Min"])
            except Exception as e:
                print(f"Error loading config.json: {e}")
        else:
            self.raw_user_config = {}
        return user_defaults

    def set_control_state(self, state):
        with open(CONTROL_PATH, 'w') as f:
            json.dump({"status": state}, f)

    def create_widgets(self):
        main_frame = ttk.Frame(self.root, padding="20")
        main_frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(main_frame, text="Parameter Matrix Node", font=('Segoe UI', 10, 'bold')).grid(row=0, column=0, padx=10, pady=10, sticky='w')
        ttk.Label(main_frame, text="Current Default", font=('Segoe UI', 10, 'bold')).grid(row=0, column=1, padx=10, pady=10)
        ttk.Label(main_frame, text="Min Search Limit", font=('Segoe UI', 10, 'bold')).grid(row=0, column=2, padx=10, pady=10)
        ttk.Label(main_frame, text="Max Search Limit", font=('Segoe UI', 10, 'bold')).grid(row=0, column=3, padx=10, pady=10)

        self.vars = {}
        self.default_vars = {}
        row = 1
        
        params_list = ["BreakoutLookbackMinutes", "ProfitTargetTicks", "TrailingStopTicks", "HardStopTicks", "EntryCooldownMinutes", "Band5_Min"]
        
        for param in params_list:
            ttk.Label(main_frame, text=param, font=('Segoe UI', 10)).grid(row=row, column=0, sticky='w', pady=8, padx=10)
            
            current_val = self.user_config.get(param, self.optuna_config.get(param, {}).get("default", 0))
            min_default = self.optuna_config.get(param, {}).get("min", 1)
            max_default = self.optuna_config.get(param, {}).get("max", 50)
            
            # Secure accurate precision definitions depending on data parameter types
            if param == "Band5_Min":
                def_var = tk.DoubleVar(value=float(current_val))
                min_var = tk.DoubleVar(value=float(min_default))
                max_var = tk.DoubleVar(value=float(max_default))
            else:
                def_var = tk.IntVar(value=int(current_val))
                min_var = tk.IntVar(value=int(min_default))
                max_var = tk.IntVar(value=int(max_default))
                
            ttk.Entry(main_frame, textvariable=def_var, width=14, foreground="blue").grid(row=row, column=1, padx=10)
            ttk.Entry(main_frame, textvariable=min_var, width=14).grid(row=row, column=2, padx=10)
            ttk.Entry(main_frame, textvariable=max_var, width=14).grid(row=row, column=3, padx=10)
            
            self.default_vars[param] = def_var
            self.vars[param] = {"min": min_var, "max": max_var}
            row += 1

        ttk.Separator(main_frame, orient='horizontal').grid(row=row, column=0, columnspan=4, sticky='ew', pady=20)
        row += 1

        ttk.Label(main_frame, text="Total Optuna Trials Allocation:", font=('Segoe UI', 10, 'bold')).grid(row=row, column=0, sticky='w', padx=10)
        self.trials_var = tk.IntVar(value=self.optuna_config.get("Trials", 100))
        ttk.Entry(main_frame, textvariable=self.trials_var, width=14).grid(row=row, column=2, padx=10)
        row += 1

        btn_frame = ttk.Frame(main_frame)
        btn_frame.grid(row=row, column=0, columnspan=4, pady=25)
        
        self.start_btn = tk.Button(btn_frame, text="Save & START SEARCH", bg="#4CAF50", fg="white", font=('Segoe UI', 10, 'bold'), width=20, command=self.save_and_run)
        self.start_btn.pack(side=tk.LEFT, padx=10)

        self.pause_btn = tk.Button(btn_frame, text="PAUSE", bg="#FFC107", fg="black", font=('Segoe UI', 10, 'bold'), width=10, state=tk.DISABLED, command=self.toggle_pause)
        self.pause_btn.pack(side=tk.LEFT, padx=10)

        self.stop_btn = tk.Button(btn_frame, text="STOP", bg="#F44336", fg="white", font=('Segoe UI', 10, 'bold'), width=10, state=tk.DISABLED, command=self.stop_run)
        self.stop_btn.pack(side=tk.LEFT, padx=10)

    def save_config(self):
        new_optuna_config = {}
        try:
            for param, bound_vars in self.vars.items():
                is_float = (param == "Band5_Min")
                new_optuna_config[param] = {
                    "min": float(bound_vars["min"].get()) if is_float else int(bound_vars["min"].get()), 
                    "max": float(bound_vars["max"].get()) if is_float else int(bound_vars["max"].get()),
                    "default": float(self.default_vars[param].get()) if is_float else int(self.default_vars[param].get())
                }
            new_optuna_config["Trials"] = self.trials_var.get()
            
            with open(OPTUNA_CONFIG_PATH, 'w') as f:
                json.dump(new_optuna_config, f, indent=4)
                
            self.raw_user_config.setdefault("Strategy", {})
            self.raw_user_config["Strategy"]["BreakoutLookbackMinutes"] = int(self.default_vars["BreakoutLookbackMinutes"].get())
            
            self.raw_user_config.setdefault("Execution", {})
            self.raw_user_config["Execution"]["ProfitTargetTicks"] = int(self.default_vars["ProfitTargetTicks"].get())
            self.raw_user_config["Execution"]["TrailingStopTicks"] = int(self.default_vars["TrailingStopTicks"].get())
            self.raw_user_config["Execution"]["HardStopTicks"] = int(self.default_vars["HardStopTicks"].get())
            self.raw_user_config["Execution"]["EntryCooldownMinutes"] = int(self.default_vars["EntryCooldownMinutes"].get())
            
            self.raw_user_config.setdefault("Bands", {})
            self.raw_user_config["Bands"]["Band5_Min"] = float(self.default_vars["Band5_Min"].get())
            
            with open(USER_CONFIG_PATH, 'w') as f:
                json.dump(self.raw_user_config, f, indent=4)
                
            return True
        except Exception as e:
            messagebox.showerror("Error", f"Failed to save configs: {str(e)}")
            return False

    def save_and_run(self):
        if self.save_config():
            self.set_control_state("running")
            self.is_paused = False
            
            self.start_btn.config(state=tk.DISABLED, bg="grey")
            self.pause_btn.config(state=tk.NORMAL, text="PAUSE", bg="#FFC107")
            self.stop_btn.config(state=tk.NORMAL)
            
            print("\n[+] Launching MECORA Matrix Engine optimization phase...")
            if os.name == 'nt':
                cmd_command = ["cmd.exe", "/K", sys.executable, ENGINE_SCRIPT_PATH]
                self.engine_process = subprocess.Popen(cmd_command, creationflags=subprocess.CREATE_NEW_CONSOLE)
            else:
                self.engine_process = subprocess.Popen([sys.executable, ENGINE_SCRIPT_PATH])

    def toggle_pause(self):
        if self.is_paused:
            self.set_control_state("running")
            self.pause_btn.config(text="PAUSE", bg="#FFC107")
            self.is_paused = False
        else:
            self.set_control_state("paused")
            self.pause_btn.config(text="RESUME", bg="#8BC34A")
            self.is_paused = True

    def stop_run(self):
        self.set_control_state("stopped")
        self.start_btn.config(state=tk.NORMAL, bg="#4CAF50")
        self.pause_btn.config(state=tk.DISABLED, text="PAUSE", bg="#FFC107")
        self.stop_btn.config(state=tk.DISABLED)

if __name__ == "__main__":
    root = tk.Tk()
    app = OptunaMatrixGUI(root)
    root.mainloop()
