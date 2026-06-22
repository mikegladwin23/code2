import os
import csv
import pyodbc
from pathlib import Path

# 1. Set your target directory
target_directory = Path(r"D:\ZenCode\ZenMike")

# 2. Find all .accdb files
accdb_files = list(target_directory.glob("*.accdb"))

if not accdb_files:
    print(f"No .accdb files found in {target_directory}")
else:
    print(f"Found {len(accdb_files)} Access database(s) to convert.\n")

# 3. Connection string template for Windows Access Driver
conn_str_template = (
    r"Driver={{Microsoft Access Driver (*.mdb, *.accdb)}};"
    r"DBQ={};"
)

# 4. Loop through the databases
for db_path in accdb_files:
    print(f"=== Processing Database: {db_path.name} ===")
    
    # Create the output folder
    output_folder = target_directory / f"{db_path.stem}_CSVs"
    output_folder.mkdir(parents=True, exist_ok=True)
    
    try:
        # Connect to the Access Database
        conn_str = conn_str_template.format(db_path.resolve())
        conn = pyodbc.connect(conn_str)
        cursor = conn.cursor()
        
        # Retrieve all user tables (ignores system tables)
        tables = []
        for row in cursor.tables(tableType='TABLE'):
            tables.append(row.table_name)
            
        print(f"Found tables: {tables}")
        
        # Export each table to CSV natively (no pandas sql sub-calls)
        for table_name in tables:
            print(f"  -> Converting table '{table_name}'...")
            
            # Execute standard SQL
            cursor.execute(f"SELECT * FROM [{table_name}]")
            
            # Extract column headers
            headers = [column[0] for column in cursor.description]
            
            # Define output path
            csv_path = output_folder / f"{table_name}.csv"
            
            # Write row-by-row directly via csv module
            with open(csv_path, 'w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                writer.writerow(headers) # Write the headers
                
                # Fetch chunks of rows to prevent memory crashes on big files
                while True:
                    rows = cursor.fetchmany(1000)
                    if not rows:
                        break
                    writer.writerows(rows)
            
        cursor.close()
        conn.close()
        print(f"Finished! All CSVs saved to: {output_folder}\n")
        
    except Exception as e:
        print(f"❌ Error processing {db_path.name}: {e}\n")

print("All databases have been processed!")