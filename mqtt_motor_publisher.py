#!/usr/bin/env python3
"""
MQTT Motor Publisher - BLDC Motor Simulation
Simulates realistic BLDC motor telemetry data over MQTT
"""

import json
import time
import random
import math
import paho.mqtt.client as mqtt
from datetime import datetime
import argparse


class BLDCMotorSimulator:
    def __init__(self, motor_id="BLDC_001"):
        self.motor_id = motor_id
        self.base_rpm = 1500
        self.target_rpm = 1500
        self.current_rpm = 0
        self.temperature = 25.0
        self.voltage = 12.0
        self.current = 0.0
        self.power = 0.0
        self.vibration_x = 0.0
        self.vibration_y = 0.0
        self.vibration_z = 0.0
        self.hall_sensor_count = 0
        self.error_flags = 0x00
        self.operation_mode = "NORMAL"  # NORMAL, FAULT, MAINTENANCE
        
        # Simulation parameters
        self.rpm_acceleration = 50  # RPM per second
        self.fault_probability = 0.001  # 0.1% chance of fault per reading
        self.maintenance_mode_duration = 0
        
    def update_motor_state(self):
        """Update motor state with realistic physics"""
        dt = 0.1  # 100ms update interval
        
        # RPM dynamics with acceleration limits
        rpm_diff = self.target_rpm - self.current_rpm
        if abs(rpm_diff) > self.rpm_acceleration * dt:
            rpm_change = self.rpm_acceleration * dt * (1 if rpm_diff > 0 else -1)
            self.current_rpm += rpm_change
        else:
            self.current_rpm = self.target_rpm
            
        # Add realistic noise to RPM
        self.current_rpm += random.gauss(0, 5)
        self.current_rpm = max(0, self.current_rpm)
        
        # Temperature modeling (simplified thermal dynamics)
        load_factor = self.current_rpm / 3000.0  # Max RPM assumption
        ambient_temp = 25.0
        thermal_resistance = 2.0
        power_dissipation = (load_factor ** 2) * 50  # Watts
        
        target_temp = ambient_temp + (power_dissipation * thermal_resistance)
        temp_time_constant = 30.0  # seconds
        alpha = dt / temp_time_constant
        self.temperature += alpha * (target_temp - self.temperature)
        self.temperature += random.gauss(0, 0.5)  # Sensor noise
        
        # Electrical parameters
        # Current increases with load and RPM
        base_current = 0.5  # Standby current
        load_current = (load_factor * 8.0)  # Max 8A at full load
        self.current = base_current + load_current + random.gauss(0, 0.1)
        
        # Voltage with load compensation
        voltage_drop = self.current * 0.1  # 0.1 ohm resistance
        self.voltage = 12.0 - voltage_drop + random.gauss(0, 0.05)
        
        # Power calculation
        self.power = self.voltage * self.current
        
        # Vibration simulation (frequency content based on RPM)
        rpm_hz = self.current_rpm / 60.0
        vibration_amplitude = load_factor * 0.5  # Max 0.5g
        
        # Simulate 3-axis vibration with harmonics
        t = time.time()
        self.vibration_x = vibration_amplitude * math.sin(2 * math.pi * rpm_hz * t) + random.gauss(0, 0.05)
        self.vibration_y = vibration_amplitude * math.sin(2 * math.pi * rpm_hz * t + math.pi/3) + random.gauss(0, 0.05)
        self.vibration_z = vibration_amplitude * math.sin(2 * math.pi * rpm_hz * t + 2*math.pi/3) + random.gauss(0, 0.05)
        
        # Hall sensor pulses (simplified)
        self.hall_sensor_count += int(self.current_rpm * dt / 60.0 * 6)  # 6 pulses per revolution
        
        # Fault simulation
        if random.random() < self.fault_probability:
            self.inject_fault()
            
        # Check for fault conditions
        self.check_fault_conditions()
        
    def inject_fault(self):
        """Randomly inject realistic faults"""
        fault_types = [
            ("OVERHEAT", lambda: setattr(self, 'temperature', self.temperature + 20)),
            ("OVERCURRENT", lambda: setattr(self, 'current', self.current * 2)),
            ("UNDERVOLTAGE", lambda: setattr(self, 'voltage', self.voltage * 0.7)),
            ("VIBRATION", lambda: setattr(self, 'vibration_x', self.vibration_x * 3))
        ]
        
        fault_name, fault_action = random.choice(fault_types)
        fault_action()
        print(f"[{self.motor_id}] Fault injected: {fault_name}")
        
    def check_fault_conditions(self):
        """Check for fault conditions and set error flags"""
        self.error_flags = 0x00
        
        if self.temperature > 80:
            self.error_flags |= 0x01  # Overheat
            self.operation_mode = "FAULT"
            
        if self.current > 10:
            self.error_flags |= 0x02  # Overcurrent
            self.operation_mode = "FAULT"
            
        if self.voltage < 10:
            self.error_flags |= 0x04  # Undervoltage
            self.operation_mode = "FAULT"
            
        if abs(self.vibration_x) > 1.0 or abs(self.vibration_y) > 1.0 or abs(self.vibration_z) > 1.0:
            self.error_flags |= 0x08  # Excessive vibration
            self.operation_mode = "FAULT"
            
        # Auto-recovery logic
        if self.error_flags == 0x00 and self.operation_mode == "FAULT":
            self.operation_mode = "NORMAL"
            
    def set_target_rpm(self, rpm):
        """Set target RPM"""
        self.target_rpm = max(0, min(3000, rpm))  # Clamp to valid range
        
    def get_telemetry(self):
        """Get current telemetry data"""
        return {
            "motor_id": self.motor_id,
            "timestamp": datetime.now().isoformat(),
            "rpm": round(self.current_rpm, 1),
            "target_rpm": self.target_rpm,
            "temperature": round(self.temperature, 2),
            "voltage": round(self.voltage, 2),
            "current": round(self.current, 2),
            "power": round(self.power, 2),
            "vibration": {
                "x": round(self.vibration_x, 3),
                "y": round(self.vibration_y, 3),
                "z": round(self.vibration_z, 3)
            },
            "hall_sensor_count": self.hall_sensor_count,
            "error_flags": self.error_flags,
            "operation_mode": self.operation_mode
        }


