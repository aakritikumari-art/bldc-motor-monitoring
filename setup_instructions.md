# BLDC Motor MQTT Telemetry System - Setup Guide

This system simulates a BLDC motor publishing telemetry data over MQTT and includes an AI-powered subscriber that detects anomalies and stores data in a database.

## 🏗️ System Architecture

```
BLDC Motor Simulator  →  MQTT Broker  →  Telemetry Subscriber
    (Publisher)                              ↓
                                        SQLite Database
                                             ↓
                                     AI Anomaly Detection
```

## 📋 Prerequisites

- Python 3.8 or higher
- pip (Python package manager)
- Access to terminal/command prompt

## 🚀 Quick Start (5 minutes)

### Step 1: Install Dependencies

```bash
# Install required Python packages
pip install -r requirements.txt
```

### Step 2: Start MQTT Broker (Choose one option)

**Option A: Use Mosquitto (Recommended)**
```bash
# Ubuntu/Debian
sudo apt install mosquitto mosquitto-clients
sudo systemctl start mosquitto

# macOS
brew install mosquitto
brew services start mosquitto

# Windows - Download from https://mosquitto.org/download/
```

**Option B: Use Docker**
```bash
docker run -it -p 1883:1883 eclipse-mosquitto:2.0
```

**Option C: Use cloud MQTT (test.mosquitto.org)**
```bash
# No installation needed - just change broker host in commands below
```

### Step 3: Run the System

**Terminal 1 - Start the Subscriber (Data Collection)**
```bash
python mqtt_motor_subscriber.py --broker localhost
```

**Terminal 2 - Start the Publisher (Motor Simulation)**
```bash
python mqtt_motor_publisher.py --broker localhost --motor-id BLDC_001
```

### Step 4: Watch the Magic! ✨

You should see:
- Publisher sending realistic motor telemetry every second
- Subscriber receiving data and storing it in `motor_telemetry.db`
- Periodic statistics and anomaly detection results
- Automatic fault injection and detection

## 🔧 Advanced Configuration

### Motor Simulation Parameters

```bash
# Custom motor with faster updates
python mqtt_motor_publisher.py \
    --motor-id "BLDC_PUMP_01" \
    --interval 0.5 \
    --broker localhost

# Multiple motors (run in separate terminals)
python mqtt_motor_publisher.py --motor-id "MOTOR_A" --broker localhost
python mqtt_motor_publisher.py --motor-id "MOTOR_B" --broker localhost
```

### Subscriber Options

```bash
# Custom database and topics
python mqtt_motor_subscriber.py \
    --database "factory_motors.db" \
    --topic-pattern "factory/motors/+/telemetry" \
    --broker localhost

# Train AI model from existing data
python mqtt_motor_subscriber.py --train BLDC_001 --database motor_telemetry.db
```

### Remote MQTT Broker

```bash
# Use cloud MQTT broker (free tier)
python mqtt_motor_publisher.py --broker test.mosquitto.org --port 1883
python mqtt_motor_subscriber.py --broker test.mosquitto.org --port 1883
```

## 🧠 AI Anomaly Detection Features

The system includes sophisticated anomaly detection:

- **Real-time Analysis**: Analyzes motor vibration, temperature, current patterns
- **Automatic Learning**: Builds baseline from normal operation data
- **Fault Detection**: Identifies overheating, overcurrent, vibration issues
- **Anomaly Scoring**: Provides numerical confidence scores for anomalies

### Training the AI Model

```bash
# Let system run for 10+ minutes, then train on collected data
python mqtt_motor_subscriber.py --train BLDC_001

# The model is saved as 'anomaly_model.pkl' and automatically loaded
```

## 🎮 Motor Control (Advanced)

You can control the motor remotely via MQTT:

```bash
# Set target RPM using mosquitto_pub
mosquitto_pub -h localhost -t "motor/control/BLDC_001/target_rpm" -m "2000"

# Set operation mode
mosquitto_pub -h localhost -t "motor/control/BLDC_001/mode" -m "MAINTENANCE"
```

