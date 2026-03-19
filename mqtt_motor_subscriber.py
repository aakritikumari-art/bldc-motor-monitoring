#!/usr/bin/env python3
"""
MQTT Motor Subscriber - Data Collection and AI Analysis
Receives BLDC motor telemetry, stores in database, and performs AI-based anomaly detection
"""

import json
import sqlite3
import time
import numpy as np
import paho.mqtt.client as mqtt
from datetime import datetime, timedelta
from collections import deque
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler
import joblib
import os
import argparse
import threading
import warnings

warnings.filterwarnings("ignore")


class MotorDatabase:
    def __init__(self, db_path="motor_telemetry.db"):
        self.db_path = db_path
        self.init_database()
        
    def init_database(self):
        """Initialize SQLite database with telemetry table"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS telemetry (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                motor_id TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                rpm REAL,
                target_rpm REAL,
                temperature REAL,
                voltage REAL,
                current REAL,
                power REAL,
                vibration_x REAL,
                vibration_y REAL,
                vibration_z REAL,
                hall_sensor_count INTEGER,
                error_flags INTEGER,
                operation_mode TEXT,
                anomaly_score REAL DEFAULT NULL,
                is_anomaly BOOLEAN DEFAULT FALSE,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_motor_timestamp 
            ON telemetry (motor_id, timestamp)
        ''')
        
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_created_at 
            ON telemetry (created_at)
        ''')
        
        conn.commit()
        conn.close()
        
    def insert_telemetry(self, data, anomaly_score=None, is_anomaly=False):
        """Insert telemetry data into database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT INTO telemetry (
                motor_id, timestamp, rpm, target_rpm, temperature, voltage, current, power,
                vibration_x, vibration_y, vibration_z, hall_sensor_count, error_flags, 
                operation_mode, anomaly_score, is_anomaly
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            data['motor_id'], data['timestamp'], data['rpm'], data['target_rpm'],
            data['temperature'], data['voltage'], data['current'], data['power'],
            data['vibration']['x'], data['vibration']['y'], data['vibration']['z'],
            data['hall_sensor_count'], data['error_flags'], data['operation_mode'],
            anomaly_score, is_anomaly
        ))
        
        conn.commit()
        conn.close()
        
    def get_recent_data(self, motor_id, hours=24, limit=1000):
        """Get recent telemetry data for analysis"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        since_time = (datetime.now() - timedelta(hours=hours)).isoformat()
        
        cursor.execute('''
            SELECT * FROM telemetry 
            WHERE motor_id = ? AND timestamp > ?
            ORDER BY timestamp DESC
            LIMIT ?
        ''', (motor_id, since_time, limit))
        
        columns = [description[0] for description in cursor.description]
        data = cursor.fetchall()
        conn.close()
        
        return pd.DataFrame(data, columns=columns)
        
    def get_statistics(self, motor_id, hours=24):
        """Get basic statistics for the motor"""
        df = self.get_recent_data(motor_id, hours)
        
        if df.empty:
            return None
            
        stats = {
            'total_records': len(df),
            'avg_rpm': df['rpm'].mean(),
            'avg_temperature': df['temperature'].mean(),
            'avg_current': df['current'].mean(),
            'max_temperature': df['temperature'].max(),
            'max_current': df['current'].max(),
            'anomaly_count': df['is_anomaly'].sum(),
            'fault_count': len(df[df['error_flags'] > 0]),
            'uptime_hours': hours
        }
        
        return stats


class MotorAnomalyDetector:
    def __init__(self, model_path="anomaly_model.pkl"):
        self.model_path = model_path
        self.model = None
        self.scaler = None
        self.feature_columns = [
            'rpm', 'temperature', 'voltage', 'current', 'power',
            'vibration_x', 'vibration_y', 'vibration_z'
        ]
        self.training_buffer = deque(maxlen=1000)  # Keep last 1000 normal samples
        self.min_training_samples = 100
        
        # Load existing model if available
        self.load_model()
        
    def load_model(self):
        """Load pre-trained anomaly detection model"""
        if os.path.exists(self.model_path):
            try:
                model_data = joblib.load(self.model_path)
                self.model = model_data['model']
                self.scaler = model_data['scaler']
                print(f"Loaded anomaly detection model from {self.model_path}")
                return True
            except Exception as e:
                print(f"Failed to load model: {e}")
                
        return False
        
    def save_model(self):
        """Save trained anomaly detection model"""
        if self.model and self.scaler:
            model_data = {
                'model': self.model,
                'scaler': self.scaler,
                'feature_columns': self.feature_columns
            }
            joblib.dump(model_data, self.model_path)
            print(f"Saved anomaly detection model to {self.model_path}")
            
    def prepare_features(self, data):
        """Extract features from telemetry data"""
        if isinstance(data, dict):
            # Single record from MQTT
            features = []
            for col in self.feature_columns:
                if col.startswith('vibration_'):
                    axis = col.split('_')[1]
                    features.append(data['vibration'][axis])
                else:
                    features.append(data[col])
            return np.array(features).reshape(1, -1)
        else:
            # DataFrame from database
            features = []
            for col in self.feature_columns:
                # Column names in database are already vibration_x, vibration_y, vibration_z
                features.append(data[col])
            return np.column_stack(features)
            
    def train_model(self, training_data):
        """Train anomaly detection model with normal data"""
        if len(training_data) < self.min_training_samples:
            print(f"Need at least {self.min_training_samples} samples to train model")
            return False
            
        # Filter out data with error flags (assume these are anomalies)
        normal_data = training_data[training_data['error_flags'] == 0]
        
        if len(normal_data) < self.min_training_samples:
            print("Not enough normal data to train model")
            return False
            
        # Prepare features
        X = self.prepare_features(normal_data)
        
        # Scale features
        self.scaler = StandardScaler()
        X_scaled = self.scaler.fit_transform(X)
        
        # Train Isolation Forest
        self.model = IsolationForest(
            contamination=0.1,  # Assume 10% contamination
            random_state=42,
            n_estimators=100
        )
        self.model.fit(X_scaled)
        
        print(f"Trained anomaly detection model with {len(normal_data)} samples")
        self.save_model()
        return True
        
    def detect_anomaly(self, data):
        """Detect anomaly in real-time data"""
        if not self.model or not self.scaler:
            # Add to training buffer for later training
            if data['error_flags'] == 0 and data['operation_mode'] == 'NORMAL':
                self.training_buffer.append(data)
            return None, False
            
        # Prepare features
        X = self.prepare_features(data)
        X_scaled = self.scaler.transform(X)
        
        # Get anomaly score and prediction
        anomaly_score = self.model.decision_function(X_scaled)[0]
        is_anomaly = self.model.predict(X_scaled)[0] == -1
        
        # Add normal data to training buffer for model updates
        if not is_anomaly and data['error_flags'] == 0:
            self.training_buffer.append(data)
            
        return anomaly_score, is_anomaly
        
    def update_model(self):
        """Update model with new normal data"""
        if len(self.training_buffer) >= self.min_training_samples:
            print("Updating anomaly detection model with new data...")
            
            # Convert buffer to DataFrame
            training_df = pd.DataFrame(list(self.training_buffer))
            
            # Retrain model
            if self.train_model(training_df):
                self.training_buffer.clear()


class MQTTMotorSubscriber:
    def __init__(self, broker_host="localhost", broker_port=1883, 
                 topic_pattern="motor/telemetry/+", db_path="motor_telemetry.db"):
        self.broker_host = broker_host
        self.broker_port = broker_port
        self.topic_pattern = topic_pattern
        
        # Initialize components
        self.database = MotorDatabase(db_path)
        self.anomaly_detector = MotorAnomalyDetector()
        
        # MQTT client setup
        self.client = mqtt.Client()
        self.client.on_connect = self.on_connect
        self.client.on_message = self.on_message
        self.client.on_disconnect = self.on_disconnect
        
        self.connected = False
        self.message_count = 0
        
        # Start background tasks
        self.start_background_tasks()
        
    def on_connect(self, client, userdata, flags, rc):
        """MQTT connection callback"""
        if rc == 0:
            self.connected = True
            print(f"Connected to MQTT broker at {self.broker_host}:{self.broker_port}")
            
            # Subscribe to telemetry topics
            client.subscribe(self.topic_pattern)
            print(f"Subscribed to topic pattern: {self.topic_pattern}")
        else:
            print(f"Failed to connect to MQTT broker. Error code: {rc}")
            
    def on_message(self, client, userdata, msg):
        """Handle incoming telemetry messages"""
        try:
            # Parse telemetry data
            data = json.loads(msg.payload.decode('utf-8'))
            
            # Perform anomaly detection
            anomaly_score, is_anomaly = self.anomaly_detector.detect_anomaly(data)
            
            # Store in database
            self.database.insert_telemetry(data, anomaly_score, is_anomaly)
            
            self.message_count += 1
            
            # Log interesting events
            if is_anomaly:
                print(f"🚨 ANOMALY DETECTED - Motor: {data['motor_id']}, "
                      f"Score: {anomaly_score:.3f}, "
                      f"RPM: {data['rpm']:.1f}, "
                      f"Temp: {data['temperature']:.1f}°C")
                      
            if data['error_flags'] > 0:
                error_descriptions = self.decode_error_flags(data['error_flags'])
                print(f"⚠️  FAULT - Motor: {data['motor_id']}, "
                      f"Errors: {error_descriptions}")
                      
            # Periodic status update
            if self.message_count % 60 == 0:  # Every 60 messages
                print(f"📊 Processed {self.message_count} messages, "
                      f"Motor: {data['motor_id']}, "
                      f"RPM: {data['rpm']:.1f}, "
                      f"Temp: {data['temperature']:.1f}°C, "
                      f"Mode: {data['operation_mode']}")
                      
        except Exception as e:
            print(f"Error processing message: {e}")
            print(f"Topic: {msg.topic}")
            print(f"Payload: {msg.payload.decode('utf-8')}")
            
    def decode_error_flags(self, error_flags):
        """Decode error flags to human-readable descriptions"""
        errors = []
        if error_flags & 0x01:
            errors.append("OVERHEAT")
        if error_flags & 0x02:
            errors.append("OVERCURRENT")
        if error_flags & 0x04:
            errors.append("UNDERVOLTAGE")
        if error_flags & 0x08:
            errors.append("VIBRATION")
            
        return ", ".join(errors) if errors else "UNKNOWN"
        
    def on_disconnect(self, client, userdata, rc):
        """MQTT disconnection callback"""
        self.connected = False
        print("Disconnected from MQTT broker")
        
    def connect(self):
        """Connect to MQTT broker"""
        try:
            self.client.connect(self.broker_host, self.broker_port, 60)
            self.client.loop_start()
            return True
        except Exception as e:
            print(f"Failed to connect to MQTT broker: {e}")
            return False
            
    def start_background_tasks(self):
        """Start background maintenance tasks"""
        def model_update_task():
            while True:
                time.sleep(300)  # Every 5 minutes
                self.anomaly_detector.update_model()
                
        def statistics_task():
            while True:
                time.sleep(600)  # Every 10 minutes
                self.print_statistics()
                
        # Start background threads
        threading.Thread(target=model_update_task, daemon=True).start()
        threading.Thread(target=statistics_task, daemon=True).start()
        
    def print_statistics(self):
        """Print motor statistics"""
        try:
            # Get all unique motor IDs from recent data
            conn = sqlite3.connect(self.database.db_path)
            cursor = conn.cursor()
            
            since_time = (datetime.now() - timedelta(hours=1)).isoformat()
            cursor.execute('''
                SELECT DISTINCT motor_id FROM telemetry 
                WHERE timestamp > ?
            ''', (since_time,))
            
            motor_ids = [row[0] for row in cursor.fetchall()]
            conn.close()
            
            print("\n" + "="*60)
            print("📈 MOTOR STATISTICS (Last Hour)")
            print("="*60)
            
            for motor_id in motor_ids:
                stats = self.database.get_statistics(motor_id, hours=1)
                if stats:
                    print(f"\n🔧 Motor: {motor_id}")
                    print(f"   Records: {stats['total_records']}")
                    print(f"   Avg RPM: {stats['avg_rpm']:.1f}")
                    print(f"   Avg Temperature: {stats['avg_temperature']:.1f}°C")
                    print(f"   Avg Current: {stats['avg_current']:.2f}A")
                    print(f"   Max Temperature: {stats['max_temperature']:.1f}°C")
                    print(f"   Max Current: {stats['max_current']:.2f}A")
                    print(f"   Anomalies: {stats['anomaly_count']}")
                    print(f"   Faults: {stats['fault_count']}")
                    
            print("="*60)
            
        except Exception as e:
            print(f"Error generating statistics: {e}")
            
    def train_initial_model(self, motor_id, hours=24):
        """Train initial anomaly detection model from historical data"""
        print(f"Training initial model for motor {motor_id}...")
        
        data = self.database.get_recent_data(motor_id, hours)
        if not data.empty:
            success = self.anomaly_detector.train_model(data)
            if success:
                print(f"Successfully trained model with {len(data)} samples")
            else:
                print("Failed to train initial model")
        else:
            print("No data available for training")
            
    def run(self):
        """Run the subscriber main loop"""
        print("Starting BLDC Motor Telemetry Subscriber")
        print(f"Connecting to broker: {self.broker_host}:{self.broker_port}")
        print(f"Subscribing to: {self.topic_pattern}")
        print(f"Database: {self.database.db_path}")
        print("Press Ctrl+C to stop")
        
        if not self.connect():
            return
            
        try:
            while True:
                time.sleep(1)
                
        except KeyboardInterrupt:
            print("\nShutting down subscriber...")
        finally:
            self.client.loop_stop()
            self.client.disconnect()


def main():
    parser = argparse.ArgumentParser(description="BLDC Motor MQTT Subscriber")
    parser.add_argument("--broker", default="localhost", help="MQTT broker host")
    parser.add_argument("--port", type=int, default=1883, help="MQTT broker port")
    parser.add_argument("--topic-pattern", default="motor/telemetry/+", help="MQTT topic pattern")
    parser.add_argument("--database", default="motor_telemetry.db", help="SQLite database file")
    parser.add_argument("--train", help="Train initial model for motor ID")
    
    args = parser.parse_args()
    
    subscriber = MQTTMotorSubscriber(
        broker_host=args.broker,
        broker_port=args.port,
        topic_pattern=args.topic_pattern,
        db_path=args.database
    )
    
    # Train initial model if requested
    if args.train:
        subscriber.train_initial_model(args.train)
        return
        
    subscriber.run()


if __name__ == "__main__":
    main()