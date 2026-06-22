import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext
import pandas as pd

# Define standard headers for files that are missing them
TAS_DEFAULT_HEADERS = ["Date", "Time", "Traded Volume", "Traded Price", "Hit or Take"]
BESTS_DEFAULT_HEADERS = ["Time", "Bid Volume", "Bid Price", "Ask Price", "Ask Volume"]


def detect_has_header(file_path):
    """
    Robustly determines if a CSV file starts with a header row or raw data.
    """
    try:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            first_line = f.readline().strip()
        if not first_line:
            return False
        parts = first_line.split(",")
        if len(parts) == 0:
            return False
        first_item = parts[0].strip()
        has_letters = any(c.isalpha() for c in first_item)
        has_digits = any(c.isdigit() for c in first_item)
        if has_letters and not has_digits:
            return True
        return False
    except Exception:
        return False


class MarketDataConverterApp:

    def __init__(self, root):
        self.root = root
        self.root.title("Market Data Expiry & Format Converter")
        self.root.geometry("750x650")
        self.root.minsize(650, 550)

        # ------------------ UI Layout ------------------
        header_label = tk.Label(
            root,
            text="Market Data Expiry & Format Converter",
            font=("Arial", 16, "bold"),
            fg="#2C3E50",
        )
        header_label.pack(pady=15)

        main_frame = tk.Frame(root)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=25, pady=5)

        form_frame = tk.Frame(main_frame)
        form_frame.pack(fill=tk.X, pady=10)
        form_frame.columnconfigure(1, weight=1)

        # 1. Root Input Directory Selection
        tk.Label(
            form_frame, text="Input Root Folder:", font=("Arial", 10, "bold")
        ).grid(row=0, column=0, sticky="w", pady=8, padx=5)
        self.root_dir_entry = tk.Entry(form_frame, font=("Arial", 10))
        self.root_dir_entry.grid(row=0, column=1, sticky="ew", pady=8, padx=5)
        tk.Button(
            form_frame,
            text="Browse...",
            font=("Arial", 9),
            command=self.browse_root_dir,
        ).grid(row=0, column=2, pady=8, padx=5)

        # 2. CSV Output Directory Selection
        tk.Label(
            form_frame, text="CSV Output Path:", font=("Arial", 10, "bold")
        ).grid(row=1, column=0, sticky="w", pady=8, padx=5)
        self.csv_dir_entry = tk.Entry(form_frame, font=("Arial", 10))
        self.csv_dir_entry.grid(row=1, column=1, sticky="ew", pady=8, padx=5)
        tk.Button(
            form_frame,
            text="Browse...",
            font=("Arial", 9),
            command=self.browse_csv_dir,
        ).grid(row=1, column=2, pady=8, padx=5)

        # 3. Parquet Output Directory Selection
        tk.Label(
            form_frame, text="Parquet Output Path:", font=("Arial", 10, "bold")
        ).grid(row=2, column=0, sticky="w", pady=8, padx=5)
        self.parquet_dir_entry = tk.Entry(form_frame, font=("Arial", 10))
        self.parquet_dir_entry.grid(row=2, column=1, sticky="ew", pady=8, padx=5)
        tk.Button(
            form_frame,
            text="Browse...",
            font=("Arial", 9),
            command=self.browse_parquet_dir,
        ).grid(row=2, column=2, pady=8, padx=5)

        # 4. New Expiry Code Entry Box
        tk.Label(
            form_frame,
            text="New Expiry (e.g., Jul26):",
            font=("Arial", 10, "bold"),
        ).grid(row=3, column=0, sticky="w", pady=8, padx=5)
        self.expiry_entry = tk.Entry(form_frame, font=("Arial", 10))
        self.expiry_entry.grid(row=3, column=1, sticky="ew", pady=8, padx=5)

        # Action Execution Button
        self.process_btn = tk.Button(
            main_frame,
            text="Start Conversion Process",
            font=("Arial", 12, "bold"),
            bg="#27AE60",
            fg="white",
            activebackground="#2ECC71",
            command=self.start_processing_thread,
        )
        self.process_btn.pack(pady=20)

        # Real-time Logger Terminal Window
        log_frame = tk.LabelFrame(
            main_frame, text="Execution Log", font=("Arial", 10, "bold")
        )
        log_frame.pack(fill=tk.BOTH, expand=True, pady=5)

        self.log_text = scrolledtext.ScrolledText(
            log_frame, font=("Courier New", 9), bg="#F8F9F9", fg="#2C3E50"
        )
        self.log_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

    def browse_root_dir(self):
        path = filedialog.askdirectory()
        if path:
            self.root_dir_entry.delete(0, tk.END)
            self.root_dir_entry.insert(0, path)

    def browse_csv_dir(self):
        path = filedialog.askdirectory()
        if path:
            self.csv_dir_entry.delete(0, tk.END)
            self.csv_dir_entry.insert(0, path)

    def browse_parquet_dir(self):
        path = filedialog.askdirectory()
        if path:
            self.parquet_dir_entry.delete(0, tk.END)
            self.parquet_dir_entry.insert(0, path)

    def log_message(self, message):
        self.log_text.insert(tk.END, message + "\n")
        self.log_text.see(tk.END)

    def start_processing_thread(self):
        input_root = self.root_dir_entry.get().strip()
        csv_out = self.csv_dir_entry.get().strip()
        parquet_out = self.parquet_dir_entry.get().strip()
        new_expiry = self.expiry_entry.get().strip()

        if not all([input_root, csv_out, parquet_out, new_expiry]):
            messagebox.showerror(
                "Error", "Please fill in all directory paths and the expiry code!"
            )
            return

        if not os.path.exists(input_root):
            messagebox.showerror("Error", "The chosen input root path does not exist!")
            return

        self.log_text.delete("1.0", tk.END)
        self.process_btn.config(state=tk.DISABLED, bg="#95A5A6")

        threading.Thread(
            target=self.process_folders,
            args=(input_root, csv_out, parquet_out, new_expiry),
            daemon=True,
        ).start()

    def process_folders(self, input_root, csv_out, parquet_out, new_expiry):
        try:
            self.log_message("[INFO] Commencing file inspection and conversion...")

            subfolders = [
                f.name
                for f in os.scandir(input_root)
                if f.is_dir() and f.name.startswith("MarketTaSData_")
            ]

            if not subfolders:
                self.log_message(
                    "[WARN] No folders matching pattern 'MarketTaSData_...' were detected."
                )
                self.reset_ui_button()
                return

            total_converted_files = 0

            for folder in sorted(subfolders):
                current_folder_path = os.path.join(input_root, folder)
                self.log_message(f"\nScanning folder: {folder}")

                all_files = os.listdir(current_folder_path)
                tas_files = [
                    f
                    for f in all_files
                    if f.startswith("TAS_") and f.lower().endswith(".csv")
                ]

                if not tas_files:
                    self.log_message("  -> No TAS_*.csv files found. Skipping.")
                    continue

                # Group TAS files by Contract Name (the part right after "TAS_")
                contract_groups = {}
                for tas_file in tas_files:
                    base_name = os.path.splitext(tas_file)[0]  # e.g., "TAS_MGC Dec25" or "TAS_MGC_Dec25"
                    parts = base_name.split("_", 1)
                    if len(parts) < 2:
                        continue
                    
                    contract_info = parts[1]  # e.g., "MGC Dec25" or "MGC_Dec25"
                    # Clean delimiters to extract the pure contract name token safely
                    clean_info = contract_info.replace("_", " ")
                    info_tokens = clean_info.split()
                    if not info_tokens:
                        continue
                    
                    contract_name = info_tokens[0]  # e.g., "MGC", "CL", "MNQ"
                    
                    if contract_name not in contract_groups:
                        contract_groups[contract_name] = []
                    contract_groups[contract_name].append(tas_file)

                # Process each distinct contract independently
                for contract_name, files_in_group in contract_groups.items():
                    self.log_message(f"  • Processing Contract: {contract_name}")
                    
                    # If multiple expiries exist for this contract, pick the largest TAS file
                    largest_tas_file = None
                    max_size = -1
                    
                    for tas_file in files_in_group:
                        full_file_path = os.path.join(current_folder_path, tas_file)
                        file_size = os.path.getsize(full_file_path)
                        if file_size > max_size:
                            max_size = file_size
                            largest_tas_file = tas_file

                    if not largest_tas_file:
                        continue

                    self.log_message(
                        f"    -> Selected largest file for {contract_name}: '{largest_tas_file}' ({max_size:,} bytes)"
                    )

                    # Determine the exact matching Bests file string based on the selected TAS file's remainder
                    name_without_ext = os.path.splitext(largest_tas_file)[0]
                    contract_expiry_str = name_without_ext.split("_", 1)[1]  # e.g., "MGC Dec25"

                    bests_file_name = f"Bests_{contract_expiry_str}.csv"
                    bests_full_path = os.path.join(current_folder_path, bests_file_name)

                    # Setup destination folders
                    target_csv_dir = os.path.join(csv_out, folder)
                    target_parquet_dir = os.path.join(parquet_out, folder)
                    os.makedirs(target_csv_dir, exist_ok=True)
                    os.makedirs(target_parquet_dir, exist_ok=True)

                    # Format the output names to map cleanly to the new requested expiry format
                    new_tas_base = f"TAS_{contract_name} {new_expiry}"
                    new_bests_base = f"Bests_{contract_name} {new_expiry}"

                    # --- 1. Process Selected TAS File ---
                    tas_input_path = os.path.join(current_folder_path, largest_tas_file)
                    try:
                        tas_has_header = detect_has_header(tas_input_path)
                        if tas_has_header:
                            df_tas = pd.read_csv(tas_input_path)
                        else:
                            df_tas = pd.read_csv(tas_input_path, header=None)
                            if len(df_tas.columns) == len(TAS_DEFAULT_HEADERS):
                                df_tas.columns = TAS_DEFAULT_HEADERS
                            else:
                                df_tas.columns = [f"Column_{i}" for i in range(len(df_tas.columns))]

                        # Save CSV
                        df_tas.to_csv(
                            os.path.join(target_csv_dir, f"{new_tas_base}.csv"),
                            header=True,
                            index=False,
                        )

                        # Fix mixed types for Parquet
                        for col in df_tas.columns:
                            if df_tas[col].dtype == "object":
                                df_tas[col] = df_tas[col].apply(
                                    lambda x: str(x) if pd.notnull(x) else x
                                )

                        df_tas.columns = df_tas.columns.astype(str)
                        df_tas.to_parquet(
                            os.path.join(target_parquet_dir, f"{new_tas_base}.parquet")
                        )

                        self.log_message(f"      [✓] Converted TAS to: {new_tas_base}.csv/.parquet")
                        total_converted_files += 1
                    except Exception as ex:
                        self.log_message(f"      [X] Error converting TAS file ({largest_tas_file}): {str(ex)}")

                    # --- 2. Process Matching Bests File ---
                    if os.path.exists(bests_full_path):
                        try:
                            bests_has_header = detect_has_header(bests_full_path)
                            if bests_has_header:
                                df_bests = pd.read_csv(bests_full_path)
                            else:
                                df_bests = pd.read_csv(bests_full_path, header=None)
                                if len(df_bests.columns) == len(BESTS_DEFAULT_HEADERS):
                                    df_bests.columns = BESTS_DEFAULT_HEADERS
                                else:
                                    df_bests.columns = [f"Column_{i}" for i in range(len(df_bests.columns))]

                            # Save CSV
                            df_bests.to_csv(
                                os.path.join(target_csv_dir, f"{new_bests_base}.csv"),
                                header=True,
                                index=False,
                            )

                            # Fix mixed types for Parquet
                            for col in df_bests.columns:
                                if df_bests[col].dtype == "object":
                                    df_bests[col] = df_bests[col].apply(
                                        lambda x: str(x) if pd.notnull(x) else x
                                    )

                            df_bests.columns = df_bests.columns.astype(str)
                            df_bests.to_parquet(
                                os.path.join(target_parquet_dir, f"{new_bests_base}.parquet")
                            )

                            self.log_message(f"      [✓] Converted Bests to: {new_bests_base}.csv/.parquet")
                            total_converted_files += 1
                        except Exception as ex:
                            self.log_message(f"      [X] Error converting Bests file ({bests_file_name}): {str(ex)}")
                    else:
                        self.log_message(f"      [!] Warning: Matching file '{bests_file_name}' not found.")

            self.log_message(f"\n[FINISHED] Process completed. Converted {total_converted_files} file(s).")
            messagebox.showinfo("Success", f"Successfully converted {total_converted_files} file dataset pairs!")

        except Exception as e:
            self.log_message(f"\n[FATAL ERROR] Operation failed: {str(e)}")
            messagebox.showerror("Execution Error", f"An error occurred: {str(e)}")
        finally:
            self.reset_ui_button()

    def reset_ui_button(self):
        self.root.after(
            0,
            lambda: self.process_btn.config(
                state=tk.NORMAL, bg="#27AE60", text="Start Conversion Process"
            ),
        )


if __name__ == "__main__":
    app_root = tk.Tk()
    app = MarketDataConverterApp(app_root)
    app_root.mainloop()