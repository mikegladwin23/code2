import os
import sys
import tkinter as tk
from tkinter import filedialog, messagebox
import numpy as np
import pandas as pd


def process_trading_data(input_file, output_file, status_callback):
    """Processes the trading data according to the rules and updates the GUI status."""
    try:
        status_callback("Loading file and cleaning columns...")
        # Automatically detect delimiter
        df = pd.read_csv(input_file, sep=None, engine="python")
        df.columns = df.columns.str.strip()

        # Keep a clean copy of the original data
        original_state = df.copy()

        with pd.ExcelWriter(output_file, engine="openpyxl") as writer:
            # Write original data sheet
            original_state.to_excel(writer, sheet_name="Original_Data", index=False)

            # --- PART 1: 20% Blocks ---
            status_callback("Processing 20% size blocks...")
            df_sorted_tick = original_state.sort_values(
                by="Opened_Bar_Tick_Size", ascending=True
            ).reset_index(drop=True)

            blocks = np.array_split(df_sorted_tick, 5)
            for i, block in enumerate(blocks):
                sheet_name = str(i + 1)
                block_sorted = block.sort_values(
                    by="Max_Onside_Amount", ascending=False
                ).reset_index(drop=True)
                block_sorted.to_excel(writer, sheet_name=sheet_name, index=False)

            # --- PART 2: 1-Hour Blocks ---
            status_callback("Processing 1-hour duration blocks...")
            df_hourly = original_state.copy()
            df_hourly["Datetime"] = pd.to_datetime(
                df_hourly["Date_Tested"] + " " + df_hourly["Entry_Time"],
                format="mixed",
                dayfirst=True,
            )

            df_hourly_sorted = df_hourly.sort_values(by="Datetime").reset_index(
                drop=True
            )
            grouped = df_hourly_sorted.groupby(pd.Grouper(key="Datetime", freq="1h"))

            for group_time, group_df in grouped:
                if not group_df.empty:
                    group_sorted = group_df.sort_values(
                        by="Opened_Bar_Tick_Size", ascending=False
                    ).reset_index(drop=True)
                    group_sorted = group_sorted.drop(columns=["Datetime"])
                    sheet_name = group_time.strftime("%Y-%m-%d_%Hh")
                    group_sorted.to_excel(
                        writer, sheet_name=sheet_name, index=False
                    )

        status_callback("Done!")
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

        # File path variable
        self.file_path = tk.StringVar()

        # Create GUI elements
        self.create_widgets()

    def create_widgets(self):
        # Instructions Label
        instructions = tk.Label(
            self.root,
            text="Select your source CSV or Tab-Separated file to split and sort:",
            font=("Arial", 10, "bold"),
        )
        instructions.pack(pady=(20, 10))

        # File Selection Frame
        file_frame = tk.Frame(self.root)
        file_frame.pack(fill="x", padx=20, pady=5)

        # File Entry box (displays selected path)
        self.file_entry = tk.Entry(
            file_frame, textvariable=self.file_path, width=45, font=("Arial", 10)
        )
        self.file_entry.pack(side="left", padx=(0, 10), ipady=3)

        # Browse Button
        browse_btn = tk.Button(
            file_frame, text="Browse...", command=self.browse_file, width=10
        )
        browse_btn.pack(side="left")

        # Status Label
        self.status_label = tk.Label(
            self.root, text="Status: Ready", fg="blue", font=("Arial", 9, "italic")
        )
        self.status_label.pack(pady=15)

        # Process Button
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
        # Open file dialog window targeting CSV or Text data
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
        self.root.update_idletasks()  # Forces the GUI window to update text immediately

    def start_processing(self):
        input_csv = self.file_path.get()

        if not input_csv:
            messagebox.showwarning("Warning", "Please select a file first!")
            return

        if not os.path.exists(input_csv):
            messagebox.showerror("Error", "The selected file path does not exist.")
            return

        # Disable the button so the user doesn't click it twice during execution
        self.process_btn.config(state="disabled")

        # Automatically determine output name based on input file folder location
        base_dir = os.path.dirname(input_csv)
        output_excel = os.path.join(base_dir, "processed_trading_workbook.xlsx")

        # Run process
        success = process_trading_data(input_csv, output_excel, self.update_status)

        # Re-enable the process button
        self.process_btn.config(state="normal")

        if success:
            # Prompt user to ask if they want to open the completed sheet automatically
            response = messagebox.askyesno(
                "Success",
                f"File processed completely!\nSaved to:\n{output_excel}\n\nWould you like to open it now?",
            )
            if response:
                try:
                    if sys.platform == "win32":
                        os.startfile(output_excel)
                    elif sys.platform == "darwin":  # macOS
                        os.system(f'open "{output_excel}"')
                    else:  # Linux
                        os.system(f'xdg-open "{output_excel}"')
                except Exception:
                    pass  # Fail silently if the OS restriction blocks opening the file


if __name__ == "__main__":
    # Create the main window framework and initialize the app
    root = tk.Tk()
    app = TradingDataApp(root)
    root.mainloop()