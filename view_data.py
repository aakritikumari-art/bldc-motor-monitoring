#!/usr/bin/env python3
"""
Quick database viewer for motor telemetry data
"""

import sqlite3
import pandas as pd
from datetime import datetime, timedelta

def view_motor_data():
    """View recent motor telemetry data"""
    
    try:
        # Connect to database
        conn = sqlite3.connect('motor_telemetry.db')
        
        # Get total record count
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM telemetry")
        total_records = cursor.fetchone()[0]
        
        print(f"🔧 Total Records in Database: {total_records}")
        print("=" * 50)
        
        # Get recent data
        df = pd.read_sql_query('''
            SELECT motor_id, timestamp, rpm, temperature, current, 
                   vibration_x, vibration_y, vibration_z, 
                   error_flags, operation_mode, is_anomaly
            FROM telemetry 
            ORDER BY id DESC 
            LIMIT 10
        ''', conn)
        
        print("📊 Last 10 Records:")
        print(df.to_string(index=False))
        print()
        
        # Get statistics
        stats_df = pd.read_sql_query('''
            SELECT 
                COUNT(*) as total_records,
                AVG(rpm) as avg_rpm,
                AVG(temperature) as avg_temp,
                AVG(current) as avg_current,
                MAX(temperature) as max_temp,
                MAX(current) as max_current,
                SUM(CASE WHEN is_anomaly = 1 THEN 1 ELSE 0 END) as anomaly_count,
                SUM(CASE WHEN error_flags > 0 THEN 1 ELSE 0 END) as fault_count
            FROM telemetry
        ''', conn)
        
        print("📈 Statistics:")
        for col, val in stats_df.iloc[0].items():
            if 'avg' in col or 'max' in col:
                print(f"   {col}: {val:.2f}")
            else:
                print(f"   {col}: {int(val)}")
        
        conn.close()
        
    except Exception as e:
        print(f"Error reading database: {e}")

if __name__ == "__main__":
    view_motor_data()