class MQTTMotorPublisher:
    def __init__(self, broker_host="localhost", broker_port=1883, 
                 topic_prefix="motor/telemetry", motor_id="BLDC_001"):
        self.broker_host = broker_host
        self.broker_port = broker_port
        self.topic_prefix = topic_prefix
        self.motor_id = motor_id
        self.client = mqtt.Client()
        self.motor = BLDCMotorSimulator(motor_id)
        
        # MQTT callbacks
        self.client.on_connect = self.on_connect
        self.client.on_message = self.on_message
        self.client.on_disconnect = self.on_disconnect
        
        self.connected = False
        
    def on_connect(self, client, userdata, flags, rc):
        """MQTT connection callback"""
        if rc == 0:
            self.connected = True
            print(f"Connected to MQTT broker at {self.broker_host}:{self.broker_port}")
            
            # Subscribe to control topics
            control_topic = f"motor/control/{self.motor_id}/+"
            client.subscribe(control_topic)
            print(f"Subscribed to control topic: {control_topic}")
        else:
            print(f"Failed to connect to MQTT broker. Error code: {rc}")
            
    def on_message(self, client, userdata, msg):
        """Handle incoming control messages"""
        try:
            topic_parts = msg.topic.split('/')
            if len(topic_parts) >= 4 and topic_parts[0] == "motor" and topic_parts[1] == "control":
                motor_id = topic_parts[2]
                command = topic_parts[3]
                
                if motor_id == self.motor_id:
                    payload = msg.payload.decode('utf-8')
                    print(f"Received command: {command} = {payload}")
                    
                    if command == "target_rpm":
                        target_rpm = int(float(payload))
                        self.motor.set_target_rpm(target_rpm)
                        print(f"Set target RPM to {target_rpm}")
                    elif command == "mode":
                        if payload in ["NORMAL", "FAULT", "MAINTENANCE"]:
                            self.motor.operation_mode = payload
                            print(f"Set operation mode to {payload}")
                            
        except Exception as e:
            print(f"Error processing control message: {e}")
            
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
            
    def publish_telemetry(self):
        """Publish motor telemetry data"""
        if not self.connected:
            return False
            
        self.motor.update_motor_state()
        telemetry = self.motor.get_telemetry()
        
        topic = f"{self.topic_prefix}/{self.motor_id}"
        payload = json.dumps(telemetry)
        
        result = self.client.publish(topic, payload)
        
        if result.rc == mqtt.MQTT_ERR_SUCCESS:
            print(f"Published telemetry: RPM={telemetry['rpm']:.1f}, "
                  f"Temp={telemetry['temperature']:.1f}°C, "
                  f"Current={telemetry['current']:.2f}A, "
                  f"Mode={telemetry['operation_mode']}")
            return True
        else:
            print(f"Failed to publish telemetry. Error code: {result.rc}")
            return False
            
    def run(self, publish_interval=1.0):
        """Run the publisher main loop"""
        print(f"Starting BLDC Motor Publisher for {self.motor_id}")
        print(f"Publishing to: {self.topic_prefix}/{self.motor_id}")
        print("Press Ctrl+C to stop")
        
        if not self.connect():
            return
            
        try:
            while True:
                self.publish_telemetry()
                time.sleep(publish_interval)
                
        except KeyboardInterrupt:
            print("\nShutting down publisher...")
        finally:
            self.client.loop_stop()
            self.client.disconnect()


def main():
    parser = argparse.ArgumentParser(description="BLDC Motor MQTT Publisher")
    parser.add_argument("--broker", default="localhost", help="MQTT broker host")
    parser.add_argument("--port", type=int, default=1883, help="MQTT broker port")
    parser.add_argument("--motor-id", default="BLDC_001", help="Motor ID")
    parser.add_argument("--interval", type=float, default=1.0, help="Publishing interval (seconds)")
    parser.add_argument("--topic-prefix", default="motor/telemetry", help="MQTT topic prefix")
    
    args = parser.parse_args()
    
    publisher = MQTTMotorPublisher(
        broker_host=args.broker,
        broker_port=args.port,
        topic_prefix=args.topic_prefix,
        motor_id=args.motor_id
    )
    
    publisher.run(args.interval)


if __name__ == "__main__":
    main()