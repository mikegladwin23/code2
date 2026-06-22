import tkinter as tk
from tkinter import ttk, messagebox
import analyzer

class DataAnalyzerGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("Market Breakout Data Analyzer")
        self.root.geometry("950x550")
        
        # --- Parameter Input Frame ---
        input_frame = ttk.LabelFrame(root, text=" Parameters ", padding=15)
        input_frame.pack(fill="x", padx=15, pady=15)
        
        # Contract Dropdown Selection Menu
        ttk.Label(input_frame, text="Select Contract:").grid(row=0, column=0, sticky="w", padx=5)
        self.contract_var = tk.StringVar()
        self.contract_cb = ttk.Combobox(input_frame, textvariable=self.contract_var, state="readonly", width=18)
        self.contract_cb.grid(row=0, column=1, padx=5, pady=5)
        
        # Lookback Period Setup
        ttk.Label(input_frame, text="Lookback Period (Bars):").grid(row=0, column=2, sticky="w", padx=5)
        self.lookback_entry = ttk.Entry(input_frame, width=12)
        self.lookback_entry.insert(0, "20")
        self.lookback_entry.grid(row=0, column=3, padx=5, pady=5)
        
        # Trailing Stop Ticks Count Configuration
        ttk.Label(input_frame, text="Trailing Stop (Ticks):").grid(row=1, column=0, sticky="w", padx=5)
        self.ticks_entry = ttk.Entry(input_frame, width=12)
        self.ticks_entry.insert(0, "4")
        self.ticks_entry.grid(row=1, column=1, padx=5, pady=5)
        
        # Execution Button
        self.run_btn = ttk.Button(input_frame, text="Run Analysis", command=self.execute_analysis)
        self.run_btn.grid(row=1, column=3, padx=5, pady=5, sticky="e")
        
        # --- Results Table Grid Layout ---
        results_frame = ttk.LabelFrame(root, text=" Trade Performance Logs ", padding=10)
        results_frame.pack(fill="both", expand=True, padx=15, pady=15)
        
        columns = ("date_tested", "entry_time", "exit_time", "max_onside", "bar_size")
        self.tree = ttk.Treeview(results_frame, columns=columns, show="headings")
        
        self.tree.heading("date_tested", text="Date Tested")
        self.tree.heading("entry_time", text="Entry Time (HH:MM:SS)")
        self.tree.heading("exit_time", text="Exit Time (HH:MM:SS)")
        self.tree.heading("max_onside", text="Max Onside Amt")
        self.tree.heading("bar_size", text="Signal Bar Size")
        
        self.tree.column("date_tested", width=130, anchor="center")
        self.tree.column("entry_time", width=180, anchor="center")
        self.tree.column("exit_time", width=180, anchor="center")
        self.tree.column("max_onside", width=130, anchor="center")
        self.tree.column("bar_size", width=130, anchor="center")
        
        scrollbar = ttk.Scrollbar(results_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        
        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        
        self.populate_contracts()

    def populate_contracts(self):
        try:
            contracts = analyzer.get_available_contracts()
            if contracts:
                self.contract_cb['values'] = contracts
                self.contract_cb.current(0)
            else:
                messagebox.showwarning("Data Warning", "No matching data files were located in the Parquet directory.")
        except Exception as e:
            messagebox.showerror("Initialization Error", f"Could not map data directory targets:\n{str(e)}")

    def execute_analysis(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
            
        contract = self.contract_var.get()
        try:
            lookback = int(self.lookback_entry.get())
            trailing_ticks = int(self.ticks_entry.get())
        except ValueError:
            messagebox.showerror("Input Error", "Lookback and Trailing Stop input parameters must be integers.")
            return
            
        if not contract:
            messagebox.showwarning("Input Error", "Please select a target contract code to scan.")
            return
            
        self.run_btn.config(state="disabled")
        self.root.update_idletasks()
        
        try:
            df_results = analyzer.run_backtest(contract, lookback, trailing_ticks)
            
            if df_results.empty:
                messagebox.showinfo("No Results", "No failed breakout trades detected matching these criteria.")
            else:
                for _, row in df_results.iterrows():
                    self.tree.insert("", "end", values=(
                        row["Date_Tested"],
                        row["Entry_Time"],
                        row["Exit_Time"],
                        f"{row['Max_Onside_Amount']:.2f}",
                        f"{row['Opened_Bar_Tick_Size']:.2f}"
                    ))
                
                saved_path = analyzer.save_backtest_results(df_results, contract, lookback, trailing_ticks)
                messagebox.showinfo("Analysis Complete", f"Backtest compiled successfully!\n\nResults saved to:\n{saved_path}")
                
        except Exception as e:
            messagebox.showerror("Runtime Error", f"An internal tracking fault occurred:\n{str(e)}")
        finally:
            self.run_btn.config(state="normal")

if __name__ == "__main__":
    root = tk.Tk()
    app = DataAnalyzerGUI(root)
    root.mainloop()