Or use Python:
```python
import paho.mqtt.client as mqtt

client = mqtt.Client()
client.connect("localhost", 1883, 60)

# Speed control
client.publish("motor/control/BLDC_001/target_rpm", "2500")

# Mode control
client.publish("motor/control/BLDC_001/mode", "NORMAL")
```

## 📊 Data Analysis

### View Database Contents

```python
import sqlite3
import pandas as pd

# Connect to database
conn = sqlite3.connect('motor_telemetry.db')

# View recent data
df = pd.read_sql_query('''
    SELECT * FROM telemetry 
    WHERE motor_id = "BLDC_001" 
    ORDER BY timestamp DESC 
    LIMIT 100
''', conn)

print(df.head())
conn.close()
```

### Export Data

```bash
# Export to CSV using sqlite3
sqlite3 motor_telemetry.db -header -csv "SELECT * FROM telemetry;" > motor_data.csv
```

## 🐛 Troubleshooting

### Common Issues

**1. "ModuleNotFoundError" when running scripts**
```bash
# Make sure you installed dependencies
pip install -r requirements.txt

# Check Python version (needs 3.8+)
python --version
```

**2. "Connection refused" MQTT error**
```bash
# Check if MQTT broker is running
mosquitto_pub -h localhost -t test -m "hello"

# Try cloud broker instead
python mqtt_motor_publisher.py --broker test.mosquitto.org
```

**3. "Permission denied" on database**
```bash
# Make sure directory is writable
ls -la motor_telemetry.db
chmod 664 motor_telemetry.db
```

**4. High CPU usage**
```bash
# Reduce publishing frequency
python mqtt_motor_publisher.py --interval 2.0  # Every 2 seconds instead of 1
```

### Debug Mode

```bash
# Enable verbose logging
python mqtt_motor_publisher.py --broker localhost --interval 5
python mqtt_motor_subscriber.py --broker localhost
```

## 📈 Real-World Integration

### NodeMCU/ESP32 Integration

To integrate with real hardware, replace the publisher with NodeMCU code:

```cpp
// Arduino/NodeMCU code structure
#include <ESP8266WiFi.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>

// Read actual sensors instead of simulation
float rpm = readHallSensor();
float temperature = readTemperatureSensor();
float current = readCurrentSensor();

// Create JSON payload
StaticJsonDocument<512> doc;
doc["motor_id"] = "REAL_MOTOR_001";
doc["rpm"] = rpm;
doc["temperature"] = temperature;
// ... etc

// Publish to MQTT
client.publish("motor/telemetry/REAL_MOTOR_001", jsonString);
```

### Production Deployment

1. **Security**: Use MQTT with TLS/SSL
2. **Scalability**: Deploy with Docker/Kubernetes
3. **Monitoring**: Add Grafana dashboards
4. **Alerts**: Integrate with notification systems

## 🎯 Next Steps

1. **Run the basic setup** - Get familiar with the system
2. **Experiment with parameters** - Try different motor IDs, intervals
3. **Analyze the data** - Look at patterns in the database
4. **Extend functionality** - Add more sensors, control loops
5. **Deploy to real hardware** - Replace simulation with actual sensors

## 💡 Tips for Your Internship Project

- **Document everything** - Keep notes on what works and what doesn't
- **Start simple** - Get basic MQTT working first, then add complexity
- **Real data is messy** - The simulation is clean; real sensors have noise
- **Think about edge cases** - What happens when network fails? Power cycles?
- **Show progression** - Demonstrate learning from simple to advanced features

## 📞 Support

If you run into issues:
1. Check the troubleshooting section above
2. Look at terminal output for error messages  
3. Test with cloud MQTT broker (test.mosquitto.org)
4. Start with single motor, single subscriber setup

Good luck with your AI Product Management internship project! 🚀

---

*This system demonstrates real-world IoT patterns: sensor data collection, MQTT communication, database storage, and AI-powered analysis - perfect for your learning journey.*