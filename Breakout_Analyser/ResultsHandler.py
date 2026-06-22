import os
import sys
import tkinter as tk
from tkinter import filedialog, messagebox
import numpy as np
import pandas as pd
import openpyxl


def extract_contract_code(file_path, available_products):
    """Detects the 3-letter contract code from the folder name prefix or filename."""
    folder_name = os.path.basename(os.path.dirname(file_path))
    if len(folder_name) >= 3:
        prefix = folder_name[:3].upper()
        if prefix in available_products:
            return prefix

    for prod in available_products:
        if folder_name.upper().startswith(prod.upper()):
            return prod

    file_name = os.path.basename(file_path)
    if len(file_name) >= 3:
        prefix = file_name[:3].upper()
        if prefix in available_products:
            return prefix

    for prod in available_products:
        if file_name.upper().startswith(prod.upper()) or prod.upper() in file_name.upper():
            return prod

    return None


def process_trading_data(input_file, output_file, status_callback):
    """Processes trading data according to rules.

    Summary sheet uses Ticks from Max_Onside_Amount, other sheets use basis
    points.
    """
    try:
        # --- LOAD CONTRACT SPECIFICATIONS WITH MULTIPLE FALLBACKS ---
        status_callback("Loading ContractSpecs.csv...")
        
        potential_specs_paths = []
        if '__file__' in locals():
            potential_specs_paths.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ContractSpecs.csv"))
        potential_specs_paths.append(os.path.join(os.getcwd(), "ContractSpecs.csv"))
        potential_specs_paths.append(os.path.join(os.path.dirname(input_file), "ContractSpecs.csv"))
        potential_specs_paths.append(os.path.join(os.path.dirname(os.path.dirname(input_file)), "ContractSpecs.csv"))
        potential_specs_paths.append(r"C:\Code\Breakout_Analyser\ContractSpecs.csv")
        
        specs_path = None
        for path in potential_specs_paths:
            if path and os.path.exists(path):
                specs_path = path
                break
                
        if not specs_path:
            searched_locations = "\n".join([f"- {p}" for p in potential_specs_paths if p])
            raise FileNotFoundError(
                f"Could not find 'ContractSpecs.csv'.\n\nLocations searched:\n{searched_locations}"
            )

        specs_df = pd.read_csv(specs_path)
        specs_df.columns = specs_df.columns.str.strip()
        specs_df['Product'] = specs_df['Product'].str.strip()
        available_products = list(specs_df['Product'].unique())

        # --- DETECT CONTRACT & TICK SIZE ---
        status_callback("Detecting contract type...")
        contract_code = extract_contract_code(input_file, available_products)
        
        if not contract_code:
            raise ValueError(
                f"Could not find a matching contract code from the folder name or filename.\n"
                f"Available contracts: {available_products}"
            )
        
        prod_row = specs_df[specs_df['Product'] == contract_code].iloc[0]
        tick_size = float(prod_row['TickSize'])

        # --- LOAD & CLEAN MAIN DATA ---
        status_callback(f"Loading data for contract {contract_code}...")
        df = pd.read_csv(input_file, sep=None, engine="python")
        df.columns = df.columns.str.strip()

        df["Opened_Bar_Tick_Size"] = pd.to_numeric(df["Opened_Bar_Tick_Size"], errors="coerce")
        df["Max_Onside_Amount"] = pd.to_numeric(df["Max_Onside_Amount"], errors="coerce")
        df = df.dropna(subset=["Opened_Bar_Tick_Size", "Max_Onside_Amount"])

        # Summary sheet uses Max_Onside_Amount converted to ticks
        df["Summary_Ticks_Integer"] = (df["Max_Onside_Amount"] / tick_size).round().astype(int)

        # Extract hour integer (0-23) from Entry_Time
        df["Hour"] = pd.to_numeric(df["Entry_Time"].str.strip().str.split(":").str[0], errors="coerce")
        df = df.dropna(subset=["Hour"])
        df["Hour"] = df["Hour"].astype(int)

        # Keep a clean copy of the original raw data structure in basis points
        original_state = df.copy().drop(columns=["Hour", "Summary_Ticks_Integer"])

        # --- PRE-PROCESSING FOR QUINTILE BANDS ---
        status_callback("Slicing 20% size blocks (Basis Points)...")
        df_sorted_tick = df.sort_values(by="Opened_Bar_Tick_Size", ascending=True).reset_index(drop=True)
        blocks = np.array_split(df_sorted_tick, 5)

        df_with_bands = []
        sheets_20_percent = {}
        band_ranges = {} # Keep track of min/max per band for headers

        for i, block in enumerate(blocks):
            band_num = i + 1
            block_copy = block.copy()
            block_copy["Band"] = band_num

            # Extract min and max values for the current band configuration
            min_bar = block_copy["Opened_Bar_Tick_Size"].min()
            max_bar = block_copy["Opened_Bar_Tick_Size"].max()
            band_ranges[band_num] = (min_bar, max_bar)

            block_sorted = block_copy.sort_values(by="Max_Onside_Amount", ascending=False).reset_index(drop=True)
            sheets_20_percent[str(band_num)] = block_sorted.drop(columns=["Hour", "Band", "Summary_Ticks_Integer"])
            df_with_bands.append(block_copy)

        # Recombine to build reference data matrix source for the summary calculation
        df_master = pd.concat(df_with_bands, ignore_index=True)

        # Establish bounds for grid rows using Max Onside Ticks
        max_ticks = int(df_master["Summary_Ticks_Integer"].max()) if len(df_master) > 0 else 0
        all_tick_levels = list(range(max_ticks + 1))
        recorded_hours = sorted(df_master["Hour"].unique())

        # Initialize the target excel workbook object
        wb = openpyxl.Workbook()
        
        # --- GENERATING THE NESTED SUMMARY SHEET ---
        status_callback("Building Summary Matrix sheet (Max Onside Ticks)...")
        ws_summary = wb.active
        ws_summary.title = "Summary"

        # Construct visual nested row structure manually
        ws_summary.cell(row=1, column=1, value="Ticks On Side %")
        ws_summary.cell(row=2, column=1, value="")
        
        # Format Top Level Categories
        ws_summary.cell(row=1, column=2, value="Band")
        ws_summary.merge_cells(start_row=1, start_column=2, end_row=1, end_column=11)
        
        if recorded_hours:
            ws_summary.cell(row=1, column=12, value="Hour")
            ws_summary.merge_cells(start_row=1, start_column=12, end_row=1, end_column=11 + (len(recorded_hours) * 2))

        # Adjust header row height to cleanly fit multi-line range titles
        ws_summary.row_dimensions[2].height = 28

        # Fill Subheaders and compute matrix math block metrics simultaneously
        matrix_data = {tick: [] for tick in all_tick_levels}
        
        col_idx = 2
        # 1. Compute for Bands 1 to 5
        for band in range(1, 6):
            min_b, max_b = band_ranges[band]
            range_label = f"({min_b} - {max_b})"

            # Set subheader values with wrapped line breaks for cleaner presentation
            cell_tot = ws_summary.cell(row=2, column=col_idx, value=f"{band} Total\n{range_label}")
            cell_cum = ws_summary.cell(row=2, column=col_idx+1, value=f"{band} Cum%\n{range_label}")
            cell_tot.alignment = openpyxl.styles.Alignment(wrap_text=True, horizontal="center")
            cell_cum.alignment = openpyxl.styles.Alignment(wrap_text=True, horizontal="center")
            
            band_df = df_master[df_master["Band"] == band]
            total_band_trades = len(band_df)
            running_count = 0
            
            for tick in all_tick_levels:
                count = len(band_df[band_df["Summary_Ticks_Integer"] == tick])
                running_count += count
                pct = (running_count / total_band_trades) * 100 if total_band_trades > 0 else 0.0
                matrix_data[tick].extend([count, f"{pct:.1f}%"])
            col_idx += 2

        # 2. Compute for Hours
        for hour in recorded_hours:
            ws_summary.cell(row=2, column=col_idx, value=f"{hour} Total").alignment = openpyxl.styles.Alignment(horizontal="center")
            ws_summary.cell(row=2, column=col_idx+1, value=f"{hour} Cum%").alignment = openpyxl.styles.Alignment(horizontal="center")
            
            hour_df = df_master[df_master["Hour"] == hour]
            total_hour_trades = len(hour_df)
            running_count = 0
            
            for tick in all_tick_levels:
                count = len(hour_df[hour_df["Summary_Ticks_Integer"] == tick])
                running_count += count
                pct = (running_count / total_hour_trades) * 100 if total_hour_trades > 0 else 0.0
                matrix_data[tick].extend([count, f"{pct:.1f}%"])
            col_idx += 2

        # Write formatted records sequentially down the rows
        for tick in all_tick_levels:
            ws_summary.append([tick] + matrix_data[tick])

        # --- WRITING GRANULAR DATA SHEETS (RETAINING BASIS POINTS) ---
        # Add Original state tab
        ws_orig = wb.create_sheet(title="Original_Data")
        ws_orig.append(list(original_state.columns))
        for r in original_state.itertuples(index=False):
            ws_orig.append(list(r))

        # Add 20% quintile tabs with Min/Max labels placed elegantly at the top
        status_callback("Writing 20% size blocks (Basis Points)...")
        for sheet_name, df_block in sheets_20_percent.items():
            ws_block = wb.create_sheet(title=sheet_name)
            
            # Extract bounds for the current active block worksheet context
            min_val, max_val = band_ranges[int(sheet_name)]
            
            # Place specific Range Metadata on Row 1
            ws_block.cell(row=1, column=1, value="Min Bar Size (BP):")
            ws_block.cell(row=1, column=2, value=min_val)
            ws_block.cell(row=1, column=3, value="Max Bar Size (BP):")
            ws_block.cell(row=1, column=4, value=max_val)
            
            # Append rows natively (will look for empty row 2 space, place headers on row 3)
            ws_block.append([]) 
            ws_block.append(list(df_block.columns))
            
            for r in df_block.itertuples(index=False):
                ws_block.append(list(r))

        # Add consolidated Hour tabs
        status_callback("Writing hourly blocks (Basis Points)...")
        grouped_hours = df_master.groupby("Hour")
        for hour in range(24):
            if hour in grouped_hours.groups:
                group_df = grouped_hours.get_group(hour)
                group_sorted = group_df.sort_values(by="Opened_Bar_Tick_Size", ascending=False).reset_index(drop=True)
                group_sorted = group_sorted.drop(columns=["Hour", "Band", "Summary_Ticks_Integer"])
                
                ws_hour = wb.create_sheet(title=f"Hour_{hour:02d}")
                ws_hour.append(list(group_sorted.columns))
                for r in group_sorted.itertuples(index=False):
                    ws_hour.append(list(r))

        # Save Workbook
        wb.save(output_file)
        status_callback(f"Done! ({contract_code} processed)")
        return True

    except Exception as e:
        status_callback("Error encountered.")
        messagebox.showerror("Error", f"An error occurred during processing:\n{str(e)}")
        return False


class TradingDataApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Trading Data File Processor")
        self.root.geometry("550x250")
        self.root.resizable(False, False)

        self.file_path = tk.StringVar()
        self.create_widgets()

    def create_widgets(self):
        instructions = tk.Label(
            self.root,
            text="Select your source CSV or Tab-Separated file to process:",
            font=("Arial", 10, "bold"),
        )
        instructions.pack(pady=(20, 10))

        file_frame = tk.Frame(self.root)
        file_frame.pack(fill="x", padx=20, pady=5)

        self.file_entry = tk.Entry(
            file_frame, textvariable=self.file_path, width=45, font=("Arial", 10)
        )
        self.file_entry.pack(side="left", padx=(0, 10), ipady=3)

        browse_btn = tk.Button(
            file_frame, text="Browse...", command=self.browse_file, width=10
        )
        browse_btn.pack(side="left")

        self.status_label = tk.Label(
            self.root, text="Status: Ready", fg="blue", font=("Arial", 9, "italic")
        )
        self.status_label.pack(pady=15)

        self.process_btn = tk.Button(
            self.root,
            text="Process Data",
            command=self.start_processing,
            bg="#4CAF50",
            fg="white",
            font=("Arial", 11, "bold"),
            width=20,
            height=2,
        )
        self.process_btn.pack(pady=(5, 20))

    def browse_file(self):
        filename = filedialog.askopenfilename(
            title="Select Trading Data File",
            filetypes=[
                ("CSV/Data Files", "*.csv *.txt *.tsv"),
                ("All Files", "*.*"),
            ],
        )
        if filename:
            self.file_path.set(filename)
            self.update_status("File selected. Ready to process.")

    def update_status(self, text):
        self.status_label.config(text=f"Status: {text}")
        self.root.update_idletasks()

    def start_processing(self):
        input_csv = self.file_path.get()

        if not input_csv:
            messagebox.showwarning("Warning", "Please select a file first!")
            return

        if not os.path.exists(input_csv):
            messagebox.showerror("Error", "The selected file path does not exist.")
            return

        self.process_btn.config(state="disabled")

        base_dir = os.path.dirname(input_csv)
        output_excel = os.path.join(base_dir, "processed_trading_workbook.xlsx")

        success = process_trading_data(input_csv, output_excel, self.update_status)
        self.process_btn.config(state="normal")

        if success:
            response = messagebox.askyesno(
                "Success",
                f"Workbook and Summary Matrix generated completely!\nSaved to:\n{output_excel}\n\nWould you like to open it now?",
            )
            if response:
                try:
                    if sys.platform == "win32":
                        os.startfile(output_excel)
                    elif sys.platform == "darwin":
                        os.system(f'open "{output_excel}"')
                    else:
                        os.system(f'xdg-open "{output_excel}"')
                except Exception:
                    pass


if __name__ == "__main__":
    root = tk.Tk()
    app = TradingDataApp(root)
    root.mainloop()