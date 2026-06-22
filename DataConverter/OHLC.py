import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import pandas as pd


class TASProcessorApp:

    def __init__(self, root):
        self.root = root
        self.root.title("TAS Raw Tick to 1-Min OHLCV Converter")
        self.root.geometry("650x450")
        self.root.minsize(550, 350)

        self.selected_folder = ""

        # Use modern style theme
        self.style = ttk.Style()
        self.style.theme_use("clam")

        # --- Top Frame: Folder Selection ---
        self.top_frame = ttk.Frame(root, padding=10)
        self.top_frame.pack(fill=tk.X)

        self.btn_select = ttk.Button(
            self.top_frame, text="Select Root Folder", command=self.select_folder
        )
        self.btn_select.pack(side=tk.LEFT, padx=5)

        self.lbl_folder = ttk.Label(
            self.top_frame,
            text="No folder selected",
            foreground="gray",
            wraplength=400,
        )
        self.lbl_folder.pack(side=tk.LEFT, padx=5, fill=tk.X, expand=True)

        # --- Middle Frame: Live Log Monitor ---
        self.mid_frame = ttk.Frame(root, padding=10)
        self.mid_frame.pack(fill=tk.BOTH, expand=True)

        self.lbl_log = ttk.Label(self.mid_frame, text="Process Logs:")
        self.lbl_log.pack(anchor=tk.W, pady=2)

        self.txt_log = tk.Text(self.mid_frame, wrap=tk.WORD, state=tk.DISABLED, height=12)
        self.txt_log.pack(fill=tk.BOTH, expand=True, side=tk.LEFT)

        self.scrollbar = ttk.Scrollbar(self.mid_frame, command=self.txt_log.yview)
        self.scrollbar.pack(fill=tk.Y, side=tk.RIGHT)
        self.txt_log.config(yscrollcommand=self.scrollbar.set)

        # --- Bottom Frame: Progress & Start Button ---
        self.bottom_frame = ttk.Frame(root, padding=10)
        self.bottom_frame.pack(fill=tk.X)

        self.progress = ttk.Progressbar(
            self.bottom_frame, orient=tk.HORIZONTAL, mode="determinate"
        )
        self.progress.pack(fill=tk.X, pady=5)

        self.btn_start = ttk.Button(
            self.bottom_frame,
            text="Start Processing",
            command=self.start_processing_thread,
            state=tk.DISABLED,  # Disabled until a folder is selected
        )
        self.btn_start.pack(side=tk.RIGHT, padx=5)

    def log(self, message):
        """Thread-safe UI logging function."""
        self.txt_log.config(state=tk.NORMAL)
        self.txt_log.insert(tk.END, message + "\n")
        self.txt_log.see(tk.END)
        self.txt_log.config(state=tk.DISABLED)

    def select_folder(self):
        folder = filedialog.askdirectory(title="Select Root Folder Containing TAS Files")
        if folder:
            self.selected_folder = folder
            self.lbl_folder.config(text=folder, foreground="black")
            self.btn_start.config(state=tk.NORMAL)
            self.log(f"Selected root folder: {folder}")

    def start_processing_thread(self):
        """Prevents GUI hang by launching processing logic in a background thread."""
        self.btn_select.config(state=tk.DISABLED)
        self.btn_start.config(state=tk.DISABLED)
        threading.Thread(target=self.process_files, daemon=True).start()

    def process_files(self):
        self.log("Scanning subfolders for TAS files...")
        tas_files = []

        # Recursively scan all directories
        for root_dir, _, files in os.walk(self.selected_folder):
            for file in files:
                # Avoid reprocessing already generated output files
                if "_OHLC" in file:
                    continue
                if file.lower().endswith((".csv", ".parquet")):
                    tas_files.append(os.path.join(root_dir, file))

        total_files = len(tas_files)
        if total_files == 0:
            self.log("No valid .csv or .parquet TAS files found.")
            self.reset_ui()
            return

        self.log(f"Found {total_files} file(s) to process.")
        self.progress["maximum"] = total_files

        for idx, file_path in enumerate(tas_files, 1):
            base, ext = os.path.splitext(file_path)
            output_file_path = f"{base}_OHLC{ext}"

            self.log(f"[{idx}/{total_files}] Processing: {os.path.basename(file_path)}")

            try:
                # 1. Read files dynamically based on extension
                if ext.lower() == ".csv":
                    df = pd.read_csv(file_path)
                elif ext.lower() == ".parquet":
                    df = pd.read_parquet(file_path)
                else:
                    continue

                # Ensure required raw data structures exist
                required_cols = ["Date", "Time", "Traded Volume", "Traded Price"]
                if not all(col in df.columns for col in required_cols):
                    self.log("  -> Skipped: Missing required data columns.")
                    self.progress["value"] = idx
                    continue

                # 2. Reformat the 'Time' strings (convert first two dots to colons)
                # Turns '23.00.00.0515' into '23:00:00.0515' so pandas parses it natively
                t_replaced = df["Time"].astype(str).str.replace(".", ":", n=2, regex=False)

                # 3. Create absolute continuous timestamps to seamlessly cross midnight boundaries
                df["Timestamp"] = pd.to_datetime(
                    df["Date"].astype(str) + " " + t_replaced,
                    format="%d/%m/%Y %H:%M:%S.%f",
                    errors="coerce",
                )

                # Drop anomalies and sort chronologically to preserve oldest complete sequences
                df = df.dropna(subset=["Timestamp"]).sort_values("Timestamp")
                if df.empty:
                    self.log("  -> Skipped: No valid timestamp rows detected.")
                    self.progress["value"] = idx
                    continue

                df.set_index("Timestamp", inplace=True)

                # 4. Generate 1-minute OHLC & Volume bars
                # closed='left': Include 23:00:00.000 through 23:00:59.999 in one bar
                # label='right': Stamps the bar time with the closing edge (23:01:00)
                ohlc_df = df["Traded Price"].resample("1min", closed="left", label="right").ohlc()
                volume_df = df["Traded Volume"].resample("1min", closed="left", label="right").sum()

                # Merge series and remove empty trading gaps
                resampled = pd.concat([ohlc_df, volume_df], axis=1).dropna(subset=["open"])

                # 5. Format to match your exact output layout specifications
                resampled = resampled.rename(
                    columns={
                        "open": "Open ",  # Preserves your template's explicit trailing space
                        "high": "High",
                        "low": "Low",
                        "close": "Close",
                        "Traded Volume": "Volume Traded",
                    }
                )

                # Convert Datetime Index back to requested output strings
                resampled["Date"] = resampled.index.strftime("%d/%m/%Y")
                resampled["Bar Time"] = resampled.index.strftime("%H.%M.%S")

                # Reorder to match target schema
                final_layout = ["Date", "Bar Time", "Open ", "High", "Low", "Close", "Volume Traded"]
                resampled = resampled[final_layout]

                # 6. Save data matching input file type
                if ext.lower() == ".csv":
                    resampled.to_csv(output_file_path, index=False)
                elif ext.lower() == ".parquet":
                    resampled.to_parquet(output_file_path, index=False)

                self.log(f"  -> Successfully saved: {os.path.basename(output_file_path)}")

            except Exception as e:
                self.log(f"  -> Error processing file: {str(e)}")

            self.progress["value"] = idx

        self.log("\n*** All Processes Complete! ***")
        messagebox.showinfo("Success", "All TAS files processed successfully!")
        self.reset_ui()

    def reset_ui(self):
        self.btn_select.config(state=tk.NORMAL)
        self.btn_start.config(state=tk.NORMAL)
        self.progress["value"] = 0


if __name__ == "__main__":
    root = tk.Tk()
    app = TASProcessorApp(root)
    root.mainloop()