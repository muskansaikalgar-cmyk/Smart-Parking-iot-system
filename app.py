# app.py - SMART PARKING IOT SYSTEM - FIXED & ENHANCED VERSION
import os
import uuid
import math
from datetime import datetime, timedelta
from functools import wraps
import re
import json
from werkzeug.security import generate_password_hash, check_password_hash
from flask import Flask, render_template_string, request, redirect, url_for, flash, session, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user

try:
    import googlemaps
except ImportError:
    googlemaps = None

# ============================================================================
# FLASK APP INITIALIZATION
# ============================================================================
app = Flask(__name__)
app.config['SECRET_KEY'] = 'smart-parking-iot-2024-secret-key-development'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///smart_parking.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(days=7)
app.config['GOOGLE_MAPS_API_KEY'] = os.getenv('GOOGLE_MAPS_API_KEY', '')

GOOGLE_MAPS_API_KEY = app.config['GOOGLE_MAPS_API_KEY']
gmaps_client = googlemaps.Client(key=GOOGLE_MAPS_API_KEY) if googlemaps and GOOGLE_MAPS_API_KEY else None

db = SQLAlchemy(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'


@app.context_processor
def inject_google_maps_key():
    return {'google_maps_api_key': GOOGLE_MAPS_API_KEY}

# ============================================================================
# DATABASE MODELS
# ============================================================================
class User(UserMixin, db.Model):
    __tablename__ = 'users'
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    username = db.Column(db.String(120), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    phone = db.Column(db.String(15), nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    address = db.Column(db.String(255))
    city = db.Column(db.String(100))
    vehicle_type = db.Column(db.String(20))
    vehicle_number = db.Column(db.String(20))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    bookings = db.relationship('Booking', backref='user', lazy=True)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password, method='pbkdf2:sha256')

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class ParkingZone(db.Model):
    __tablename__ = 'parking_zones'
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    zone_name = db.Column(db.String(200), nullable=False)
    city = db.Column(db.String(100), nullable=False)
    district = db.Column(db.String(100), nullable=False)
    location_type = db.Column(db.String(50), nullable=False)
    latitude = db.Column(db.Float, nullable=False)
    longitude = db.Column(db.Float, nullable=False)
    address = db.Column(db.String(255), nullable=False)
    total_car_spaces = db.Column(db.Integer, default=50)
    available_car_spaces = db.Column(db.Integer, default=50)
    total_bike_spaces = db.Column(db.Integer, default=100)
    available_bike_spaces = db.Column(db.Integer, default=100)
    hourly_car_rate = db.Column(db.Float, default=50.0)
    hourly_bike_rate = db.Column(db.Float, default=20.0)
    daily_car_rate = db.Column(db.Float, default=250.0)
    daily_bike_rate = db.Column(db.Float, default=100.0)
    phone = db.Column(db.String(15), nullable=False)
    manager_email = db.Column(db.String(120))
    is_active = db.Column(db.Boolean, default=True)
    operating_hours = db.Column(db.String(50), default="24/7")
    amenities = db.Column(db.String(255))
    has_ev_charging = db.Column(db.Boolean, default=False)
    has_cctv = db.Column(db.Boolean, default=True)
    upi_id = db.Column(db.String(100), default='smartpark@upi')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    bookings = db.relationship('Booking', backref='parking_zone', lazy=True)

class Booking(db.Model):
    __tablename__ = 'bookings'
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = db.Column(db.String(36), db.ForeignKey('users.id'), nullable=False)
    parking_zone_id = db.Column(db.String(36), db.ForeignKey('parking_zones.id'), nullable=False)
    vehicle_type = db.Column(db.String(20), nullable=False)
    vehicle_number = db.Column(db.String(20), nullable=False)
    booking_date = db.Column(db.Date, nullable=False)
    check_in_time = db.Column(db.DateTime, nullable=False)
    check_out_time = db.Column(db.DateTime)
    duration_hours = db.Column(db.Float)
    rate_type = db.Column(db.String(20), default='hourly')
    amount = db.Column(db.Float, nullable=False)
    status = db.Column(db.String(20), default='active')
    payment_status = db.Column(db.String(20), default='pending')
    gate_code = db.Column(db.String(20), unique=True)   # short code embedded in entry/exit QR
    checked_in_at = db.Column(db.DateTime)              # set by IoT gate scan
    checked_out_at = db.Column(db.DateTime)             # set by IoT gate scan
    overstay_alerted = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class ContactMessage(db.Model):
    __tablename__ = 'contact_messages'
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(15), nullable=False)
    message = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class FavoriteZone(db.Model):
    __tablename__ = 'favorite_zones'
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = db.Column(db.String(36), db.ForeignKey('users.id'), nullable=False)
    parking_zone_id = db.Column(db.String(36), db.ForeignKey('parking_zones.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class ZoneReview(db.Model):
    __tablename__ = 'zone_reviews'
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = db.Column(db.String(36), db.ForeignKey('users.id'), nullable=False)
    parking_zone_id = db.Column(db.String(36), db.ForeignKey('parking_zones.id'), nullable=False)
    rating = db.Column(db.Integer, default=5)
    comment = db.Column(db.Text)
    helpful_count = db.Column(db.Integer, default=0)
    owner_reply = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Payment(db.Model):
    __tablename__ = 'payments'
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    booking_id = db.Column(db.String(36), db.ForeignKey('bookings.id'), nullable=False)
    user_id = db.Column(db.String(36), db.ForeignKey('users.id'), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    status = db.Column(db.String(20), default='completed')
    method = db.Column(db.String(50), default='card')
    transaction_id = db.Column(db.String(100), unique=True)
    upi_ref = db.Column(db.String(100))      # simulated UPI reference number when method='upi_qr'
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Notification(db.Model):
    __tablename__ = 'notifications'
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = db.Column(db.String(36), db.ForeignKey('users.id'), nullable=False)
    message = db.Column(db.Text, nullable=False)
    notification_type = db.Column(db.String(50), default='info')
    is_read = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

# ============================================================================
# IoT MODELS — SENSORS, GATE LOGS, SLOT-LEVEL DEVICES
# ============================================================================
class IoTSensor(db.Model):
    """A single physical/simulated IoT device attached to a parking zone.
    Types: 'ultrasonic_slot' (per-slot occupancy), 'entry_gate', 'exit_gate',
    'env' (temperature/humidity for covered zones), 'cctv_count' (camera-based counter)."""
    __tablename__ = 'iot_sensors'
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    parking_zone_id = db.Column(db.String(36), db.ForeignKey('parking_zones.id'), nullable=False)
    device_code = db.Column(db.String(40), unique=True, nullable=False)
    sensor_type = db.Column(db.String(30), nullable=False, default='ultrasonic_slot')
    slot_label = db.Column(db.String(20))            # e.g. "A-12" for slot-level sensors
    vehicle_type = db.Column(db.String(20), default='car')
    status = db.Column(db.String(20), default='online')   # online / offline / fault
    last_value = db.Column(db.String(50))             # 'occupied' / 'free' / numeric reading
    battery_pct = db.Column(db.Integer, default=100)
    signal_strength = db.Column(db.Integer, default=90)   # simulated RSSI-style %
    last_ping = db.Column(db.DateTime, default=datetime.utcnow)
    firmware_version = db.Column(db.String(20), default='v2.3.1')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    zone = db.relationship('ParkingZone', backref='sensors')

class SensorReading(db.Model):
    """Time-series log of readings pushed by a sensor (simulated or real device)."""
    __tablename__ = 'sensor_readings'
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    sensor_id = db.Column(db.String(36), db.ForeignKey('iot_sensors.id'), nullable=False)
    value = db.Column(db.String(50), nullable=False)
    recorded_at = db.Column(db.DateTime, default=datetime.utcnow)
    sensor = db.relationship('IoTSensor', backref='readings')

class GateLog(db.Model):
    """Entry/exit events recorded at the boom-barrier gate sensor, usually
    triggered by scanning the booking's Gate QR code."""
    __tablename__ = 'gate_logs'
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    booking_id = db.Column(db.String(36), db.ForeignKey('bookings.id'), nullable=False)
    parking_zone_id = db.Column(db.String(36), db.ForeignKey('parking_zones.id'), nullable=False)
    event_type = db.Column(db.String(10), nullable=False)   # 'entry' or 'exit'
    gate_code = db.Column(db.String(20))
    recorded_at = db.Column(db.DateTime, default=datetime.utcnow)
    booking = db.relationship('Booking', backref='gate_logs')

class ReviewVote(db.Model):
    """Tracks 'helpful' votes on a review so a user can only vote once."""
    __tablename__ = 'review_votes'
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    review_id = db.Column(db.String(36), db.ForeignKey('zone_reviews.id'), nullable=False)
    user_id = db.Column(db.String(36), db.ForeignKey('users.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

# ============================================================================
# KARNATAKA PARKING DATA
# ============================================================================
KARNATAKA_PARKING_DATA = [
    # BENGALURU
    {'zone_name': 'MG Road Premium Parking', 'city': 'Bengaluru', 'district': 'Bengaluru Urban', 'location_type': 'Commercial', 'latitude': 12.9752, 'longitude': 77.6045, 'address': 'MG Road, Bengaluru', 'total_car_spaces': 150, 'total_bike_spaces': 300, 'hourly_car_rate': 80, 'hourly_bike_rate': 30, 'daily_car_rate': 400, 'daily_bike_rate': 150, 'phone': '080-2341-5678', 'amenities': 'CCTV, Lighting, EV Charging, Security', 'operating_hours': '24/7'},
    {'zone_name': 'Indiranagar Mall Parking', 'city': 'Bengaluru', 'district': 'Bengaluru Urban', 'location_type': 'Mall', 'latitude': 12.9716, 'longitude': 77.6412, 'address': 'Indiranagar Main Road, Bengaluru', 'total_car_spaces': 200, 'total_bike_spaces': 400, 'hourly_car_rate': 60, 'hourly_bike_rate': 25, 'daily_car_rate': 300, 'daily_bike_rate': 125, 'phone': '080-9988-7766', 'amenities': 'CCTV, Charging, WiFi, Restaurant', 'operating_hours': '6AM - 11PM'},
    {'zone_name': 'Koramangala Commercial Hub', 'city': 'Bengaluru', 'district': 'Bengaluru Urban', 'location_type': 'Commercial', 'latitude': 12.9352, 'longitude': 77.6245, 'address': 'Koramangala 5th Block, Bengaluru', 'total_car_spaces': 120, 'total_bike_spaces': 250, 'hourly_car_rate': 70, 'hourly_bike_rate': 28, 'daily_car_rate': 350, 'daily_bike_rate': 140, 'phone': '080-7766-5544', 'amenities': 'CCTV, Lighting, Security Guard, 24/7', 'operating_hours': '24/7'},
    {'zone_name': 'Whitefield IT Park Parking', 'city': 'Bengaluru', 'district': 'Bengaluru Urban', 'location_type': 'Corporate', 'latitude': 12.9698, 'longitude': 77.7499, 'address': 'Whitefield Main Road, Bengaluru', 'total_car_spaces': 300, 'total_bike_spaces': 500, 'hourly_car_rate': 50, 'hourly_bike_rate': 20, 'daily_car_rate': 250, 'daily_bike_rate': 100, 'phone': '080-4455-3322', 'amenities': 'CCTV, Lighting, WiFi, Security', 'operating_hours': '6AM - 10PM'},
    {'zone_name': 'JP Nagar Community Parking', 'city': 'Bengaluru', 'district': 'Bengaluru Urban', 'location_type': 'Residential', 'latitude': 12.9079, 'longitude': 77.5944, 'address': 'JP Nagar 3rd Phase, Bengaluru', 'total_car_spaces': 80, 'total_bike_spaces': 150, 'hourly_car_rate': 40, 'hourly_bike_rate': 15, 'daily_car_rate': 200, 'daily_bike_rate': 75, 'phone': '080-5566-7788', 'amenities': 'Lighting, Security, Covered', 'operating_hours': '24/7'},
    {'zone_name': 'Marathahalli Business Complex', 'city': 'Bengaluru', 'district': 'Bengaluru Urban', 'location_type': 'Corporate', 'latitude': 12.9591, 'longitude': 77.6974, 'address': 'Marathahalli, Bengaluru', 'total_car_spaces': 200, 'total_bike_spaces': 350, 'hourly_car_rate': 55, 'hourly_bike_rate': 22, 'daily_car_rate': 275, 'daily_bike_rate': 110, 'phone': '080-6677-5544', 'amenities': 'CCTV, Lighting, 24/7 Staff, WiFi', 'operating_hours': '24/7'},
    # MYSURU
    {'zone_name': 'Mysuru Palace Tourist Parking', 'city': 'Mysuru', 'district': 'Mysuru', 'location_type': 'Tourist', 'latitude': 12.3051, 'longitude': 76.6551, 'address': 'Sayyaji Rao Road, Near Palace', 'total_car_spaces': 200, 'total_bike_spaces': 300, 'hourly_car_rate': 50, 'hourly_bike_rate': 20, 'daily_car_rate': 250, 'daily_bike_rate': 100, 'phone': '0821-2411-111', 'amenities': 'CCTV, Lighting, Tourist Info, Guide', 'operating_hours': '6AM - 10PM'},
    {'zone_name': 'Mysuru Market Street Parking', 'city': 'Mysuru', 'district': 'Mysuru', 'location_type': 'Commercial', 'latitude': 12.2988, 'longitude': 76.6554, 'address': 'Market Street, Mysuru', 'total_car_spaces': 100, 'total_bike_spaces': 200, 'hourly_car_rate': 45, 'hourly_bike_rate': 18, 'daily_car_rate': 225, 'daily_bike_rate': 90, 'phone': '0821-2345-678', 'amenities': 'CCTV, Lighting, Security', 'operating_hours': '7AM - 9PM'},
    {'zone_name': 'Mysuru Railway Station Parking', 'city': 'Mysuru', 'district': 'Mysuru', 'location_type': 'Transportation', 'latitude': 12.2958, 'longitude': 76.6394, 'address': 'Near Railway Station, Mysuru', 'total_car_spaces': 150, 'total_bike_spaces': 200, 'hourly_car_rate': 40, 'hourly_bike_rate': 15, 'daily_car_rate': 200, 'daily_bike_rate': 80, 'phone': '0821-2422-333', 'amenities': 'Lighting, Security, Luggage', 'operating_hours': '24/7'},
    # MANGALORE
    {'zone_name': 'Mangalore Port Commercial Parking', 'city': 'Mangalore', 'district': 'Dakshina Kannada', 'location_type': 'Commercial', 'latitude': 12.8628, 'longitude': 74.8455, 'address': 'Near Port Authority, Mangalore', 'total_car_spaces': 120, 'total_bike_spaces': 200, 'hourly_car_rate': 40, 'hourly_bike_rate': 15, 'daily_car_rate': 200, 'daily_bike_rate': 80, 'phone': '0824-2255-666', 'amenities': 'CCTV, Lighting, Security, 24/7', 'operating_hours': '24/7'},
    {'zone_name': 'Mangalore Beach Parking', 'city': 'Mangalore', 'district': 'Dakshina Kannada', 'location_type': 'Tourist', 'latitude': 12.8697, 'longitude': 74.8597, 'address': 'Near Mangalore Beach, Mangalore', 'total_car_spaces': 100, 'total_bike_spaces': 180, 'hourly_car_rate': 35, 'hourly_bike_rate': 12, 'daily_car_rate': 175, 'daily_bike_rate': 60, 'phone': '0824-2266-777', 'amenities': 'Lighting, Beach Info, Picnic', 'operating_hours': '6AM - 9PM'},
    {'zone_name': 'Mangalore City Center Parking', 'city': 'Mangalore', 'district': 'Dakshina Kannada', 'location_type': 'Commercial', 'latitude': 12.8556, 'longitude': 74.8670, 'address': 'City Center, Mangalore', 'total_car_spaces': 110, 'total_bike_spaces': 190, 'hourly_car_rate': 45, 'hourly_bike_rate': 18, 'daily_car_rate': 225, 'daily_bike_rate': 90, 'phone': '0824-2277-888', 'amenities': 'CCTV, Lighting, Security', 'operating_hours': '7AM - 10PM'},
    # BELGAUM
    {'zone_name': 'Belgaum Railway Station Parking', 'city': 'Belgaum', 'district': 'Belagavi', 'location_type': 'Transportation', 'latitude': 15.8497, 'longitude': 75.6248, 'address': 'Near Railway Station, Belgaum', 'total_car_spaces': 90, 'total_bike_spaces': 150, 'hourly_car_rate': 35, 'hourly_bike_rate': 15, 'daily_car_rate': 175, 'daily_bike_rate': 75, 'phone': '0831-2244-555', 'amenities': 'CCTV, Lighting, Security, Luggage', 'operating_hours': '24/7'},
    {'zone_name': 'Belgaum City Center Parking', 'city': 'Belgaum', 'district': 'Belagavi', 'location_type': 'Commercial', 'latitude': 15.8626, 'longitude': 75.6350, 'address': 'Main Street, Belgaum', 'total_car_spaces': 80, 'total_bike_spaces': 130, 'hourly_car_rate': 30, 'hourly_bike_rate': 12, 'daily_car_rate': 150, 'daily_bike_rate': 60, 'phone': '0831-2255-666', 'amenities': 'CCTV, Lighting', 'operating_hours': '8AM - 8PM'},
    # HUBLI
    {'zone_name': 'Hubli Central Commercial Parking', 'city': 'Hubli', 'district': 'Dharwad', 'location_type': 'Commercial', 'latitude': 15.3647, 'longitude': 75.0955, 'address': 'Hubli City Center', 'total_car_spaces': 80, 'total_bike_spaces': 130, 'hourly_car_rate': 30, 'hourly_bike_rate': 12, 'daily_car_rate': 150, 'daily_bike_rate': 60, 'phone': '0836-2344-555', 'amenities': 'CCTV, Lighting, Security Guard', 'operating_hours': '7AM - 10PM'},
    {'zone_name': 'Hubli Railway Station Parking', 'city': 'Hubli', 'district': 'Dharwad', 'location_type': 'Transportation', 'latitude': 15.3569, 'longitude': 75.1268, 'address': 'Near Railway Station, Hubli', 'total_car_spaces': 100, 'total_bike_spaces': 150, 'hourly_car_rate': 35, 'hourly_bike_rate': 15, 'daily_car_rate': 175, 'daily_bike_rate': 75, 'phone': '0836-2355-666', 'amenities': 'CCTV, Lighting', 'operating_hours': '24/7'},
    # TUMKUR
    {'zone_name': 'Tumkur Market Area Parking', 'city': 'Tumkur', 'district': 'Tumkur', 'location_type': 'Commercial', 'latitude': 13.2197, 'longitude': 77.1147, 'address': 'Tumkur Market Area', 'total_car_spaces': 60, 'total_bike_spaces': 100, 'hourly_car_rate': 30, 'hourly_bike_rate': 12, 'daily_car_rate': 150, 'daily_bike_rate': 60, 'phone': '0816-2234-567', 'amenities': 'Lighting, Security, Covered', 'operating_hours': '7AM - 9PM'},
    {'zone_name': 'Tumkur Bus Stand Parking', 'city': 'Tumkur', 'district': 'Tumkur', 'location_type': 'Transportation', 'latitude': 13.2250, 'longitude': 77.1200, 'address': 'Near Bus Stand, Tumkur', 'total_car_spaces': 70, 'total_bike_spaces': 110, 'hourly_car_rate': 25, 'hourly_bike_rate': 10, 'daily_car_rate': 125, 'daily_bike_rate': 50, 'phone': '0816-2245-678', 'amenities': 'Lighting', 'operating_hours': '5AM - 11PM'},
    # KOLAR
    {'zone_name': 'Kolar City Center Parking', 'city': 'Kolar', 'district': 'Kolar', 'location_type': 'Commercial', 'latitude': 13.1281, 'longitude': 78.1286, 'address': 'Kolar City Center', 'total_car_spaces': 50, 'total_bike_spaces': 80, 'hourly_car_rate': 25, 'hourly_bike_rate': 10, 'daily_car_rate': 125, 'daily_bike_rate': 50, 'phone': '08153-233-456', 'amenities': 'Lighting, Security', 'operating_hours': '7AM - 9PM'},
    # CHIKMAGALUR
    {'zone_name': 'Chikmagalur Tourist Information Parking', 'city': 'Chikmagalur', 'district': 'Chikmagalur', 'location_type': 'Tourist', 'latitude': 13.3169, 'longitude': 75.7756, 'address': 'Chikmagalur City Center', 'total_car_spaces': 70, 'total_bike_spaces': 120, 'hourly_car_rate': 30, 'hourly_bike_rate': 12, 'daily_car_rate': 150, 'daily_bike_rate': 60, 'phone': '08262-226-789', 'amenities': 'CCTV, Lighting, Tourist Assistance', 'operating_hours': '6AM - 9PM'},
    {'zone_name': 'Chikmagalur Coffee Estate Parking', 'city': 'Chikmagalur', 'district': 'Chikmagalur', 'location_type': 'Tourist', 'latitude': 13.2950, 'longitude': 75.7500, 'address': 'Near Coffee Plantations, Chikmagalur', 'total_car_spaces': 80, 'total_bike_spaces': 130, 'hourly_car_rate': 25, 'hourly_bike_rate': 10, 'daily_car_rate': 125, 'daily_bike_rate': 50, 'phone': '08262-237-890', 'amenities': 'Parking, Security', 'operating_hours': '7AM - 7PM'},
    # UDUPI
    {'zone_name': 'Udupi Krishna Temple Parking', 'city': 'Udupi', 'district': 'Udupi', 'location_type': 'Religious', 'latitude': 13.3404, 'longitude': 74.7421, 'address': 'Near Krishna Temple, Udupi', 'total_car_spaces': 150, 'total_bike_spaces': 250, 'hourly_car_rate': 40, 'hourly_bike_rate': 15, 'daily_car_rate': 200, 'daily_bike_rate': 75, 'phone': '0820-2530-666', 'amenities': 'CCTV, Lighting, Prayer Hall, Wheelchair', 'operating_hours': '5AM - 10PM'},
    {'zone_name': 'Udupi Beach Parking', 'city': 'Udupi', 'district': 'Udupi', 'location_type': 'Tourist', 'latitude': 13.3350, 'longitude': 74.7485, 'address': 'Near Udupi Beach, Udupi', 'total_car_spaces': 120, 'total_bike_spaces': 180, 'hourly_car_rate': 35, 'hourly_bike_rate': 12, 'daily_car_rate': 175, 'daily_bike_rate': 60, 'phone': '0820-2541-777', 'amenities': 'Lighting, Beach Info', 'operating_hours': '6AM - 9PM'},
    # SHIMOGA
    {'zone_name': 'Shimoga City Center Parking', 'city': 'Shimoga', 'district': 'Shimoga', 'location_type': 'Commercial', 'latitude': 13.9299, 'longitude': 75.5681, 'address': 'Shimoga Main Road', 'total_car_spaces': 70, 'total_bike_spaces': 100, 'hourly_car_rate': 30, 'hourly_bike_rate': 12, 'daily_car_rate': 150, 'daily_bike_rate': 60, 'phone': '08182-245-333', 'amenities': 'Lighting, Security Guard', 'operating_hours': '7AM - 9PM'},
    {'zone_name': 'Shimoga Waterfall Tourist Parking', 'city': 'Shimoga', 'district': 'Shimoga', 'location_type': 'Tourist', 'latitude': 13.9700, 'longitude': 75.4800, 'address': 'Near Jog Falls, Shimoga', 'total_car_spaces': 90, 'total_bike_spaces': 140, 'hourly_car_rate': 25, 'hourly_bike_rate': 10, 'daily_car_rate': 125, 'daily_bike_rate': 50, 'phone': '08182-256-444', 'amenities': 'Parking, Security', 'operating_hours': '6AM - 7PM'},
    # DAVANGERE
    {'zone_name': 'Davangere Market Parking', 'city': 'Davangere', 'district': 'Davangere', 'location_type': 'Commercial', 'latitude': 14.4644, 'longitude': 75.9218, 'address': 'Davangere Main Market', 'total_car_spaces': 60, 'total_bike_spaces': 90, 'hourly_car_rate': 25, 'hourly_bike_rate': 10, 'daily_car_rate': 125, 'daily_bike_rate': 50, 'phone': '08192-231-555', 'amenities': 'Lighting, Security', 'operating_hours': '7AM - 9PM'},
    # GULBARGA
    {'zone_name': 'Gulbarga Fort Historical Parking', 'city': 'Gulbarga', 'district': 'Gulbarga', 'location_type': 'Tourist', 'latitude': 17.3297, 'longitude': 76.8294, 'address': 'Near Gulbarga Fort', 'total_car_spaces': 80, 'total_bike_spaces': 120, 'hourly_car_rate': 30, 'hourly_bike_rate': 12, 'daily_car_rate': 150, 'daily_bike_rate': 60, 'phone': '08472-223-444', 'amenities': 'CCTV, Lighting, Tourist Guide', 'operating_hours': '8AM - 6PM'},
    {'zone_name': 'Gulbarga City Center Parking', 'city': 'Gulbarga', 'district': 'Gulbarga', 'location_type': 'Commercial', 'latitude': 17.3245, 'longitude': 76.8350, 'address': 'Gulbarga City Center', 'total_car_spaces': 100, 'total_bike_spaces': 150, 'hourly_car_rate': 35, 'hourly_bike_rate': 15, 'daily_car_rate': 175, 'daily_bike_rate': 75, 'phone': '08472-234-555', 'amenities': 'CCTV, Lighting', 'operating_hours': '7AM - 10PM'},
    # BIJAPUR
    {'zone_name': 'Bijapur City Center Parking', 'city': 'Bijapur', 'district': 'Bijapur', 'location_type': 'Commercial', 'latitude': 16.8286, 'longitude': 75.7197, 'address': 'Bijapur City Center', 'total_car_spaces': 50, 'total_bike_spaces': 80, 'hourly_car_rate': 25, 'hourly_bike_rate': 10, 'daily_car_rate': 125, 'daily_bike_rate': 50, 'phone': '08352-255-666', 'amenities': 'Lighting, Security Guard', 'operating_hours': '7AM - 9PM'},
    # HASSAN
    {'zone_name': 'Hassan Temple Parking', 'city': 'Hassan', 'district': 'Hassan', 'location_type': 'Religious', 'latitude': 13.1982, 'longitude': 75.7499, 'address': 'Near Hassan Temple, Hassan', 'total_car_spaces': 100, 'total_bike_spaces': 150, 'hourly_car_rate': 30, 'hourly_bike_rate': 12, 'daily_car_rate': 150, 'daily_bike_rate': 60, 'phone': '08172-234-567', 'amenities': 'Lighting, Wheelchair Access', 'operating_hours': '5AM - 9PM'},
    {'zone_name': 'Hassan City Center Parking', 'city': 'Hassan', 'district': 'Hassan', 'location_type': 'Commercial', 'latitude': 13.2010, 'longitude': 75.7600, 'address': 'Hassan City Center, Hassan', 'total_car_spaces': 80, 'total_bike_spaces': 120, 'hourly_car_rate': 28, 'hourly_bike_rate': 11, 'daily_car_rate': 140, 'daily_bike_rate': 55, 'phone': '08172-245-678', 'amenities': 'CCTV, Lighting', 'operating_hours': '7AM - 9PM'},
]

# ============================================================================
# LOGIN MANAGER
# ============================================================================
@login_manager.user_loader
def load_user(user_id):
    return User.query.get(user_id)

# ============================================================================
# HELPERS
# ============================================================================
def validate_email(email):
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return re.match(pattern, email) is not None

def validate_phone(phone):
    pattern = r'^[6-9]\d{9}$'
    return re.match(pattern, phone) is not None

def generate_gate_code():
    """Short human-friendly code embedded in the entry/exit gate QR."""
    return f"GT-{uuid.uuid4().hex[:8].upper()}"

def build_upi_payload(upi_id, payee_name, amount, txn_note, txn_ref):
    """Builds a standard UPI deep-link string. Scannable by GPay/PhonePe/Paytm/BHIM."""
    import urllib.parse
    params = {
        'pa': upi_id, 'pn': payee_name, 'am': f"{amount:.2f}",
        'cu': 'INR', 'tn': txn_note, 'tr': txn_ref
    }
    return 'upi://pay?' + urllib.parse.urlencode(params)

def seed_iot_sensors_for_zone(zone):
    """Creates a realistic mix of IoT devices for a parking zone:
    - 1 slot-level ultrasonic sensor per ~4 spaces (sampled, not 1:1, to keep DB light)
    - 1 entry gate + 1 exit gate sensor
    - 1 CCTV vehicle counter if zone.has_cctv
    - 1 environmental sensor if covered/mall/airport type
    """
    import random
    sensors = []
    n_car_sensors = max(2, zone.total_car_spaces // 4)
    for i in range(n_car_sensors):
        sensors.append(IoTSensor(
            parking_zone_id=zone.id, device_code=f"{zone.id[:6]}-CS-{i+1:02d}",
            sensor_type='ultrasonic_slot', slot_label=f"C-{i+1}", vehicle_type='car',
            status=random.choices(['online', 'offline', 'fault'], weights=[92, 5, 3])[0],
            last_value=random.choice(['occupied', 'free']),
            battery_pct=random.randint(55, 100), signal_strength=random.randint(60, 100)
        ))
    n_bike_sensors = max(1, zone.total_bike_spaces // 6)
    for i in range(n_bike_sensors):
        sensors.append(IoTSensor(
            parking_zone_id=zone.id, device_code=f"{zone.id[:6]}-BS-{i+1:02d}",
            sensor_type='ultrasonic_slot', slot_label=f"B-{i+1}", vehicle_type='bike',
            status=random.choices(['online', 'offline', 'fault'], weights=[92, 5, 3])[0],
            last_value=random.choice(['occupied', 'free']),
            battery_pct=random.randint(55, 100), signal_strength=random.randint(60, 100)
        ))
    sensors.append(IoTSensor(parking_zone_id=zone.id, device_code=f"{zone.id[:6]}-GATE-IN",
        sensor_type='entry_gate', status='online', last_value='idle', battery_pct=100, signal_strength=95))
    sensors.append(IoTSensor(parking_zone_id=zone.id, device_code=f"{zone.id[:6]}-GATE-OUT",
        sensor_type='exit_gate', status='online', last_value='idle', battery_pct=100, signal_strength=95))
    if zone.has_cctv:
        sensors.append(IoTSensor(parking_zone_id=zone.id, device_code=f"{zone.id[:6]}-CAM-01",
            sensor_type='cctv_count', status='online', last_value='0', battery_pct=100, signal_strength=98))
    if zone.location_type in ('Mall', 'Airport', 'Multi-Level', 'Commercial'):
        sensors.append(IoTSensor(parking_zone_id=zone.id, device_code=f"{zone.id[:6]}-ENV-01",
            sensor_type='env', status='online', last_value='temp:28C,hum:55%', battery_pct=100, signal_strength=90))
    db.session.bulk_save_objects(sensors)

def simulate_sensor_tick(zone=None):
    """Randomly flips a few sensor readings to mimic a live IoT feed.
    Called on-demand from the IoT dashboard / API rather than via a background
    thread, since this app runs as a simple single-process Flask dev server."""
    import random
    query = IoTSensor.query
    if zone is not None:
        query = query.filter_by(parking_zone_id=zone.id)
    sensors = query.filter(IoTSensor.sensor_type == 'ultrasonic_slot').all()
    sample = random.sample(sensors, min(len(sensors), max(1, len(sensors) // 5))) if sensors else []
    for s in sample:
        if s.status == 'offline':
            continue
        s.last_value = random.choice(['occupied', 'free'])
        s.last_ping = datetime.utcnow()
        s.battery_pct = max(5, s.battery_pct - random.choice([0, 0, 1]))
        reading = SensorReading(sensor_id=s.id, value=s.last_value)
        db.session.add(reading)
    db.session.commit()

def init_db():
    with app.app_context():
        db.create_all()
        if ParkingZone.query.first() is None:
            for zone_data in KARNATAKA_PARKING_DATA:
                zone_data['available_car_spaces'] = zone_data['total_car_spaces']
                zone_data['available_bike_spaces'] = zone_data['total_bike_spaces']
                amenities_text = (zone_data.get('amenities') or '').lower()
                zone_data['has_ev_charging'] = 'charging' in amenities_text or 'ev' in amenities_text
                zone_data['has_cctv'] = 'cctv' in amenities_text
                zone = ParkingZone(**zone_data)
                db.session.add(zone)
            db.session.commit()
            # Seed IoT sensor fleet for every zone once data exists
            for zone in ParkingZone.query.all():
                seed_iot_sensors_for_zone(zone)
            db.session.commit()
            print(f"✓ DB initialized with {len(KARNATAKA_PARKING_DATA)} parking zones!")
            print(f"✓ IoT sensor fleet seeded: {IoTSensor.query.count()} devices across all zones")

# ============================================================================
# ROUTES - AUTH
# ============================================================================
@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('home'))
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip().lower()
        phone = request.form.get('phone', '').strip()
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')
        errors = []
        if not username or len(username) < 3:
            errors.append('Username must be at least 3 characters')
        if not email or not validate_email(email):
            errors.append('Invalid email format')
        if not phone or not validate_phone(phone):
            errors.append('Invalid phone (10 digits, start with 6-9)')
        if not password or len(password) < 6:
            errors.append('Password must be at least 6 characters')
        if password != confirm_password:
            errors.append('Passwords do not match')
        if User.query.filter_by(username=username).first():
            errors.append('Username already exists')
        if User.query.filter_by(email=email).first():
            errors.append('Email already registered')
        if errors:
            for error in errors:
                flash(error, 'danger')
            return redirect(url_for('register'))
        user = User(username=username, email=email, phone=phone)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        flash('✓ Registration successful! Please login.', 'success')
        return redirect(url_for('login'))
    return render_template_string(REGISTER_TEMPLATE)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('home'))
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        user = User.query.filter_by(username=username).first()
        if user is None or not user.check_password(password):
            flash('✗ Invalid username or password', 'danger')
            return redirect(url_for('login'))
        login_user(user, remember=request.form.get('remember_me'))
        flash(f'✓ Welcome back, {user.username}!', 'success')
        next_page = request.args.get('next')
        return redirect(next_page) if next_page else redirect(url_for('home'))
    return render_template_string(LOGIN_TEMPLATE)

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('✓ Logged out successfully!', 'success')
    return redirect(url_for('home'))

# ============================================================================
# ROUTES - MAIN
# ============================================================================
@app.route('/')
def home():
    total_zones = ParkingZone.query.count()
    available_spaces = db.session.query(
        db.func.sum(ParkingZone.available_car_spaces + ParkingZone.available_bike_spaces)
    ).scalar() or 0
    total_bookings = Booking.query.count()
    user_count = User.query.count()
    cities_count = db.session.query(ParkingZone.city).distinct().count()
    sensor_count = IoTSensor.query.count()
    sensors_online = IoTSensor.query.filter_by(status='online').count()
    review_count = ZoneReview.query.count()
    stats = {
        'total_zones': total_zones,
        'available_spaces': available_spaces,
        'total_bookings': total_bookings,
        'total_users': user_count,
        'cities_count': cities_count,
        'sensor_count': sensor_count,
        'sensors_online': sensors_online,
        'review_count': review_count
    }
    return render_template_string(HOME_TEMPLATE, stats=stats)

@app.route('/about')
def about():
    return render_template_string(ABOUT_TEMPLATE)

@app.route('/contact', methods=['GET', 'POST'])
def contact():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip()
        phone = request.form.get('phone', '').strip()
        message = request.form.get('message', '').strip()
        if name and email and phone and message:
            contact_msg = ContactMessage(name=name, email=email, phone=phone, message=message)
            db.session.add(contact_msg)
            db.session.commit()
            flash("✓ Message received! We'll contact you soon.", 'success')
            return redirect(url_for('contact'))
        flash('✗ All fields are required', 'danger')
    return render_template_string(CONTACT_TEMPLATE)

# ============================================================================
# ROUTES - PARKING
# ============================================================================
@app.route('/search', methods=['GET', 'POST'])
def search():
    cities = [city[0] for city in db.session.query(ParkingZone.city).distinct().order_by(ParkingZone.city).all()]
    location_types = [t[0] for t in db.session.query(ParkingZone.location_type).distinct().order_by(ParkingZone.location_type).all()]
    zones = []
    search_params = {'city': '', 'vehicle_type': 'car', 'location_type': ''}
    selected_zone_id = request.args.get('selected_zone_id', '')

    if request.method == 'POST':
        city = request.form.get('city', '').strip()
        vehicle_type = request.form.get('vehicle_type', 'car')
        loc_type = request.form.get('location_type', '')
        search_params = {'city': city, 'vehicle_type': vehicle_type, 'location_type': loc_type}
        if city:
            query = ParkingZone.query.filter_by(city=city, is_active=True)
            if loc_type:
                query = query.filter_by(location_type=loc_type)
            if vehicle_type == 'car':
                query = query.filter(ParkingZone.available_car_spaces > 0)
            elif vehicle_type == 'bike':
                query = query.filter(ParkingZone.available_bike_spaces > 0)
            zones = query.all()
            if zones:
                selected_zone_id = zones[0].id
        if not zones and city:
            flash(f'✗ No parking available in {city}', 'info')

    return render_template_string(SEARCH_TEMPLATE, cities=cities, zones=zones,
                                  search_params=search_params, selected_zone_id=selected_zone_id,
                                  location_types=location_types)

@app.route('/zone/<zone_id>')
def zone_details(zone_id):
    zone = ParkingZone.query.get(zone_id)
    if not zone:
        flash('✗ Zone not found', 'danger')
        return redirect(url_for('search'))
    reviews = ZoneReview.query.filter_by(parking_zone_id=zone_id).order_by(ZoneReview.created_at.desc()).limit(5).all()
    all_reviews_count = ZoneReview.query.filter_by(parking_zone_id=zone_id).count()
    avg_rating = 0
    rating_breakdown = {5: 0, 4: 0, 3: 0, 2: 0, 1: 0}
    if all_reviews_count:
        all_ratings = [r.rating for r in ZoneReview.query.filter_by(parking_zone_id=zone_id).all()]
        avg_rating = round(sum(all_ratings) / len(all_ratings), 1)
        for r in all_ratings:
            rating_breakdown[r] = rating_breakdown.get(r, 0) + 1
    is_favorite = False
    user_voted_review_ids = []
    if current_user.is_authenticated:
        is_favorite = FavoriteZone.query.filter_by(user_id=current_user.id, parking_zone_id=zone_id).first() is not None
        user_voted_review_ids = [v.review_id for v in ReviewVote.query.filter_by(user_id=current_user.id).all()]
    # IoT sensor summary for this zone
    sensors = IoTSensor.query.filter_by(parking_zone_id=zone_id).all()
    sensors_online = sum(1 for s in sensors if s.status == 'online')
    sensors_offline = sum(1 for s in sensors if s.status in ('offline', 'fault'))
    slot_sensors = [s for s in sensors if s.sensor_type == 'ultrasonic_slot']
    return render_template_string(ZONE_DETAILS_TEMPLATE, zone=zone, reviews=reviews,
                                  avg_rating=avg_rating, is_favorite=is_favorite,
                                  all_reviews_count=all_reviews_count, rating_breakdown=rating_breakdown,
                                  user_voted_review_ids=user_voted_review_ids,
                                  sensors_online=sensors_online, sensors_offline=sensors_offline,
                                  slot_sensors=slot_sensors)

@app.route('/book/<zone_id>', methods=['GET', 'POST'])
@login_required
def book_parking(zone_id):
    zone = ParkingZone.query.get(zone_id)
    if not zone:
        flash('✗ Parking zone not found', 'danger')
        return redirect(url_for('search'))

    if request.method == 'POST':
        vehicle_type = request.form.get('vehicle_type', 'car').strip()
        vehicle_number = request.form.get('vehicle_number', '').strip().upper()
        check_in_date = request.form.get('check_in_date', '')
        check_in_time = request.form.get('check_in_time', '')
        duration = float(request.form.get('duration', 1))
        rate_type = request.form.get('rate_type', 'hourly')
        errors = []
        if not vehicle_number or len(vehicle_number) < 4:
            errors.append('Invalid vehicle number')
        if vehicle_type == 'car' and zone.available_car_spaces <= 0:
            errors.append('No car spaces available')
        elif vehicle_type == 'bike' and zone.available_bike_spaces <= 0:
            errors.append('No bike spaces available')
        if not check_in_date or not check_in_time:
            errors.append('Select date and time')
        if errors:
            for error in errors:
                flash(f'✗ {error}', 'danger')
            return redirect(url_for('book_parking', zone_id=zone_id))
        try:
            check_in_datetime = datetime.strptime(f"{check_in_date} {check_in_time}", "%Y-%m-%d %H:%M")
            if check_in_datetime < datetime.now():
                flash('✗ Check-in must be in the future', 'danger')
                return redirect(url_for('book_parking', zone_id=zone_id))
            if rate_type == 'hourly':
                amount = (zone.hourly_car_rate if vehicle_type == 'car' else zone.hourly_bike_rate) * duration
            else:
                days = math.ceil(duration / 24)
                amount = (zone.daily_car_rate if vehicle_type == 'car' else zone.daily_bike_rate) * days
            check_out_datetime = check_in_datetime + timedelta(hours=duration)
            booking = Booking(
                user_id=current_user.id,
                parking_zone_id=zone_id,
                vehicle_type=vehicle_type,
                vehicle_number=vehicle_number,
                booking_date=datetime.strptime(check_in_date, "%Y-%m-%d").date(),
                check_in_time=check_in_datetime,
                check_out_time=check_out_datetime,
                duration_hours=duration,
                rate_type=rate_type,
                amount=round(amount, 2),
                status='confirmed',
                gate_code=generate_gate_code()
            )
            if vehicle_type == 'car':
                zone.available_car_spaces -= 1
            else:
                zone.available_bike_spaces -= 1
            db.session.add(booking)
            # Notification
            notif = Notification(user_id=current_user.id,
                message=f"Booking confirmed at {zone.zone_name}! Check-in: {check_in_datetime.strftime('%d %b %H:%M')}, Check-out: {check_out_datetime.strftime('%d %b %H:%M')}. Amount: ₹{round(amount,2)}",
                notification_type='success')
            db.session.add(notif)
            db.session.commit()
            flash(f'✓ Booking confirmed! Amount: ₹{booking.amount}', 'success')
            return redirect(url_for('booking_confirmation', booking_id=booking.id))
        except ValueError as e:
            flash('✗ Invalid date/time format', 'danger')
            return redirect(url_for('book_parking', zone_id=zone_id))

    return render_template_string(BOOK_TEMPLATE, zone=zone)

@app.route('/booking-confirmation/<booking_id>')
@login_required
def booking_confirmation(booking_id):
    booking = Booking.query.get(booking_id)
    if not booking or booking.user_id != current_user.id:
        flash('✗ Booking not found', 'danger')
        return redirect(url_for('home'))
    return render_template_string(CONFIRMATION_TEMPLATE, booking=booking)

@app.route('/my-bookings')
@login_required
def my_bookings():
    status_filter = request.args.get('status', '')
    query = Booking.query.filter_by(user_id=current_user.id)
    if status_filter:
        query = query.filter_by(status=status_filter)
    bookings = query.order_by(Booking.created_at.desc()).all()
    return render_template_string(MY_BOOKINGS_TEMPLATE, bookings=bookings, status_filter=status_filter)

@app.route('/cancel-booking/<booking_id>', methods=['POST'])
@login_required
def cancel_booking(booking_id):
    booking = Booking.query.get(booking_id)
    if not booking or booking.user_id != current_user.id:
        flash('✗ Booking not found', 'danger')
        return redirect(url_for('my_bookings'))
    if booking.status == 'cancelled':
        flash('✗ Already cancelled', 'info')
        return redirect(url_for('my_bookings'))
    zone = booking.parking_zone
    if booking.vehicle_type == 'car':
        zone.available_car_spaces += 1
    else:
        zone.available_bike_spaces += 1
    booking.status = 'cancelled'
    notif = Notification(user_id=current_user.id,
        message=f"Booking at {zone.zone_name} has been cancelled successfully.",
        notification_type='info')
    db.session.add(notif)
    db.session.commit()
    flash('✓ Booking cancelled successfully', 'success')
    return redirect(url_for('my_bookings'))

@app.route('/extend-booking/<booking_id>', methods=['POST'])
@login_required
def extend_booking(booking_id):
    booking = Booking.query.get(booking_id)
    if not booking or booking.user_id != current_user.id:
        return jsonify({'success': False, 'message': 'Booking not found'}), 404
    extra_hours = float(request.form.get('extra_hours', 1))
    zone = booking.parking_zone
    rate = zone.hourly_car_rate if booking.vehicle_type == 'car' else zone.hourly_bike_rate
    extra_amount = rate * extra_hours
    booking.check_out_time = booking.check_out_time + timedelta(hours=extra_hours)
    booking.duration_hours = (booking.duration_hours or 0) + extra_hours
    booking.amount = round(booking.amount + extra_amount, 2)
    db.session.commit()
    flash(f'✓ Booking extended by {extra_hours}h! Extra charge: ₹{extra_amount:.2f}', 'success')
    return redirect(url_for('my_bookings'))

@app.route('/parking-map')
def parking_map():
    zones = ParkingZone.query.filter_by(is_active=True).all()
    zones_data = [{
        'id': z.id, 'zone_name': z.zone_name, 'latitude': z.latitude, 'longitude': z.longitude,
        'address': z.address, 'available_car_spaces': z.available_car_spaces,
        'available_bike_spaces': z.available_bike_spaces, 'total_car_spaces': z.total_car_spaces,
        'total_bike_spaces': z.total_bike_spaces, 'phone': z.phone, 'amenities': z.amenities,
        'city': z.city, 'district': z.district, 'location_type': z.location_type,
        'hourly_car_rate': z.hourly_car_rate, 'hourly_bike_rate': z.hourly_bike_rate,
        'operating_hours': z.operating_hours
    } for z in zones]
    return render_template_string(PARKING_MAP_TEMPLATE, zones=zones_data)

@app.route('/api/map-data')
def api_map_data():
    zones = ParkingZone.query.filter_by(is_active=True).all()
    return jsonify([{
        'id': z.id, 'zone_name': z.zone_name, 'latitude': z.latitude, 'longitude': z.longitude,
        'address': z.address, 'available_car_spaces': z.available_car_spaces,
        'available_bike_spaces': z.available_bike_spaces, 'total_car_spaces': z.total_car_spaces,
        'total_bike_spaces': z.total_bike_spaces, 'phone': z.phone, 'amenities': z.amenities,
        'city': z.city, 'district': z.district, 'location_type': z.location_type,
        'hourly_car_rate': z.hourly_car_rate, 'hourly_bike_rate': z.hourly_bike_rate,
        'operating_hours': z.operating_hours
    } for z in zones])

# ============================================================================
# ROUTES - FAVORITES
# ============================================================================
@app.route('/add-favorite/<zone_id>', methods=['POST'])
@login_required
def add_favorite(zone_id):
    zone = ParkingZone.query.get(zone_id)
    if not zone:
        return jsonify({'success': False, 'message': 'Zone not found'}), 404
    existing = FavoriteZone.query.filter_by(user_id=current_user.id, parking_zone_id=zone_id).first()
    if existing:
        return jsonify({'success': False, 'message': 'Already in favorites'}), 400
    favorite = FavoriteZone(user_id=current_user.id, parking_zone_id=zone_id)
    db.session.add(favorite)
    notif = Notification(user_id=current_user.id, message=f"Added '{zone.zone_name}' to favorites!", notification_type='success')
    db.session.add(notif)
    db.session.commit()
    return jsonify({'success': True, 'message': 'Added to favorites!'}), 201

@app.route('/remove-favorite/<zone_id>', methods=['POST'])
@login_required
def remove_favorite(zone_id):
    favorite = FavoriteZone.query.filter_by(user_id=current_user.id, parking_zone_id=zone_id).first()
    if not favorite:
        return jsonify({'success': False, 'message': 'Not in favorites'}), 404
    db.session.delete(favorite)
    db.session.commit()
    return jsonify({'success': True, 'message': 'Removed from favorites'}), 200

@app.route('/my-favorites')
@login_required
def my_favorites():
    favorites = db.session.query(ParkingZone).join(
        FavoriteZone, ParkingZone.id == FavoriteZone.parking_zone_id
    ).filter(FavoriteZone.user_id == current_user.id).all()
    return render_template_string(FAVORITES_TEMPLATE, favorites=favorites)

# ============================================================================
# ROUTES - REVIEWS
# ============================================================================
@app.route('/review/<zone_id>', methods=['GET', 'POST'])
@login_required
def submit_review(zone_id):
    zone = ParkingZone.query.get(zone_id)
    if not zone:
        flash('Zone not found', 'danger')
        return redirect(url_for('search'))
    if request.method == 'POST':
        rating = int(request.form.get('rating', 5))
        comment = request.form.get('comment', '').strip()
        existing = ZoneReview.query.filter_by(user_id=current_user.id, parking_zone_id=zone_id).first()
        if existing:
            existing.rating = rating
            existing.comment = comment
        else:
            review = ZoneReview(user_id=current_user.id, parking_zone_id=zone_id, rating=rating, comment=comment)
            db.session.add(review)
        db.session.commit()
        flash('✓ Review submitted successfully!', 'success')
        return redirect(url_for('zone_details', zone_id=zone_id))
    existing_review = ZoneReview.query.filter_by(user_id=current_user.id, parking_zone_id=zone_id).first()
    return render_template_string(REVIEW_TEMPLATE, zone=zone, existing_review=existing_review)

@app.route('/api/zone-reviews/<zone_id>')
def api_zone_reviews(zone_id):
    reviews = ZoneReview.query.filter_by(parking_zone_id=zone_id).all()
    avg_rating = round(sum(r.rating for r in reviews) / len(reviews), 1) if reviews else 0
    return jsonify({
        'average_rating': avg_rating, 'total_reviews': len(reviews),
        'reviews': [{'rating': r.rating, 'comment': r.comment,
                     'created_at': r.created_at.strftime('%d %b %Y'),
                     'username': r.user_id[:8] + '***'} for r in reviews[:5]]
    })

@app.route('/review/<review_id>/helpful', methods=['POST'])
@login_required
def mark_review_helpful(review_id):
    review = ZoneReview.query.get(review_id)
    if not review:
        return jsonify({'success': False, 'message': 'Review not found'}), 404
    if review.user_id == current_user.id:
        return jsonify({'success': False, 'message': "You can't vote your own review"}), 400
    existing = ReviewVote.query.filter_by(review_id=review_id, user_id=current_user.id).first()
    if existing:
        return jsonify({'success': False, 'message': 'Already marked helpful'}), 400
    vote = ReviewVote(review_id=review_id, user_id=current_user.id)
    review.helpful_count = (review.helpful_count or 0) + 1
    db.session.add(vote)
    db.session.commit()
    return jsonify({'success': True, 'helpful_count': review.helpful_count}), 201

# ============================================================================
# ROUTES - PAYMENTS
# ============================================================================
@app.route('/payment/<booking_id>', methods=['GET', 'POST'])
@login_required
def make_payment(booking_id):
    booking = Booking.query.get(booking_id)
    if not booking or booking.user_id != current_user.id:
        flash('Booking not found', 'danger')
        return redirect(url_for('my_bookings'))
    if request.method == 'POST':
        method = request.form.get('payment_method', 'card')
        transaction_id = f"TXN{uuid.uuid4().hex[:12].upper()}"
        payment = Payment(booking_id=booking_id, user_id=current_user.id,
                          amount=booking.amount, transaction_id=transaction_id,
                          method=method)
        if method == 'upi_qr':
            payment.upi_ref = f"UPI{uuid.uuid4().hex[:10].upper()}"
        booking.payment_status = 'paid'
        db.session.add(payment)
        notif = Notification(user_id=current_user.id,
            message=f"Payment of ₹{booking.amount} received! TXN: {transaction_id}",
            notification_type='success')
        db.session.add(notif)
        db.session.commit()
        flash(f'✓ Payment successful! TXN: {transaction_id}', 'success')
        return redirect(url_for('booking_confirmation', booking_id=booking_id))
    zone = booking.parking_zone
    upi_payload = build_upi_payload(
        upi_id=zone.upi_id or 'smartpark@upi',
        payee_name=zone.zone_name.replace('&', 'and')[:40],
        amount=booking.amount,
        txn_note=f"Parking-{booking.id[:8]}",
        txn_ref=booking.id[:12]
    )
    return render_template_string(PAYMENT_TEMPLATE, booking=booking, upi_payload=upi_payload)

@app.route('/api/confirm-upi/<booking_id>', methods=['POST'])
@login_required
def api_confirm_upi(booking_id):
    """Simulated callback that a real UPI PSP webhook would normally trigger
    once the person scans the QR and approves the payment in their app."""
    booking = Booking.query.get(booking_id)
    if not booking or booking.user_id != current_user.id:
        return jsonify({'success': False, 'message': 'Booking not found'}), 404
    if booking.payment_status == 'paid':
        return jsonify({'success': True, 'message': 'Already paid'}), 200
    transaction_id = f"TXN{uuid.uuid4().hex[:12].upper()}"
    upi_ref = f"UPI{uuid.uuid4().hex[:10].upper()}"
    payment = Payment(booking_id=booking_id, user_id=current_user.id, amount=booking.amount,
                      transaction_id=transaction_id, method='upi_qr', upi_ref=upi_ref)
    booking.payment_status = 'paid'
    db.session.add(payment)
    notif = Notification(user_id=current_user.id,
        message=f"UPI payment of ₹{booking.amount} confirmed! Ref: {upi_ref}", notification_type='success')
    db.session.add(notif)
    db.session.commit()
    return jsonify({'success': True, 'transaction_id': transaction_id, 'upi_ref': upi_ref}), 201
    return render_template_string(PAYMENT_TEMPLATE, booking=booking)

# ============================================================================
# ROUTES - NOTIFICATIONS
# ============================================================================
@app.route('/api/notifications')
@login_required
def api_notifications():
    notifications = Notification.query.filter_by(user_id=current_user.id).order_by(Notification.created_at.desc()).limit(10).all()
    return jsonify({
        'unread_count': Notification.query.filter_by(user_id=current_user.id, is_read=False).count(),
        'notifications': [{'id': n.id, 'message': n.message, 'type': n.notification_type,
                           'is_read': n.is_read, 'created_at': n.created_at.strftime('%d %b %H:%M')} for n in notifications]
    })

@app.route('/mark-notification-read/<notification_id>', methods=['POST'])
@login_required
def mark_notification_read(notification_id):
    notif = Notification.query.get(notification_id)
    if notif and notif.user_id == current_user.id:
        notif.is_read = True
        db.session.commit()
        return jsonify({'success': True}), 200
    return jsonify({'success': False}), 404

@app.route('/mark-all-read', methods=['POST'])
@login_required
def mark_all_read():
    Notification.query.filter_by(user_id=current_user.id, is_read=False).update({'is_read': True})
    db.session.commit()
    return jsonify({'success': True})

# ============================================================================
# ROUTES - DASHBOARD
# ============================================================================
@app.route('/dashboard')
@login_required
def dashboard():
    total_bookings = Booking.query.filter_by(user_id=current_user.id).count()
    active_bookings = Booking.query.filter_by(user_id=current_user.id, status='confirmed').count()
    cancelled_bookings = Booking.query.filter_by(user_id=current_user.id, status='cancelled').count()
    total_spent = db.session.query(db.func.sum(Booking.amount)).filter_by(user_id=current_user.id).scalar() or 0
    favorite_count = FavoriteZone.query.filter_by(user_id=current_user.id).count()
    recent_bookings = Booking.query.filter_by(user_id=current_user.id).order_by(Booking.created_at.desc()).limit(5).all()
    return render_template_string(DASHBOARD_TEMPLATE,
        total_bookings=total_bookings, active_bookings=active_bookings,
        cancelled_bookings=cancelled_bookings, total_spent=total_spent,
        favorite_count=favorite_count, recent_bookings=recent_bookings)

# ============================================================================
# API - LIVE SPACE COUNT
# ============================================================================
@app.route('/api/zone-spaces/<zone_id>')
def api_zone_spaces(zone_id):
    zone = ParkingZone.query.get(zone_id)
    if not zone:
        return jsonify({'error': 'Not found'}), 404
    return jsonify({
        'available_car_spaces': zone.available_car_spaces,
        'total_car_spaces': zone.total_car_spaces,
        'available_bike_spaces': zone.available_bike_spaces,
        'total_bike_spaces': zone.total_bike_spaces,
        'car_pct': round((zone.available_car_spaces / zone.total_car_spaces) * 100) if zone.total_car_spaces else 0,
        'bike_pct': round((zone.available_bike_spaces / zone.total_bike_spaces) * 100) if zone.total_bike_spaces else 0,
    })

# ============================================================================
# ROUTES - IoT SENSOR NETWORK
# ============================================================================
@app.route('/iot-dashboard')
@login_required
def iot_dashboard():
    """Live fleet view of every IoT device across all zones. Ticks the
    simulator once per page load so values look 'live' without a background
    worker process."""
    simulate_sensor_tick()
    zones = ParkingZone.query.filter_by(is_active=True).order_by(ParkingZone.zone_name).all()
    zone_id_filter = request.args.get('zone_id', '')
    query = IoTSensor.query
    if zone_id_filter:
        query = query.filter_by(parking_zone_id=zone_id_filter)
    sensors = query.order_by(IoTSensor.sensor_type, IoTSensor.device_code).all()
    total = len(sensors)
    online = sum(1 for s in sensors if s.status == 'online')
    offline = sum(1 for s in sensors if s.status == 'offline')
    fault = sum(1 for s in sensors if s.status == 'fault')
    low_battery = [s for s in sensors if s.battery_pct is not None and s.battery_pct < 20]
    return render_template_string(IOT_DASHBOARD_TEMPLATE, zones=zones, sensors=sensors,
        zone_id_filter=zone_id_filter, total=total, online=online, offline=offline,
        fault=fault, low_battery=low_battery)

@app.route('/api/iot/zone/<zone_id>')
def api_iot_zone(zone_id):
    """Live JSON snapshot of a zone's sensor fleet, polled by the zone-details
    page to animate slot occupancy without a full refresh."""
    simulate_sensor_tick(ParkingZone.query.get(zone_id))
    sensors = IoTSensor.query.filter_by(parking_zone_id=zone_id).all()
    return jsonify({
        'sensors': [{
            'id': s.id, 'device_code': s.device_code, 'sensor_type': s.sensor_type,
            'slot_label': s.slot_label, 'vehicle_type': s.vehicle_type, 'status': s.status,
            'last_value': s.last_value, 'battery_pct': s.battery_pct,
            'signal_strength': s.signal_strength,
            'last_ping': s.last_ping.strftime('%H:%M:%S') if s.last_ping else None
        } for s in sensors]
    })

@app.route('/api/iot/ingest', methods=['POST'])
def api_iot_ingest():
    """Real-device ingestion endpoint. An actual ESP32/Arduino unit (or any
    HTTP-capable microcontroller) posts JSON here:
      { "device_code": "...", "value": "occupied", "battery_pct": 87 }
    No login required since this is meant for hardware in the field, but it
    only accepts updates for device codes that already exist in the DB."""
    data = request.get_json(silent=True) or {}
    device_code = data.get('device_code', '').strip()
    value = data.get('value')
    if not device_code or value is None:
        return jsonify({'success': False, 'message': 'device_code and value are required'}), 400
    sensor = IoTSensor.query.filter_by(device_code=device_code).first()
    if not sensor:
        return jsonify({'success': False, 'message': 'Unknown device_code'}), 404
    sensor.last_value = str(value)
    sensor.status = data.get('status', 'online')
    sensor.last_ping = datetime.utcnow()
    if 'battery_pct' in data:
        sensor.battery_pct = int(data['battery_pct'])
    if 'signal_strength' in data:
        sensor.signal_strength = int(data['signal_strength'])
    db.session.add(SensorReading(sensor_id=sensor.id, value=str(value)))
    db.session.commit()
    return jsonify({'success': True, 'sensor_id': sensor.id}), 200

# ============================================================================
# ROUTES - ENTRY/EXIT GATE QR SCANNING
# ============================================================================
@app.route('/gate-scan/<gate_code>/<action>', methods=['GET', 'POST'])
def gate_scan(gate_code, action):
    """Simulates the boom-barrier gate's QR scanner. In real life this URL
    would be hit by a gate-side reader/phone app, not typed manually — the
    QR code on the booking confirmation page encodes exactly this link."""
    if action not in ('entry', 'exit'):
        flash('✗ Invalid gate action', 'danger')
        return redirect(url_for('home'))
    booking = Booking.query.filter_by(gate_code=gate_code).first()
    if not booking:
        flash('✗ Gate code not recognized', 'danger')
        return redirect(url_for('home'))
    zone = booking.parking_zone
    now = datetime.utcnow()
    if action == 'entry':
        if booking.checked_in_at:
            flash('ℹ Vehicle already checked in', 'info')
        else:
            booking.checked_in_at = now
            log = GateLog(booking_id=booking.id, parking_zone_id=zone.id, event_type='entry', gate_code=gate_code)
            db.session.add(log)
            gate_sensor = IoTSensor.query.filter_by(parking_zone_id=zone.id, sensor_type='entry_gate').first()
            if gate_sensor:
                gate_sensor.last_value = 'vehicle_passed'
                gate_sensor.last_ping = now
            notif = Notification(user_id=booking.user_id,
                message=f"🚧 Entry gate opened at {zone.zone_name}. Vehicle {booking.vehicle_number} checked in.",
                notification_type='info')
            db.session.add(notif)
            db.session.commit()
            flash('✓ Entry gate opened! Welcome.', 'success')
    else:
        if booking.checked_out_at:
            flash('ℹ Vehicle already checked out', 'info')
        else:
            booking.checked_out_at = now
            log = GateLog(booking_id=booking.id, parking_zone_id=zone.id, event_type='exit', gate_code=gate_code)
            db.session.add(log)
            gate_sensor = IoTSensor.query.filter_by(parking_zone_id=zone.id, sensor_type='exit_gate').first()
            if gate_sensor:
                gate_sensor.last_value = 'vehicle_passed'
                gate_sensor.last_ping = now
            if booking.status != 'cancelled':
                if booking.vehicle_type == 'car':
                    zone.available_car_spaces = min(zone.total_car_spaces, zone.available_car_spaces + 1)
                else:
                    zone.available_bike_spaces = min(zone.total_bike_spaces, zone.available_bike_spaces + 1)
            notif = Notification(user_id=booking.user_id,
                message=f"🚧 Exit gate opened at {zone.zone_name}. Vehicle {booking.vehicle_number} checked out. Drive safe!",
                notification_type='success')
            db.session.add(notif)
            db.session.commit()
            flash('✓ Exit gate opened! Thanks for parking with us.', 'success')
    return redirect(url_for('booking_confirmation', booking_id=booking.id))

@app.route('/api/check-overstay/<booking_id>')
@login_required
def api_check_overstay(booking_id):
    """Lightweight polling endpoint the confirmation page calls so the IoT
    system can nudge a notification if the vehicle is still parked past its
    booked check-out time."""
    booking = Booking.query.get(booking_id)
    if not booking or booking.user_id != current_user.id:
        return jsonify({'overstayed': False}), 404
    overstayed = False
    if booking.check_out_time and not booking.checked_out_at and datetime.utcnow() > booking.check_out_time:
        overstayed = True
        if not booking.overstay_alerted:
            booking.overstay_alerted = True
            notif = Notification(user_id=booking.user_id,
                message=f"⚠️ Overstay alert: your booking at {booking.parking_zone.zone_name} expired. Extend it or move your vehicle to avoid extra charges.",
                notification_type='danger')
            db.session.add(notif)
            db.session.commit()
    return jsonify({'overstayed': overstayed})

# ============================================================================
# BASE TEMPLATE
# ============================================================================
BASE_TEMPLATE = '''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{% block title %}SmartPark IoT{% endblock %}</title>
<link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.css">
<style>
* { margin:0; padding:0; box-sizing:border-box; }
body { font-family:'Segoe UI',sans-serif; background:#f5f7fa; color:#2c3e50; }
.navbar { background:linear-gradient(135deg,#667eea,#764ba2); box-shadow:0 4px 15px rgba(0,0,0,.2); padding:1rem 0; }
.navbar-brand { font-size:1.8rem; font-weight:900; color:white!important; letter-spacing:1px; }
.nav-link { color:rgba(255,255,255,.85)!important; transition:all .3s; font-weight:500; margin:0 .3rem; }
.nav-link:hover { color:white!important; transform:translateY(-2px); }
.main-container { min-height:calc(100vh - 200px); padding:2rem 0; }
.card { border:none; border-radius:15px; box-shadow:0 5px 15px rgba(0,0,0,.1); transition:all .3s; }
.card:hover { transform:translateY(-6px); box-shadow:0 10px 25px rgba(0,0,0,.15); }
.card-header { background:linear-gradient(135deg,#667eea,#764ba2); color:white; border-radius:15px 15px 0 0!important; padding:1.5rem 2rem; font-weight:600; }
.btn { border-radius:10px; transition:all .3s; font-weight:600; padding:.6rem 1.2rem; }
.btn-primary { background:linear-gradient(135deg,#667eea,#764ba2); border:none; }
.btn-primary:hover { transform:translateY(-2px); box-shadow:0 5px 15px rgba(102,126,234,.4); color:white; }
.form-control,.form-select { border-radius:10px; border:2px solid #ddd; padding:.7rem; }
.form-control:focus,.form-select:focus { border-color:#667eea; box-shadow:0 0 0 .2rem rgba(102,126,234,.25); }
.footer { background:linear-gradient(135deg,#2c3e50,#667eea); color:white; padding:3rem 0 1rem; margin-top:3rem; text-align:center; }
.alert { border-radius:10px; border:none; margin-bottom:1.5rem; }
.hero-section { background:linear-gradient(135deg,#667eea,#764ba2); color:white; padding:5rem 2rem; border-radius:15px; margin-bottom:3rem; text-align:center; box-shadow:0 10px 30px rgba(0,0,0,.2); }
.hero-title { font-size:2.8rem; font-weight:900; margin-bottom:1rem; }
.stat-card { text-align:center; padding:2rem; background:white; border-radius:15px; box-shadow:0 5px 15px rgba(0,0,0,.1); margin-bottom:1.5rem; border-top:5px solid #667eea; }
.stat-number { font-size:2.5rem; font-weight:900; color:#667eea; }
.feature-box { text-align:center; padding:2rem; border-radius:15px; background:white; box-shadow:0 5px 15px rgba(0,0,0,.1); transition:all .3s; margin-bottom:1.5rem; }
.feature-box:hover { transform:translateY(-10px); }
.feature-icon { font-size:3rem; color:#667eea; margin-bottom:1rem; }
.avail-bar { height:8px; border-radius:4px; background:#e9ecef; overflow:hidden; margin-top:4px; }
.avail-fill { height:100%; border-radius:4px; transition:width .4s; }
.avail-fill.green { background:#27ae60; }
.avail-fill.orange { background:#f39c12; }
.avail-fill.red { background:#e74c3c; }
.spinner-overlay { position:absolute; inset:0; display:flex; align-items:center; justify-content:center; background:rgba(255,255,255,.85); z-index:999; border-radius:15px; }
.badge { font-size:.78rem; padding:.4rem .7rem; border-radius:8px; }
.sensor-chip { display:inline-flex; align-items:center; gap:6px; padding:.45rem .8rem; border-radius:10px; font-size:.82rem; font-weight:600; background:#f5f7fa; border:1px solid #e2e6ee; }
.sensor-dot { width:9px; height:9px; border-radius:50%; display:inline-block; }
.sensor-dot.online { background:#27ae60; box-shadow:0 0 0 3px rgba(39,174,96,.18); }
.sensor-dot.offline { background:#95a5a6; }
.sensor-dot.fault { background:#e74c3c; box-shadow:0 0 0 3px rgba(231,76,60,.18); }
.slot-grid { display:grid; grid-template-columns:repeat(auto-fill,minmax(46px,1fr)); gap:6px; }
.slot-cell { aspect-ratio:1/1; border-radius:8px; display:flex; align-items:center; justify-content:center; font-size:.68rem; font-weight:700; color:white; }
.slot-cell.free { background:#27ae60; }
.slot-cell.occupied { background:#e74c3c; }
.slot-cell.offline { background:#bdc3c7; color:#555; }
.qr-box { background:white; padding:1rem; border-radius:14px; display:inline-block; box-shadow:0 4px 14px rgba(0,0,0,.08); border:1px solid #eee; }
.rating-bar-row { display:flex; align-items:center; gap:8px; font-size:.85rem; margin-bottom:4px; }
.rating-bar-track { flex:1; height:8px; background:#eef0f4; border-radius:4px; overflow:hidden; }
.rating-bar-fill { height:100%; background:linear-gradient(90deg,#f39c12,#f1c40f); border-radius:4px; }
.battery-pill { font-size:.7rem; padding:.15rem .5rem; border-radius:8px; background:#eef0f4; }
.gate-qr-card { border:2px dashed #667eea; border-radius:14px; padding:1.25rem; text-align:center; background:#f8f9ff; }
</style>
<script src="https://cdnjs.cloudflare.com/ajax/libs/qrcodejs/1.0.0/qrcode.min.js"></script>
{% block extra_css %}{% endblock %}
</head>
<body>
<nav class="navbar navbar-expand-lg navbar-dark">
  <div class="container-fluid">
    <a class="navbar-brand" href="{{ url_for('home') }}"><i class="fas fa-parking"></i> SmartPark IoT</a>
    <button class="navbar-toggler" type="button" data-bs-toggle="collapse" data-bs-target="#navbarNav"><span class="navbar-toggler-icon"></span></button>
    <div class="collapse navbar-collapse" id="navbarNav">
      <ul class="navbar-nav ms-auto">
        <li class="nav-item"><a class="nav-link" href="{{ url_for('home') }}"><i class="fas fa-home"></i> Home</a></li>
        <li class="nav-item"><a class="nav-link" href="{{ url_for('search') }}"><i class="fas fa-search"></i> Search</a></li>
        <li class="nav-item"><a class="nav-link" href="{{ url_for('parking_map') }}"><i class="fas fa-map"></i> Map</a></li>
        <li class="nav-item"><a class="nav-link" href="{{ url_for('iot_dashboard') }}"><i class="fas fa-satellite-dish"></i> IoT</a></li>
        <li class="nav-item"><a class="nav-link" href="{{ url_for('about') }}"><i class="fas fa-info-circle"></i> About</a></li>
        <li class="nav-item"><a class="nav-link" href="{{ url_for('contact') }}"><i class="fas fa-envelope"></i> Contact</a></li>
        {% if current_user.is_authenticated %}
        <li class="nav-item dropdown">
          <a class="nav-link dropdown-toggle" href="#" role="button" data-bs-toggle="dropdown">
            <i class="fas fa-bell"></i> <span class="badge bg-danger" id="notif-badge" style="display:none;">0</span>
          </a>
          <ul class="dropdown-menu dropdown-menu-end" id="notif-menu" style="min-width:320px; max-height:400px; overflow-y:auto;">
            <li class="px-3 py-2 text-muted small"><i class="fas fa-spinner fa-spin"></i> Loading...</li>
          </ul>
        </li>
        <li class="nav-item dropdown">
          <a class="nav-link dropdown-toggle" href="#" role="button" data-bs-toggle="dropdown">
            <i class="fas fa-user-circle"></i> {{ current_user.username }}
          </a>
          <ul class="dropdown-menu dropdown-menu-end">
            <li><a class="dropdown-item" href="{{ url_for('dashboard') }}"><i class="fas fa-chart-line"></i> Dashboard</a></li>
            <li><a class="dropdown-item" href="{{ url_for('my_bookings') }}"><i class="fas fa-ticket-alt"></i> My Bookings</a></li>
            <li><a class="dropdown-item" href="{{ url_for('my_favorites') }}"><i class="fas fa-heart"></i> Favorites</a></li>
            <li><hr class="dropdown-divider"></li>
            <li><a class="dropdown-item text-danger" href="{{ url_for('logout') }}"><i class="fas fa-sign-out-alt"></i> Logout</a></li>
          </ul>
        </li>
        {% else %}
        <li class="nav-item"><a class="nav-link" href="{{ url_for('login') }}"><i class="fas fa-sign-in-alt"></i> Login</a></li>
        <li class="nav-item"><a class="nav-link" href="{{ url_for('register') }}"><i class="fas fa-user-plus"></i> Register</a></li>
        {% endif %}
      </ul>
    </div>
  </div>
</nav>

<div class="main-container">
  <div class="container">
    {% with messages = get_flashed_messages(with_categories=true) %}
      {% if messages %}{% for cat, msg in messages %}
      <div class="alert alert-{{ 'danger' if cat == 'error' else cat }} alert-dismissible fade show" role="alert">
        <strong>{{ msg }}</strong>
        <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
      </div>
      {% endfor %}{% endif %}
    {% endwith %}
    {% block content %}{% endblock %}
  </div>
</div>

<footer class="footer">
  <div class="container">
    <div class="row mb-4">
      <div class="col-md-4">
        <h5><i class="fas fa-phone-alt"></i> Support</h5>
        <p><a href="tel:+918800999777" style="color:white;text-decoration:none;"><i class="fas fa-phone"></i> +91-8800-999-777</a></p>
        <p><a href="mailto:support@smartpark.com" style="color:white;text-decoration:none;"><i class="fas fa-envelope"></i> support@smartpark.com</a></p>
      </div>
      <div class="col-md-4">
        <h5><i class="fas fa-map-marker-alt"></i> Coverage</h5>
        <p>All Karnataka Cities</p>
        <p>30+ Parking Zones</p>
      </div>
      <div class="col-md-4">
        <h5><i class="fas fa-link"></i> Follow Us</h5>
        <p>
          <a href="#" style="color:white;margin:0 .5rem;"><i class="fab fa-facebook-f"></i></a>
          <a href="#" style="color:white;margin:0 .5rem;"><i class="fab fa-twitter"></i></a>
          <a href="#" style="color:white;margin:0 .5rem;"><i class="fab fa-instagram"></i></a>
        </p>
      </div>
    </div>
    <hr style="border-color:rgba(255,255,255,.3);">
    <p>&copy; SmartPark IoT. All Rights Reserved. &nbsp;|&nbsp; Developed by <strong>Ms. Lohar</strong></p>
  </div>
</footer>

<script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/js/bootstrap.bundle.min.js"></script>
<script src="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.js"></script>
<script>
{% if current_user.is_authenticated %}
function loadNotifications() {
  fetch('{{ url_for("api_notifications") }}')
    .then(r => r.json())
    .then(data => {
      const badge = document.getElementById('notif-badge');
      const menu = document.getElementById('notif-menu');
      if (badge) {
        if (data.unread_count > 0) { badge.textContent = data.unread_count; badge.style.display = 'inline-block'; }
        else { badge.style.display = 'none'; }
      }
      if (menu) {
        let html = '';
        if (data.notifications.length) {
          html += '<li class="px-3 py-1"><a href="#" class="small text-primary" onclick="markAllRead(event)">Mark all read</a></li><li><hr class="dropdown-divider my-1"></li>';
          html += data.notifications.map(n =>
            `<li><a class="dropdown-item py-2 ${n.is_read ? '' : 'fw-bold'}" onclick="markRead('${n.id}', event)" href="#">
              <span class="badge ${n.type==='success'?'bg-success':n.type==='info'?'bg-info':'bg-secondary'} me-1">&nbsp;</span>
              <span style="font-size:.82rem;white-space:normal;">${n.message.length>80?n.message.substring(0,80)+'...':n.message}</span><br>
              <small class="text-muted">${n.created_at}</small>
            </a></li>`
          ).join('');
        } else {
          html = '<li class="px-3 py-2 text-muted small">No notifications</li>';
        }
        menu.innerHTML = html;
      }
    }).catch(()=>{});
}
function markRead(id, e) { e && e.preventDefault(); fetch(`/mark-notification-read/${id}`, {method:'POST'}); loadNotifications(); }
function markAllRead(e) { e && e.preventDefault(); fetch('/mark-all-read', {method:'POST'}); loadNotifications(); }
loadNotifications();
setInterval(loadNotifications, 30000);
{% endif %}
</script>
{% block extra_js %}{% endblock %}
</body>
</html>'''

# ============================================================================
# LOGIN TEMPLATE
# ============================================================================
LOGIN_TEMPLATE = BASE_TEMPLATE.replace('{% block content %}{% endblock %}', '''
<div style="display:flex;justify-content:center;align-items:center;min-height:calc(100vh - 300px);">
  <div class="card" style="width:100%;max-width:440px;">
    <div class="card-header text-center">
      <div style="font-size:3rem;margin-bottom:.5rem;"><i class="fas fa-parking"></i></div>
      <h2 style="margin:0;">Welcome Back</h2>
      <p style="color:rgba(255,255,255,.85);margin:.3rem 0 0;">Sign in to SmartPark IoT</p>
    </div>
    <div class="card-body p-4">
      <form method="POST" action="{{ url_for('login') }}">
        <div class="mb-3">
          <label class="form-label fw-bold">Username</label>
          <input type="text" class="form-control" name="username" placeholder="Enter username" required autofocus>
        </div>
        <div class="mb-3">
          <label class="form-label fw-bold">Password</label>
          <input type="password" class="form-control" name="password" placeholder="Enter password" required>
        </div>
        <div class="mb-3 form-check">
          <input type="checkbox" class="form-check-input" id="remember" name="remember_me">
          <label class="form-check-label" for="remember">Remember Me</label>
        </div>
        <button type="submit" class="btn btn-primary w-100 py-2"><i class="fas fa-sign-in-alt"></i> Login</button>
      </form>
      <div class="text-center mt-3">Don't have an account? <a href="{{ url_for('register') }}" style="color:#667eea;font-weight:bold;">Register here</a></div>
    </div>
  </div>
</div>
''')

# ============================================================================
# REGISTER TEMPLATE
# ============================================================================
REGISTER_TEMPLATE = BASE_TEMPLATE.replace('{% block content %}{% endblock %}', '''
<div style="display:flex;justify-content:center;padding:1rem 0;">
  <div class="card" style="width:100%;max-width:500px;">
    <div class="card-header text-center">
      <div style="font-size:3rem;margin-bottom:.5rem;"><i class="fas fa-user-plus"></i></div>
      <h2 style="margin:0;">Create Account</h2>
      <p style="color:rgba(255,255,255,.85);margin:.3rem 0 0;">Join SmartPark IoT System</p>
    </div>
    <div class="card-body p-4">
      <form method="POST" action="{{ url_for('register') }}">
        <div class="mb-3">
          <label class="form-label fw-bold">Username</label>
          <input type="text" class="form-control" name="username" placeholder="Min 3 characters" required minlength="3" autofocus>
        </div>
        <div class="mb-3">
          <label class="form-label fw-bold">Email</label>
          <input type="email" class="form-control" name="email" placeholder="your@email.com" required>
        </div>
        <div class="mb-3">
          <label class="form-label fw-bold">Phone</label>
          <input type="tel" class="form-control" name="phone" placeholder="10-digit mobile number" required pattern="[6-9][0-9]{9}">
        </div>
        <div class="mb-3">
          <label class="form-label fw-bold">Password</label>
          <input type="password" class="form-control" name="password" placeholder="At least 6 characters" required minlength="6">
        </div>
        <div class="mb-3">
          <label class="form-label fw-bold">Confirm Password</label>
          <input type="password" class="form-control" name="confirm_password" placeholder="Re-enter password" required minlength="6">
        </div>
        <button type="submit" class="btn btn-primary w-100 py-2"><i class="fas fa-user-plus"></i> Create Account</button>
      </form>
      <div class="text-center mt-3">Already have an account? <a href="{{ url_for('login') }}" style="color:#667eea;font-weight:bold;">Login here</a></div>
    </div>
  </div>
</div>
''')

# ============================================================================
# HOME TEMPLATE
# ============================================================================
HOME_TEMPLATE = BASE_TEMPLATE.replace('{% block content %}{% endblock %}', '''
<div class="hero-section">
  <h1 class="hero-title"><i class="fas fa-parking"></i> SmartPark IoT</h1>
  <p style="font-size:1.2rem;margin-bottom:.5rem;opacity:.9;">Intelligent Parking Solutions Across Karnataka</p>
  <p style="font-size:.95rem;margin-bottom:2rem;opacity:.8;">Find, Book & Pay for Parking Spaces with Advanced IoT Technology</p>
  <div class="d-flex gap-2 justify-content-center flex-wrap">
    {% if current_user.is_authenticated %}
    <a href="{{ url_for('search') }}" class="btn btn-light btn-lg"><i class="fas fa-search"></i> Search Parking</a>
    <a href="{{ url_for('my_bookings') }}" class="btn btn-outline-light btn-lg"><i class="fas fa-ticket-alt"></i> My Bookings</a>
    {% else %}
    <a href="{{ url_for('login') }}" class="btn btn-light btn-lg"><i class="fas fa-sign-in-alt"></i> Login</a>
    <a href="{{ url_for('register') }}" class="btn btn-outline-light btn-lg"><i class="fas fa-user-plus"></i> Register Free</a>
    {% endif %}
    <a href="{{ url_for('parking_map') }}" class="btn btn-outline-light btn-lg"><i class="fas fa-map"></i> Live Map</a>
  </div>
</div>

<div class="row mb-4">
  <div class="col-md-3 col-6"><div class="stat-card"><div class="stat-number">{{ stats.total_zones }}</div><div class="text-muted mt-1"><i class="fas fa-parking"></i> Parking Zones</div></div></div>
  <div class="col-md-3 col-6"><div class="stat-card"><div class="stat-number" style="color:#27ae60;">{{ stats.available_spaces }}</div><div class="text-muted mt-1"><i class="fas fa-check-circle"></i> Available Spaces</div></div></div>
  <div class="col-md-3 col-6"><div class="stat-card"><div class="stat-number" style="color:#e74c3c;">{{ stats.total_bookings }}</div><div class="text-muted mt-1"><i class="fas fa-ticket-alt"></i> Bookings Made</div></div></div>
  <div class="col-md-3 col-6"><div class="stat-card"><div class="stat-number" style="color:#f39c12;">{{ stats.cities_count }}</div><div class="text-muted mt-1"><i class="fas fa-city"></i> Cities Covered</div></div></div>
</div>
<div class="row mb-4">
  <div class="col-md-4 col-6"><div class="stat-card"><div class="stat-number" style="color:#667eea;"><i class="fas fa-satellite-dish"></i> {{ stats.sensor_count }}</div><div class="text-muted mt-1">IoT Devices Deployed</div></div></div>
  <div class="col-md-4 col-6"><div class="stat-card"><div class="stat-number" style="color:#27ae60;">{{ stats.sensors_online }}</div><div class="text-muted mt-1"><i class="fas fa-wifi"></i> Sensors Online Now</div></div></div>
  <div class="col-md-4 col-12"><div class="stat-card"><div class="stat-number" style="color:#f1c40f;"><i class="fas fa-star"></i> {{ stats.review_count }}</div><div class="text-muted mt-1">Driver Reviews Submitted</div></div></div>
</div>

<h2 class="text-center mb-4" style="color:#2c3e50;">Why Choose SmartPark?</h2>
<div class="row mb-4">
  <div class="col-md-4"><div class="feature-box"><div class="feature-icon"><i class="fas fa-mobile-alt"></i></div><h5>Easy Booking</h5><p class="text-muted">Book in seconds with live availability</p></div></div>
  <div class="col-md-4"><div class="feature-box"><div class="feature-icon"><i class="fas fa-map-location-dot"></i></div><h5>Real-Time Maps</h5><p class="text-muted">Interactive Leaflet maps with live data</p></div></div>
  <div class="col-md-4"><div class="feature-box"><div class="feature-icon"><i class="fas fa-qrcode"></i></div><h5>Scan & Pay (UPI QR)</h5><p class="text-muted">Pay instantly with GPay, PhonePe or Paytm</p></div></div>
  <div class="col-md-4"><div class="feature-box"><div class="feature-icon"><i class="fas fa-satellite-dish"></i></div><h5>IoT Slot Sensors</h5><p class="text-muted">Ultrasonic sensors track every slot live</p></div></div>
  <div class="col-md-4"><div class="feature-box"><div class="feature-icon"><i class="fas fa-door-open"></i></div><h5>Smart Gate Entry</h5><p class="text-muted">Scan your gate QR for touchless entry/exit</p></div></div>
  <div class="col-md-4"><div class="feature-box"><div class="feature-icon"><i class="fas fa-charging-station"></i></div><h5>EV Charging Spots</h5><p class="text-muted">Find zones with electric vehicle charging</p></div></div>
  <div class="col-md-4"><div class="feature-box"><div class="feature-icon"><i class="fas fa-star"></i></div><h5>Reviews & Ratings</h5><p class="text-muted">Community-driven zone ratings with helpful votes</p></div></div>
  <div class="col-md-4"><div class="feature-box"><div class="feature-icon"><i class="fas fa-triangle-exclamation"></i></div><h5>Overstay Alerts</h5><p class="text-muted">Get notified before extra charges kick in</p></div></div>
  <div class="col-md-4"><div class="feature-box"><div class="feature-icon"><i class="fas fa-bell"></i></div><h5>Smart Alerts</h5><p class="text-muted">Real-time notifications on every action</p></div></div>
</div>

<div class="card p-0 mb-4" style="overflow:hidden;">
  <div class="card-header d-flex justify-content-between align-items-center">
    <h4 style="margin:0;"><i class="fas fa-map"></i> Live Parking Map — All Karnataka</h4>
    <a href="{{ url_for('parking_map') }}" class="btn btn-light btn-sm">Full Map</a>
  </div>
  <div style="position:relative;">
    <div id="homeMapSpinner" class="spinner-overlay"><div class="spinner-border text-primary" role="status"></div></div>
    <div id="homeMap" style="width:100%;height:420px;"></div>
  </div>
</div>

<div style="background:linear-gradient(135deg,#667eea,#764ba2);color:white;padding:3rem 2rem;border-radius:15px;text-align:center;">
  <h3>Ready to Find Your Perfect Parking?</h3>
  <p style="margin:1rem 0;opacity:.9;">Join thousands of drivers across Karnataka</p>
  {% if not current_user.is_authenticated %}
  <a href="{{ url_for('register') }}" class="btn btn-light btn-lg mt-2"><i class="fas fa-user-plus"></i> Get Started Free</a>
  {% else %}
  <a href="{{ url_for('search') }}" class="btn btn-light btn-lg mt-2"><i class="fas fa-search"></i> Search Now</a>
  {% endif %}
</div>
<script>
document.addEventListener('DOMContentLoaded', function() {
  var map = L.map('homeMap', {zoomControl:true}).setView([14.5, 75.7], 7);
  L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
    attribution:'© OpenStreetMap contributors', maxZoom:19
  }).addTo(map);
  fetch('/api/map-data')
    .then(r => r.json())
    .then(zones => {
      var markerArr = [];
      zones.forEach(z => {
        var carPct = z.total_car_spaces ? Math.round(z.available_car_spaces/z.total_car_spaces*100) : 0;
        var color = carPct>50 ? '#27ae60' : carPct>20 ? '#f39c12' : '#e74c3c';
        var icon = L.divIcon({className:'',html:`<div style="background:${color};width:14px;height:14px;border-radius:50%;border:2px solid white;box-shadow:0 1px 4px rgba(0,0,0,.4);"></div>`,iconSize:[14,14],iconAnchor:[7,7]});
        var m = L.marker([z.latitude, z.longitude], {icon}).addTo(map);
        m.bindPopup(`<div style="min-width:220px;font-size:13px;">
          <strong style="color:#667eea;">${z.zone_name}</strong><br>
          <span class="text-muted">${z.city} — ${z.location_type}</span><br><br>
          <b>Cars:</b> ${z.available_car_spaces}/${z.total_car_spaces} &nbsp;
          <b>Bikes:</b> ${z.available_bike_spaces}/${z.total_bike_spaces}<br>
          <b>Rate:</b> ₹${z.hourly_car_rate}/hr (car)<br>
          <b>Hours:</b> ${z.operating_hours||'24/7'}<br><br>
          <a href="/zone/${z.id}" style="color:white;background:#667eea;padding:4px 10px;border-radius:6px;text-decoration:none;margin-right:4px;font-size:12px;">Details</a>
          <a href="/book/${z.id}" style="color:white;background:#27ae60;padding:4px 10px;border-radius:6px;text-decoration:none;font-size:12px;">Book</a>
        </div>`);
        markerArr.push(m);
      });
      if (markerArr.length) {
        var group = L.featureGroup(markerArr);
        map.fitBounds(group.getBounds(), {padding:[30,30]});
      }
      document.getElementById('homeMapSpinner').style.display='none';
    }).catch(e => { document.getElementById('homeMapSpinner').style.display='none'; });
});
</script>
''')

# ============================================================================
# ABOUT TEMPLATE
# ============================================================================
ABOUT_TEMPLATE = BASE_TEMPLATE.replace('{% block content %}{% endblock %}', '''
<div class="hero-section" style="padding:3rem 2rem;">
  <h1 class="hero-title">About SmartPark IoT</h1>
  <p style="opacity:.9;">Revolutionizing Parking Management in Karnataka</p>
</div>
<div class="row mt-4">
  <div class="col-md-8">
    <div class="card mb-4"><div class="card-header"><i class="fas fa-info-circle"></i> Our Story</div>
      <div class="card-body" style="line-height:1.8;color:#555;"><p>SmartPark IoT is a revolutionary parking management solution designed to solve urban parking challenges across Karnataka. We combine cutting-edge IoT technology with user-centric design for seamless parking experiences.</p><p>Our intelligent system leverages real-time data analytics, mobile technology, and smart sensors to provide seamless experiences for both users and facility managers.</p></div></div>
    <div class="card mb-4"><div class="card-header"><i class="fas fa-bullseye"></i> Our Mission</div>
      <div class="card-body" style="line-height:1.8;color:#555;"><p><strong>To revolutionize parking management through smart technology, making parking easier, faster, and more accessible for everyone across Karnataka.</strong></p></div></div>
    <div class="card mb-4"><div class="card-header"><i class="fas fa-eye"></i> Our Vision</div>
      <div class="card-body" style="line-height:1.8;color:#555;"><p><strong>To create a connected ecosystem of smart parking infrastructure that reduces traffic congestion, improves urban mobility, and enhances quality of life.</strong></p></div></div>
  </div>
  <div class="col-md-4">
    <div class="card mb-3" style="border-top:5px solid #27ae60;"><div class="card-body"><h5 style="color:#27ae60;"><i class="fas fa-users"></i> Our Team</h5><p>Engineers, developers, and parking experts committed to solving urban mobility challenges.</p></div></div>
    <div class="card mb-3" style="border-top:5px solid #3498db;"><div class="card-body"><h5 style="color:#3498db;"><i class="fas fa-globe"></i> Global Vision</h5><p>Starting from Karnataka, expanding to become India's leading smart parking solution.</p></div></div>
    <div class="card" style="border-top:5px solid #f39c12;"><div class="card-body"><h5 style="color:#f39c12;"><i class="fas fa-award"></i> Commitment</h5><p>Sustainability, innovation, and customer satisfaction in everything we do.</p></div></div>
  </div>
</div>
''')

# ============================================================================
# CONTACT TEMPLATE
# ============================================================================
CONTACT_TEMPLATE = BASE_TEMPLATE.replace('{% block content %}{% endblock %}', '''
<div class="hero-section" style="padding:3rem 2rem;margin-bottom:2rem;">
  <h1 class="hero-title">Contact Us</h1>
  <p style="opacity:.9;">We're Here to Help — 24/7 Support</p>
</div>
<div class="row">
  <div class="col-md-7">
    <div class="card mb-4"><div class="card-header"><i class="fas fa-envelope"></i> Send Message</div>
      <div class="card-body">
        <form method="POST" action="{{ url_for('contact') }}">
          <div class="row">
            <div class="col-md-6 mb-3"><label class="form-label fw-bold">Full Name</label><input type="text" class="form-control" name="name" placeholder="Your Name" required></div>
            <div class="col-md-6 mb-3"><label class="form-label fw-bold">Email</label><input type="email" class="form-control" name="email" placeholder="your@email.com" required></div>
          </div>
          <div class="mb-3"><label class="form-label fw-bold">Phone</label><input type="tel" class="form-control" name="phone" placeholder="+91 XXXXX XXXXX" required></div>
          <div class="mb-3"><label class="form-label fw-bold">Message</label><textarea class="form-control" name="message" rows="5" placeholder="Your message..." required></textarea></div>
          <button type="submit" class="btn btn-primary btn-lg w-100"><i class="fas fa-paper-plane"></i> Send Message</button>
        </form>
      </div>
    </div>
  </div>
  <div class="col-md-5">
    <div class="card mb-3" style="border-top:4px solid #e74c3c;"><div class="card-body"><h5 style="color:#e74c3c;"><i class="fas fa-phone"></i> Phone</h5><p><a href="tel:+918800999777" style="color:#667eea;font-weight:bold;">+91-8800-999-777</a></p><p class="text-muted small">Mon-Fri: 9AM-6PM</p></div></div>
    <div class="card mb-3" style="border-top:4px solid #27ae60;"><div class="card-body"><h5 style="color:#27ae60;"><i class="fas fa-envelope"></i> Email</h5><p><a href="mailto:support@smartpark.com" style="color:#667eea;">support@smartpark.com</a></p><p class="text-muted small">Response within 24 hours</p></div></div>
    <div class="card mb-3" style="border-top:4px solid #f39c12;"><div class="card-body"><h5 style="color:#f39c12;"><i class="fas fa-map-marker-alt"></i> Office</h5><p>SmartPark Technologies<br>Bengaluru, Karnataka 560066</p></div></div>
    <div class="card" style="border-top:4px solid #3498db;"><div class="card-body"><h5 style="color:#3498db;"><i class="fas fa-clock"></i> Hours</h5><p>Mon-Fri: 9AM–6PM<br>Sat: 10AM–4PM<br>Sun: Closed</p></div></div>
  </div>
</div>
''')

# ============================================================================
# SEARCH TEMPLATE — FIXED MAP + ZONE TYPE FILTER
# ============================================================================
SEARCH_TEMPLATE = BASE_TEMPLATE.replace('{% block content %}{% endblock %}', '''
<div class="card mb-4">
  <div class="card-header text-center"><h2 style="margin:0;"><i class="fas fa-search"></i> Find Parking</h2></div>
  <div class="card-body">
    <form method="POST" action="{{ url_for('search') }}">
      <div class="row">
        <div class="col-md-3 mb-3">
          <label class="form-label fw-bold">City</label>
          <select class="form-select" name="city" required>
            <option value="">-- Choose City --</option>
            {% for city in cities %}
            <option value="{{ city }}" {% if search_params.city == city %}selected{% endif %}>{{ city }}</option>
            {% endfor %}
          </select>
        </div>
        <div class="col-md-3 mb-3">
          <label class="form-label fw-bold">Vehicle Type</label>
          <select class="form-select" name="vehicle_type">
            <option value="car" {% if search_params.vehicle_type == 'car' %}selected{% endif %}>🚗 Car</option>
            <option value="bike" {% if search_params.vehicle_type == 'bike' %}selected{% endif %}>🏍️ Bike</option>
          </select>
        </div>
        <div class="col-md-3 mb-3">
          <label class="form-label fw-bold">Zone Type</label>
          <select class="form-select" name="location_type">
            <option value="">All Types</option>
            {% for lt in location_types %}
            <option value="{{ lt }}" {% if search_params.location_type == lt %}selected{% endif %}>{{ lt }}</option>
            {% endfor %}
          </select>
        </div>
        <div class="col-md-3 mb-3">
          <label class="form-label">&nbsp;</label>
          <button type="submit" class="btn btn-primary w-100"><i class="fas fa-search"></i> Search</button>
        </div>
      </div>
    </form>
  </div>
</div>

{% if zones %}
<div class="card mb-4" style="overflow:hidden;">
  <div class="card-header">
    <h4 style="margin:0;"><i class="fas fa-map-location-dot"></i> {{ search_params.city }} Parking Map</h4>
  </div>
  <div style="position:relative;">
    <div id="searchMapSpinner" class="spinner-overlay"><div class="spinner-border text-primary" role="status"></div></div>
    <div id="searchMap" style="width:100%;height:420px;"></div>
  </div>
  <div class="card-footer bg-light">
    <div class="row text-center small">
      <div class="col-md-4"><strong>City:</strong> {{ search_params.city }}</div>
      <div class="col-md-4"><strong>Vehicle:</strong> {{ search_params.vehicle_type|capitalize }}</div>
      <div class="col-md-4"><strong>Found:</strong> {{ zones|length }} zone(s)</div>
    </div>
  </div>
</div>

<h3 class="mb-3"><i class="fas fa-list"></i> {{ zones|length }} Zone(s) Found</h3>
{% for zone in zones %}
{% set car_pct = ((zone.available_car_spaces / zone.total_car_spaces) * 100)|int if zone.total_car_spaces else 0 %}
{% set bike_pct = ((zone.available_bike_spaces / zone.total_bike_spaces) * 100)|int if zone.total_bike_spaces else 0 %}
<div class="card mb-3">
  <div class="card-body">
    <div class="d-flex justify-content-between flex-wrap gap-2">
      <div>
        <h5 class="mb-1"><i class="fas fa-parking text-primary"></i> {{ zone.zone_name }}</h5>
        <p class="text-muted mb-1"><i class="fas fa-map-marker-alt"></i> {{ zone.address }}</p>
        <span class="badge bg-secondary">{{ zone.location_type }}</span>
        <span class="badge bg-info text-dark"><i class="fas fa-clock"></i> {{ zone.operating_hours }}</span>
      </div>
      <div class="text-end">
        <button onclick="focusZone('{{ zone.id }}')" class="btn btn-outline-primary btn-sm me-1"><i class="fas fa-map-pin"></i> Locate</button>
        <a href="{{ url_for('zone_details', zone_id=zone.id) }}" class="btn btn-info btn-sm me-1 text-white"><i class="fas fa-info-circle"></i> Details</a>
        {% if current_user.is_authenticated %}
        <a href="{{ url_for('book_parking', zone_id=zone.id) }}" class="btn btn-success btn-sm"><i class="fas fa-ticket-alt"></i> Book</a>
        {% else %}
        <a href="{{ url_for('login') }}" class="btn btn-success btn-sm"><i class="fas fa-sign-in-alt"></i> Login to Book</a>
        {% endif %}
      </div>
    </div>
    <div class="row mt-3">
      <div class="col-md-5">
        <div class="d-flex justify-content-between"><small class="fw-bold">🚗 Cars</small><small>{{ zone.available_car_spaces }}/{{ zone.total_car_spaces }}</small></div>
        <div class="avail-bar"><div class="avail-fill {% if car_pct > 50 %}green{% elif car_pct > 20 %}orange{% else %}red{% endif %}" style="width:{{ car_pct }}%;"></div></div>
        <div class="d-flex justify-content-between mt-2"><small class="fw-bold">🏍️ Bikes</small><small>{{ zone.available_bike_spaces }}/{{ zone.total_bike_spaces }}</small></div>
        <div class="avail-bar"><div class="avail-fill {% if bike_pct > 50 %}green{% elif bike_pct > 20 %}orange{% else %}red{% endif %}" style="width:{{ bike_pct }}%;"></div></div>
      </div>
      <div class="col-md-7">
        <small class="text-muted">
          Car: <strong>₹{{ zone.hourly_car_rate }}/hr</strong> or <strong>₹{{ zone.daily_car_rate }}/day</strong> &nbsp;|&nbsp;
          Bike: <strong>₹{{ zone.hourly_bike_rate }}/hr</strong> or <strong>₹{{ zone.daily_bike_rate }}/day</strong>
        </small><br>
        {% if zone.amenities %}<small class="text-muted"><i class="fas fa-star text-warning"></i> {{ zone.amenities }}</small>{% endif %}
        <br><small class="text-muted"><i class="fas fa-phone"></i> <a href="tel:{{ zone.phone }}">{{ zone.phone }}</a></small>
      </div>
    </div>
  </div>
</div>
{% endfor %}

<script>
document.addEventListener('DOMContentLoaded', function() {
  var zones = [{% for z in zones %}{
    id:"{{ z.id }}",name:"{{ z.zone_name|e }}",address:"{{ z.address|e }}",city:"{{ z.city|e }}",
    type:"{{ z.location_type|e }}",lat:{{ z.latitude }},lng:{{ z.longitude }},
    car_avail:{{ z.available_car_spaces }},car_total:{{ z.total_car_spaces }},
    bike_avail:{{ z.available_bike_spaces }},bike_total:{{ z.total_bike_spaces }},
    car_hr:{{ z.hourly_car_rate }},bike_hr:{{ z.hourly_bike_rate }},
    hours:"{{ z.operating_hours|e }}"
  }{% if not loop.last %},{% endif %}{% endfor %}];

  var markers = {};
  var map = L.map('searchMap', {preferCanvas:true}).setView([14.5,75.7], 7);
  L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
    attribution:'© OpenStreetMap contributors', maxZoom:19
  }).addTo(map);

  zones.forEach(function(z) {
    var carPct = z.car_total ? Math.round(z.car_avail/z.car_total*100) : 0;
    var color = carPct>50?'#27ae60':carPct>20?'#f39c12':'#e74c3c';
    var icon = L.divIcon({className:'',
      html:'<div style="background:'+color+';width:16px;height:16px;border-radius:50%;border:2px solid white;box-shadow:0 1px 4px rgba(0,0,0,.5);"></div>',
      iconSize:[16,16],iconAnchor:[8,8]});
    var m = L.marker([z.lat,z.lng],{icon}).addTo(map);
    m.bindPopup('<div style="min-width:230px;font-size:13px;">'
      +'<strong style="color:#667eea;">'+z.name+'</strong><br>'
      +'<small class="text-muted">'+z.type+'</small><br><br>'
      +'🚗 '+z.car_avail+'/'+z.car_total+'&nbsp;&nbsp;🏍️ '+z.bike_avail+'/'+z.bike_total+'<br>'
      +'⏰ '+z.hours+'<br>'
      +'💰 ₹'+z.car_hr+'/hr (car)<br><br>'
      +'<a href="/book/'+z.id+'" style="background:#27ae60;color:white;padding:4px 10px;border-radius:6px;text-decoration:none;font-size:12px;">Book Now</a>'
      +'&nbsp;<a href="/zone/'+z.id+'" style="background:#667eea;color:white;padding:4px 10px;border-radius:6px;text-decoration:none;font-size:12px;">Details</a>'
      +'</div>');
    markers[z.id] = m;
  });

  if (zones.length > 0) {
    var pts = zones.map(function(z){ return L.latLng(z.lat,z.lng); });
    map.fitBounds(L.latLngBounds(pts), {padding:[40,40]});
    var firstId = '{{ selected_zone_id }}';
    if (firstId && markers[firstId]) {
      map.setView(markers[firstId].getLatLng(), 14);
      markers[firstId].openPopup();
    }
  }

  // FIX: invalidateSize forces Leaflet to recalculate the container after DOM is ready
  setTimeout(function() {
    map.invalidateSize();
    document.getElementById('searchMapSpinner').style.display = 'none';
  }, 150);

  window.focusZone = function(id) {
    if (!markers[id]) return;
    map.setView(markers[id].getLatLng(), 15);
    markers[id].openPopup();
  };
});
</script>
{% endif %}
''')

# ============================================================================
# ZONE DETAILS TEMPLATE
# ============================================================================
ZONE_DETAILS_TEMPLATE = BASE_TEMPLATE.replace('{% block content %}{% endblock %}', '''
{% set car_pct = ((zone.available_car_spaces / zone.total_car_spaces) * 100)|int if zone.total_car_spaces else 0 %}
{% set bike_pct = ((zone.available_bike_spaces / zone.total_bike_spaces) * 100)|int if zone.total_bike_spaces else 0 %}
<div class="row">
  <div class="col-md-8">
    <div class="card mb-3">
      <div class="card-header d-flex justify-content-between align-items-center">
        <h4 style="margin:0;">{{ zone.zone_name }}</h4>
        <span class="badge bg-light text-dark">{{ zone.location_type }}</span>
      </div>
      <div class="card-body">
        <p><i class="fas fa-map-marker-alt text-danger"></i> <strong>Address:</strong> {{ zone.address }}</p>
        <p><i class="fas fa-city text-primary"></i> <strong>City:</strong> {{ zone.city }} — {{ zone.district }}</p>
        <p><i class="fas fa-clock text-warning"></i> <strong>Hours:</strong> {{ zone.operating_hours }}</p>
        <p><i class="fas fa-phone text-success"></i> <strong>Phone:</strong> <a href="tel:{{ zone.phone }}">{{ zone.phone }}</a></p>
        {% if zone.amenities %}
        <p><i class="fas fa-star text-warning"></i> <strong>Amenities:</strong> {{ zone.amenities }}</p>
        {% endif %}
        <div class="d-flex gap-2 flex-wrap mb-2">
          {% if zone.has_ev_charging %}<span class="badge bg-success"><i class="fas fa-charging-station"></i> EV Charging</span>{% endif %}
          {% if zone.has_cctv %}<span class="badge bg-dark"><i class="fas fa-video"></i> CCTV Monitored</span>{% endif %}
          <span class="badge bg-primary"><i class="fas fa-satellite-dish"></i> {{ sensors_online }} IoT sensors online</span>
          {% if sensors_offline %}<span class="badge bg-secondary">{{ sensors_offline }} offline</span>{% endif %}
        </div>

        <h5 class="mt-4 mb-3">Live Availability</h5>
        <div class="row">
          <div class="col-md-6">
            <div class="d-flex justify-content-between"><span class="fw-bold">🚗 Cars</span><span>{{ zone.available_car_spaces }}/{{ zone.total_car_spaces }}</span></div>
            <div class="avail-bar mb-3"><div class="avail-fill {% if car_pct > 50 %}green{% elif car_pct > 20 %}orange{% else %}red{% endif %}" style="width:{{ car_pct }}%;"></div></div>
          </div>
          <div class="col-md-6">
            <div class="d-flex justify-content-between"><span class="fw-bold">🏍️ Bikes</span><span>{{ zone.available_bike_spaces }}/{{ zone.total_bike_spaces }}</span></div>
            <div class="avail-bar mb-3"><div class="avail-fill {% if bike_pct > 50 %}green{% elif bike_pct > 20 %}orange{% else %}red{% endif %}" style="width:{{ bike_pct }}%;"></div></div>
          </div>
        </div>

        {% if slot_sensors %}
        <h5 class="mt-4 mb-2"><i class="fas fa-satellite-dish text-primary"></i> Live Slot Sensors
          <a href="{{ url_for('iot_dashboard') }}?zone_id={{ zone.id }}" class="btn btn-sm btn-outline-primary ms-2">Full IoT View</a>
        </h5>
        <p class="text-muted small mb-2">Each tile is one ultrasonic occupancy sensor. Updates every time this page refreshes.</p>
        <div class="slot-grid mb-2" id="slotGrid">
          {% for s in slot_sensors %}
          <div class="slot-cell {% if s.status != 'online' %}offline{% elif s.last_value == 'occupied' %}occupied{% else %}free{% endif %}" title="{{ s.device_code }} ({{ s.status }})">{{ s.slot_label }}</div>
          {% endfor %}
        </div>
        <div class="d-flex gap-3 small text-muted mb-3">
          <span><span class="slot-cell free" style="display:inline-block;width:12px;height:12px;padding:0;"></span> Free</span>
          <span><span class="slot-cell occupied" style="display:inline-block;width:12px;height:12px;padding:0;"></span> Occupied</span>
          <span><span class="slot-cell offline" style="display:inline-block;width:12px;height:12px;padding:0;"></span> Sensor offline</span>
        </div>
        {% endif %}

        <h5 class="mt-3 mb-3">Pricing</h5>
        <div class="table-responsive">
          <table class="table table-bordered table-sm">
            <thead class="table-light"><tr><th>Vehicle</th><th>Per Hour</th><th>Per Day</th></tr></thead>
            <tbody>
              <tr><td>🚗 Car</td><td><strong>₹{{ zone.hourly_car_rate }}</strong></td><td><strong>₹{{ zone.daily_car_rate }}</strong></td></tr>
              <tr><td>🏍️ Bike</td><td><strong>₹{{ zone.hourly_bike_rate }}</strong></td><td><strong>₹{{ zone.daily_bike_rate }}</strong></td></tr>
            </tbody>
          </table>
        </div>

        {% if all_reviews_count %}
        <h5 class="mt-3 mb-3"><i class="fas fa-star text-warning"></i> Reviews
          <span class="badge bg-warning text-dark ms-2">{{ avg_rating }} ★ ({{ all_reviews_count }} reviews)</span>
        </h5>
        <div class="mb-3" style="max-width:360px;">
          {% for star in [5,4,3,2,1] %}
          <div class="rating-bar-row">
            <span style="width:38px;">{{ star }} ★</span>
            <div class="rating-bar-track"><div class="rating-bar-fill" style="width:{{ (rating_breakdown[star] / all_reviews_count * 100) if all_reviews_count else 0 }}%;"></div></div>
            <span class="text-muted" style="width:24px;text-align:right;">{{ rating_breakdown[star] }}</span>
          </div>
          {% endfor %}
        </div>
        {% for rev in reviews %}
        <div class="border rounded p-2 mb-2">
          <div class="d-flex justify-content-between">
            <div>{{ '★' * rev.rating }}{{ '☆' * (5 - rev.rating) }} <small class="text-muted">— {{ rev.created_at.strftime('%d %b %Y') }}</small></div>
            {% if current_user.is_authenticated %}
            <button class="btn btn-sm btn-outline-secondary py-0 px-2" {% if rev.id in user_voted_review_ids or rev.user_id == current_user.id %}disabled{% endif %} onclick="markHelpful('{{ rev.id }}', this)">
              <i class="fas fa-thumbs-up"></i> Helpful <span class="helpful-count">({{ rev.helpful_count or 0 }})</span>
            </button>
            {% else %}
            <small class="text-muted"><i class="fas fa-thumbs-up"></i> {{ rev.helpful_count or 0 }} found helpful</small>
            {% endif %}
          </div>
          {% if rev.comment %}<p class="mb-0 small mt-1">{{ rev.comment }}</p>{% endif %}
          {% if rev.owner_reply %}
          <div class="mt-2 ms-3 ps-2 border-start border-3 border-primary small"><strong><i class="fas fa-reply"></i> Owner reply:</strong> {{ rev.owner_reply }}</div>
          {% endif %}
        </div>
        {% endfor %}
        {% endif %}
      </div>
    </div>
  </div>

  <div class="col-md-4">
    <div class="card mb-3" style="overflow:hidden;">
      <div class="card-header"><h5 style="margin:0;"><i class="fas fa-map"></i> Location</h5></div>
      <div style="position:relative;">
        <div id="zoneMapSpinner" class="spinner-overlay" style="height:280px;"><div class="spinner-border text-primary" role="status"></div></div>
        <div id="zoneMap" style="width:100%;height:280px;"></div>
      </div>
    </div>

    <div class="card mb-3">
      <div class="card-body">
        {% if current_user.is_authenticated %}
        <a href="{{ url_for('book_parking', zone_id=zone.id) }}" class="btn btn-success w-100 mb-2"><i class="fas fa-ticket-alt"></i> Book This Zone</a>
        <a href="{{ url_for('submit_review', zone_id=zone.id) }}" class="btn btn-warning w-100 mb-2 text-dark"><i class="fas fa-star"></i> Write Review</a>
        {% if is_favorite %}
        <button onclick="removeFav('{{ zone.id }}')" class="btn btn-outline-danger w-100 mb-2"><i class="fas fa-heart-broken"></i> Remove Favorite</button>
        {% else %}
        <button onclick="addFav('{{ zone.id }}')" class="btn btn-danger w-100 mb-2"><i class="fas fa-heart"></i> Add to Favorites</button>
        {% endif %}
        {% else %}
        <a href="{{ url_for('login') }}" class="btn btn-success w-100 mb-2"><i class="fas fa-sign-in-alt"></i> Login to Book</a>
        {% endif %}
        <a href="https://www.google.com/maps/dir/?api=1&destination={{ zone.latitude }},{{ zone.longitude }}&travelmode=driving" target="_blank" class="btn btn-primary w-100 mb-2"><i class="fas fa-road"></i> Get Directions</a>
        <a href="https://www.google.com/maps/search/?api=1&query={{ zone.latitude }},{{ zone.longitude }}" target="_blank" class="btn btn-outline-secondary w-100"><i class="fas fa-external-link-alt"></i> Open in Google Maps</a>
      </div>
    </div>
  </div>
</div>

<script>
document.addEventListener('DOMContentLoaded', function() {
  var lat = {{ zone.latitude }}, lng = {{ zone.longitude }};
  var map = L.map('zoneMap').setView([lat, lng], 15);
  L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
    attribution:'© OpenStreetMap contributors', maxZoom:19
  }).addTo(map);
  L.marker([lat, lng]).addTo(map)
    .bindPopup('<strong>{{ zone.zone_name|e }}</strong><br>{{ zone.address|e }}')
    .openPopup();
  document.getElementById('zoneMapSpinner').style.display = 'none';

  // Poll live IoT sensor feed every 8s to keep the slot grid feeling alive
  var grid = document.getElementById('slotGrid');
  if (grid) {
    setInterval(function() {
      fetch('/api/iot/zone/{{ zone.id }}').then(r => r.json()).then(d => {
        var cells = grid.querySelectorAll('.slot-cell');
        var slotSensors = d.sensors.filter(s => s.sensor_type === 'ultrasonic_slot');
        cells.forEach(function(cell, i) {
          var s = slotSensors[i];
          if (!s) return;
          cell.className = 'slot-cell ' + (s.status !== 'online' ? 'offline' : (s.last_value === 'occupied' ? 'occupied' : 'free'));
          cell.title = s.device_code + ' (' + s.status + ')';
        });
      }).catch(function(){});
    }, 8000);
  }
});

function addFav(id) {
  fetch('/add-favorite/'+id, {method:'POST'}).then(r=>r.json()).then(d=>{alert(d.message);location.reload();});
}
function removeFav(id) {
  fetch('/remove-favorite/'+id, {method:'POST'}).then(r=>r.json()).then(d=>{alert(d.message);location.reload();});
}
function markHelpful(reviewId, btn) {
  fetch('/review/'+reviewId+'/helpful', {method:'POST'}).then(r=>r.json()).then(d => {
    if (d.success) {
      btn.querySelector('.helpful-count').textContent = '(' + d.helpful_count + ')';
      btn.disabled = true;
    } else {
      alert(d.message);
    }
  });
}
</script>
''')

# ============================================================================
# BOOK TEMPLATE
# ============================================================================
BOOK_TEMPLATE = BASE_TEMPLATE.replace('{% block content %}{% endblock %}', '''
<div class="card mb-4">
  <div class="card-header text-center"><h2 style="margin:0;"><i class="fas fa-ticket-alt"></i> Book Parking</h2></div>
  <div class="card-body">
    <div class="d-flex justify-content-between flex-wrap">
      <div>
        <h4 class="mb-1">{{ zone.zone_name }}</h4>
        <p class="text-muted mb-1"><i class="fas fa-map-marker-alt"></i> {{ zone.address }}</p>
        <p class="mb-0"><i class="fas fa-clock text-warning"></i> {{ zone.operating_hours }}</p>
      </div>
      <div>
        <span class="badge bg-danger fs-6"><i class="fas fa-car"></i> {{ zone.available_car_spaces }} cars free</span>
        <span class="badge bg-primary fs-6 ms-2"><i class="fas fa-motorcycle"></i> {{ zone.available_bike_spaces }} bikes free</span>
      </div>
    </div>
  </div>
</div>

<div style="max-width:680px;margin:0 auto;">
  <form method="POST" action="{{ url_for('book_parking', zone_id=zone.id) }}" id="bookingForm">
    <div class="row">
      <div class="col-md-6 mb-3">
        <label class="form-label fw-bold">Vehicle Type</label>
        <select class="form-select" name="vehicle_type" id="vehicle_type" onchange="updateSummary()">
          <option value="car">🚗 Car</option>
          <option value="bike">🏍️ Bike</option>
        </select>
      </div>
      <div class="col-md-6 mb-3">
        <label class="form-label fw-bold">Vehicle Number</label>
        <input type="text" class="form-control" name="vehicle_number" placeholder="e.g. KA51AB1234" required style="text-transform:uppercase;">
      </div>
    </div>
    <div class="row">
      <div class="col-md-6 mb-3">
        <label class="form-label fw-bold">Check-In Date</label>
        <input type="date" class="form-control" name="check_in_date" id="check_in_date" required onchange="updateSummary()">
      </div>
      <div class="col-md-6 mb-3">
        <label class="form-label fw-bold">Check-In Time</label>
        <input type="time" class="form-control" name="check_in_time" id="check_in_time" required onchange="updateSummary()">
      </div>
    </div>
    <div class="row">
      <div class="col-md-6 mb-3">
        <label class="form-label fw-bold">Duration (Hours)</label>
        <input type="number" class="form-control" name="duration" id="duration" value="2" min="1" max="168" required onchange="updateSummary()">
      </div>
      <div class="col-md-6 mb-3">
        <label class="form-label fw-bold">Rate Type</label>
        <select class="form-select" name="rate_type" id="rate_type" onchange="updateSummary()">
          <option value="hourly">Hourly Rate</option>
          <option value="daily">Daily Rate</option>
        </select>
      </div>
    </div>

    <!-- BOOKING SUMMARY BOX -->
    <div style="background:linear-gradient(135deg,#f8f9ff,#eef0ff);border:2px solid #667eea;border-radius:12px;padding:1.5rem;margin:1.5rem 0;">
      <h5 style="color:#667eea;margin-bottom:1rem;"><i class="fas fa-receipt"></i> Booking Summary</h5>
      <div class="row">
        <div class="col-md-6">
          <table style="width:100%;font-size:.9rem;">
            <tr><td class="text-muted">Check-In:</td><td id="sum_checkin" class="fw-bold">—</td></tr>
            <tr><td class="text-muted">Check-Out:</td><td id="sum_checkout" class="fw-bold text-danger">—</td></tr>
            <tr><td class="text-muted">Duration:</td><td id="sum_duration" class="fw-bold">—</td></tr>
            <tr><td class="text-muted">Rate:</td><td id="sum_rate" class="fw-bold">—</td></tr>
          </table>
        </div>
        <div class="col-md-6 text-center" style="border-left:1px solid #ddd;">
          <div class="text-muted small">Estimated Total</div>
          <div id="sum_amount" style="font-size:2.2rem;font-weight:900;color:#667eea;">₹0</div>
          <div id="sum_breakdown" class="text-muted small">—</div>
        </div>
      </div>
    </div>

    <button type="submit" class="btn btn-success btn-lg w-100 mb-2"><i class="fas fa-check-circle"></i> Confirm Booking</button>
    <a href="{{ url_for('zone_details', zone_id=zone.id) }}" class="btn btn-outline-secondary w-100"><i class="fas fa-arrow-left"></i> Back</a>
  </form>
</div>

<script>
var rates = {
  hourly_car: {{ zone.hourly_car_rate }},
  daily_car: {{ zone.daily_car_rate }},
  hourly_bike: {{ zone.hourly_bike_rate }},
  daily_bike: {{ zone.daily_bike_rate }}
};

function fmt(dt) {
  return dt.toLocaleString('en-IN', {day:'2-digit',month:'short',year:'numeric',hour:'2-digit',minute:'2-digit'});
}

function updateSummary() {
  var vtype = document.getElementById('vehicle_type').value;
  var dur = parseFloat(document.getElementById('duration').value) || 1;
  var rtype = document.getElementById('rate_type').value;
  var dateVal = document.getElementById('check_in_date').value;
  var timeVal = document.getElementById('check_in_time').value;

  var rate = vtype==='car'
    ? (rtype==='hourly' ? rates.hourly_car : rates.daily_car)
    : (rtype==='hourly' ? rates.hourly_bike : rates.daily_bike);

  var amount, breakdown;
  if (rtype === 'daily') {
    var days = Math.ceil(dur/24);
    amount = days * rate;
    breakdown = days + ' day(s) × ₹' + rate;
  } else {
    amount = dur * rate;
    breakdown = dur + ' hr(s) × ₹' + rate + '/hr';
  }
  document.getElementById('sum_amount').textContent = '₹' + amount.toFixed(2);
  document.getElementById('sum_breakdown').textContent = breakdown;
  document.getElementById('sum_duration').textContent = dur + ' hour(s)';
  document.getElementById('sum_rate').textContent = '₹' + rate + (rtype==='hourly'?'/hr':'/day');

  if (dateVal && timeVal) {
    var cin = new Date(dateVal + 'T' + timeVal);
    if (!isNaN(cin)) {
      var cout = new Date(cin.getTime() + dur * 3600000);
      document.getElementById('sum_checkin').textContent = fmt(cin);
      document.getElementById('sum_checkout').textContent = fmt(cout);
      return;
    }
  }
  document.getElementById('sum_checkin').textContent = '—';
  document.getElementById('sum_checkout').textContent = '—';
}

// Set min date to today, default time to now+1h
var now = new Date();
document.getElementById('check_in_date').min = now.toISOString().split('T')[0];
document.getElementById('check_in_date').value = now.toISOString().split('T')[0];
now.setHours(now.getHours()+1, 0);
document.getElementById('check_in_time').value = now.toTimeString().slice(0,5);
updateSummary();
</script>
''')

# ============================================================================
# CONFIRMATION TEMPLATE — FIXED, WITH MAP
# ============================================================================
CONFIRMATION_TEMPLATE = BASE_TEMPLATE.replace('{% block content %}{% endblock %}', '''
<div class="text-center my-4">
  <div style="font-size:4rem;color:#27ae60;"><i class="fas fa-check-circle"></i></div>
  <h2 style="color:#27ae60;" class="mt-2">Booking Confirmed!</h2>
  <p class="text-muted">Your parking slot has been reserved successfully.</p>
</div>

<div style="max-width:650px;margin:0 auto;">
  <div class="card">
    <div class="card-header"><h5 style="margin:0;"><i class="fas fa-receipt"></i> Booking Details</h5></div>
    <div class="card-body">
      <div class="row mb-3">
        <div class="col-md-6">
          <table style="width:100%;font-size:.95rem;">
            <tr><td class="text-muted py-1">Zone:</td><td class="fw-bold py-1">{{ booking.parking_zone.zone_name }}</td></tr>
            <tr><td class="text-muted py-1">Address:</td><td class="py-1">{{ booking.parking_zone.address }}</td></tr>
            <tr><td class="text-muted py-1">Vehicle:</td><td class="py-1">{{ booking.vehicle_type|capitalize }} — {{ booking.vehicle_number }}</td></tr>
            <tr><td class="text-muted py-1">Duration:</td><td class="py-1">{{ booking.duration_hours }} hour(s)</td></tr>
            <tr><td class="text-muted py-1">Rate Type:</td><td class="py-1">{{ booking.rate_type|capitalize }}</td></tr>
          </table>
        </div>
        <div class="col-md-6">
          <table style="width:100%;font-size:.95rem;">
            <tr><td class="text-muted py-1">Check-In:</td>
              <td class="fw-bold py-1 text-success">{{ booking.check_in_time.strftime('%d %b %Y') }}<br>{{ booking.check_in_time.strftime('%I:%M %p') }}</td></tr>
            <tr><td class="text-muted py-1">Check-Out:</td>
              <td class="fw-bold py-1 text-danger">
                {% if booking.check_out_time %}
                  {{ booking.check_out_time.strftime('%d %b %Y') }}<br>{{ booking.check_out_time.strftime('%I:%M %p') }}
                {% else %}N/A{% endif %}
              </td></tr>
            <tr><td class="text-muted py-1">Amount:</td><td class="py-1" style="font-size:1.3rem;font-weight:900;color:#667eea;">₹{{ booking.amount }}</td></tr>
            <tr><td class="text-muted py-1">Payment:</td>
              <td class="py-1"><span class="badge {% if booking.payment_status == 'paid' %}bg-success{% else %}bg-warning text-dark{% endif %}">{{ booking.payment_status|upper }}</span></td></tr>
            <tr><td class="text-muted py-1">Status:</td>
              <td class="py-1"><span class="badge bg-success">{{ booking.status|upper }}</span></td></tr>
          </table>
        </div>
      </div>

      <hr>
      <h6 class="mb-2"><i class="fas fa-map-marker-alt text-danger"></i> Zone Location</h6>
      <div style="position:relative;">
        <div id="confMapSpinner" class="spinner-overlay" style="height:250px;"><div class="spinner-border text-primary" role="status"></div></div>
        <div id="confMap" style="width:100%;height:250px;border-radius:8px;"></div>
      </div>

      <div id="overstayBanner"></div>

      {% if booking.gate_code and booking.status != 'cancelled' %}
      <hr>
      <h6 class="mb-2"><i class="fas fa-door-open text-primary"></i> Touchless Gate Access</h6>
      <p class="text-muted small">Show these QR codes to the boom-barrier scanner at the zone's entry and exit lanes. The IoT gate controller opens automatically once scanned.</p>
      <div class="row g-3 text-center">
        <div class="col-6">
          <div class="gate-qr-card">
            <div id="entryQrBox" class="d-inline-block"></div>
            <div class="fw-bold mt-2 text-success"><i class="fas fa-sign-in-alt"></i> Entry Gate</div>
            <div class="small text-muted">{{ booking.gate_code }}</div>
            {% if booking.checked_in_at %}
            <span class="badge bg-success mt-1">Checked in {{ booking.checked_in_at.strftime('%I:%M %p') }}</span>
            {% else %}
            <a href="{{ url_for('gate_scan', gate_code=booking.gate_code, action='entry') }}" class="btn btn-sm btn-outline-success mt-1">Simulate Scan</a>
            {% endif %}
          </div>
        </div>
        <div class="col-6">
          <div class="gate-qr-card">
            <div id="exitQrBox" class="d-inline-block"></div>
            <div class="fw-bold mt-2 text-danger"><i class="fas fa-sign-out-alt"></i> Exit Gate</div>
            <div class="small text-muted">{{ booking.gate_code }}</div>
            {% if booking.checked_out_at %}
            <span class="badge bg-danger mt-1">Checked out {{ booking.checked_out_at.strftime('%I:%M %p') }}</span>
            {% else %}
            <a href="{{ url_for('gate_scan', gate_code=booking.gate_code, action='exit') }}" class="btn btn-sm btn-outline-danger mt-1">Simulate Scan</a>
            {% endif %}
          </div>
        </div>
      </div>
      {% endif %}

      <div class="d-flex gap-2 flex-wrap mt-3">
        {% if booking.payment_status == 'pending' %}
        <a href="{{ url_for('make_payment', booking_id=booking.id) }}" class="btn btn-primary"><i class="fas fa-qrcode"></i> Pay Now</a>
        {% endif %}
        <a href="{{ url_for('my_bookings') }}" class="btn btn-info text-white"><i class="fas fa-list"></i> My Bookings</a>
        <a href="{{ url_for('search') }}" class="btn btn-outline-primary"><i class="fas fa-search"></i> Book More</a>
        <a href="https://www.google.com/maps/dir/?api=1&destination={{ booking.parking_zone.latitude }},{{ booking.parking_zone.longitude }}&travelmode=driving" target="_blank" class="btn btn-outline-success"><i class="fas fa-road"></i> Directions</a>
      </div>
    </div>
  </div>
</div>

<script>
document.addEventListener('DOMContentLoaded', function() {
  var lat = {{ booking.parking_zone.latitude }};
  var lng = {{ booking.parking_zone.longitude }};
  var map = L.map('confMap').setView([lat, lng], 15);
  L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
    attribution:'© OpenStreetMap contributors', maxZoom:19
  }).addTo(map);
  L.marker([lat, lng]).addTo(map)
    .bindPopup('<strong>{{ booking.parking_zone.zone_name|e }}</strong><br>Check-out: {{ booking.check_out_time.strftime("%d %b %Y %I:%M %p") if booking.check_out_time else "N/A" }}')
    .openPopup();
  document.getElementById('confMapSpinner').style.display = 'none';

  {% if booking.gate_code and booking.status != 'cancelled' %}
  new QRCode(document.getElementById('entryQrBox'), {
    text: "{{ url_for('gate_scan', gate_code=booking.gate_code, action='entry', _external=True) }}",
    width: 130, height: 130
  });
  new QRCode(document.getElementById('exitQrBox'), {
    text: "{{ url_for('gate_scan', gate_code=booking.gate_code, action='exit', _external=True) }}",
    width: 130, height: 130
  });
  {% endif %}

  {% if booking.payment_status == 'paid' and not booking.checked_out_at %}
  fetch('/api/check-overstay/{{ booking.id }}').then(r => r.json()).then(d => {
    if (d.overstayed) {
      document.getElementById('overstayBanner').innerHTML =
        '<div class="alert alert-danger mt-3 mb-0"><i class="fas fa-triangle-exclamation"></i> <strong>Overstay detected.</strong> Your booked time has expired — move your vehicle or extend the booking to avoid extra charges.</div>';
    }
  }).catch(function(){});
  {% endif %}
});
</script>
''')

# ============================================================================
# MY BOOKINGS TEMPLATE — WITH CHECKOUT TIMES + EXTEND
# ============================================================================
MY_BOOKINGS_TEMPLATE = BASE_TEMPLATE.replace('{% block content %}{% endblock %}', '''
<div class="d-flex justify-content-between align-items-center mb-3 flex-wrap gap-2">
  <h2 style="margin:0;"><i class="fas fa-ticket-alt"></i> My Bookings</h2>
  <div>
    <a href="{{ url_for('my_bookings') }}" class="btn btn-sm {% if not status_filter %}btn-primary{% else %}btn-outline-primary{% endif %}">All</a>
    <a href="{{ url_for('my_bookings', status='confirmed') }}" class="btn btn-sm {% if status_filter=='confirmed' %}btn-success{% else %}btn-outline-success{% endif %}">Active</a>
    <a href="{{ url_for('my_bookings', status='cancelled') }}" class="btn btn-sm {% if status_filter=='cancelled' %}btn-danger{% else %}btn-outline-danger{% endif %}">Cancelled</a>
  </div>
</div>

{% if bookings %}
{% for booking in bookings %}
<div class="card mb-3" style="border-left:5px solid {% if booking.status == 'confirmed' %}#27ae60{% elif booking.status == 'cancelled' %}#e74c3c{% else %}#95a5a6{% endif %};">
  <div class="card-body">
    <div class="d-flex justify-content-between flex-wrap gap-2 mb-2">
      <div>
        <h5 class="mb-0">{{ booking.parking_zone.zone_name }}</h5>
        <small class="text-muted"><i class="fas fa-map-marker-alt"></i> {{ booking.parking_zone.address }}</small>
      </div>
      <div class="text-end">
        <span class="badge {% if booking.status == 'confirmed' %}bg-success{% elif booking.status == 'cancelled' %}bg-danger{% else %}bg-secondary{% endif %}">{{ booking.status|upper }}</span>
        <span class="badge {% if booking.payment_status == 'paid' %}bg-success{% else %}bg-warning text-dark{% endif %} ms-1">{{ booking.payment_status|upper }}</span>
      </div>
    </div>
    <div class="row g-2" style="font-size:.9rem;">
      <div class="col-md-3">
        <div class="p-2 bg-light rounded">
          <div class="text-muted small">Vehicle</div>
          <div class="fw-bold">{{ booking.vehicle_type|capitalize }} — {{ booking.vehicle_number }}</div>
        </div>
      </div>
      <div class="col-md-3">
        <div class="p-2 rounded" style="background:#e8f5e9;">
          <div class="text-muted small"><i class="fas fa-sign-in-alt text-success"></i> Check-In</div>
          <div class="fw-bold text-success">{{ booking.check_in_time.strftime('%d %b %Y') }}</div>
          <div class="fw-bold text-success">{{ booking.check_in_time.strftime('%I:%M %p') }}</div>
        </div>
      </div>
      <div class="col-md-3">
        <div class="p-2 rounded" style="background:#fce4ec;">
          <div class="text-muted small"><i class="fas fa-sign-out-alt text-danger"></i> Check-Out</div>
          {% if booking.check_out_time %}
          <div class="fw-bold text-danger">{{ booking.check_out_time.strftime('%d %b %Y') }}</div>
          <div class="fw-bold text-danger">{{ booking.check_out_time.strftime('%I:%M %p') }}</div>
          {% else %}
          <div class="fw-bold text-muted">N/A</div>
          {% endif %}
        </div>
      </div>
      <div class="col-md-3">
        <div class="p-2 bg-light rounded">
          <div class="text-muted small">Duration / Amount</div>
          <div class="fw-bold">{{ booking.duration_hours }}h / <span style="color:#667eea;">₹{{ booking.amount }}</span></div>
          <div class="text-muted small">{{ booking.rate_type|capitalize }}</div>
        </div>
      </div>
    </div>

    {% if booking.status == 'confirmed' %}
    <div class="mt-2 d-flex gap-2 flex-wrap">
      <form method="POST" action="{{ url_for('cancel_booking', booking_id=booking.id) }}" style="display:inline;">
        <button type="submit" class="btn btn-danger btn-sm" onclick="return confirm('Cancel this booking?')"><i class="fas fa-times"></i> Cancel</button>
      </form>
      {% if booking.payment_status == 'pending' %}
      <a href="{{ url_for('make_payment', booking_id=booking.id) }}" class="btn btn-primary btn-sm"><i class="fas fa-credit-card"></i> Pay Now</a>
      {% endif %}
      <button class="btn btn-warning btn-sm text-dark" data-bs-toggle="modal" data-bs-target="#extendModal{{ booking.id }}"><i class="fas fa-clock"></i> Extend</button>
      <a href="{{ url_for('booking_confirmation', booking_id=booking.id) }}" class="btn btn-info btn-sm text-white"><i class="fas fa-eye"></i> View</a>
    </div>

    <!-- Extend Modal -->
    <div class="modal fade" id="extendModal{{ booking.id }}" tabindex="-1">
      <div class="modal-dialog modal-sm">
        <div class="modal-content">
          <div class="modal-header"><h5 class="modal-title">Extend Booking</h5><button type="button" class="btn-close" data-bs-dismiss="modal"></button></div>
          <form method="POST" action="{{ url_for('extend_booking', booking_id=booking.id) }}">
            <div class="modal-body">
              <label class="form-label fw-bold">Extra Hours</label>
              <input type="number" class="form-control" name="extra_hours" value="1" min="1" max="24">
              <small class="text-muted">Rate: ₹{{ booking.parking_zone.hourly_car_rate if booking.vehicle_type=='car' else booking.parking_zone.hourly_bike_rate }}/hr</small>
            </div>
            <div class="modal-footer">
              <button type="button" class="btn btn-secondary btn-sm" data-bs-dismiss="modal">Cancel</button>
              <button type="submit" class="btn btn-warning btn-sm text-dark">Extend</button>
            </div>
          </form>
        </div>
      </div>
    </div>
    {% endif %}
  </div>
</div>
{% endfor %}
{% else %}
<div class="alert alert-info"><i class="fas fa-info-circle"></i> No bookings found. <a href="{{ url_for('search') }}">Start booking!</a></div>
{% endif %}
''')

# ============================================================================
# FAVORITES TEMPLATE
# ============================================================================
FAVORITES_TEMPLATE = BASE_TEMPLATE.replace('{% block content %}{% endblock %}', '''
<h2 class="mb-4"><i class="fas fa-heart text-danger"></i> My Favorite Zones</h2>
{% if favorites %}
<div class="row">
  {% for zone in favorites %}
  {% set car_pct = ((zone.available_car_spaces / zone.total_car_spaces) * 100)|int if zone.total_car_spaces else 0 %}
  <div class="col-md-6 mb-4">
    <div class="card h-100" style="border-left:5px solid #e74c3c;">
      <div class="card-body">
        <h5 style="color:#667eea;"><i class="fas fa-parking"></i> {{ zone.zone_name }}</h5>
        <p class="text-muted mb-1"><i class="fas fa-map-marker-alt"></i> {{ zone.address }}</p>
        <p class="mb-1"><span class="badge bg-secondary">{{ zone.location_type }}</span> <span class="badge bg-info text-dark"><i class="fas fa-clock"></i> {{ zone.operating_hours }}</span></p>
        <div class="mt-2">
          <div class="d-flex justify-content-between"><small class="fw-bold">🚗 Cars</small><small>{{ zone.available_car_spaces }}/{{ zone.total_car_spaces }}</small></div>
          <div class="avail-bar mb-1"><div class="avail-fill {% if car_pct > 50 %}green{% elif car_pct > 20 %}orange{% else %}red{% endif %}" style="width:{{ car_pct }}%;"></div></div>
        </div>
        <p class="mt-2 mb-0"><small>Car: <strong>₹{{ zone.hourly_car_rate }}/hr</strong> | Bike: <strong>₹{{ zone.hourly_bike_rate }}/hr</strong></small></p>
        <div class="mt-3 d-flex gap-2 flex-wrap">
          <a href="{{ url_for('book_parking', zone_id=zone.id) }}" class="btn btn-success btn-sm"><i class="fas fa-ticket-alt"></i> Book</a>
          <a href="{{ url_for('zone_details', zone_id=zone.id) }}" class="btn btn-info btn-sm text-white"><i class="fas fa-info-circle"></i> Details</a>
          <button onclick="removeFav('{{ zone.id }}')" class="btn btn-danger btn-sm"><i class="fas fa-trash"></i> Remove</button>
        </div>
      </div>
    </div>
  </div>
  {% endfor %}
</div>
<script>
function removeFav(id) {
  if(!confirm('Remove from favorites?')) return;
  fetch('/remove-favorite/'+id, {method:'POST'}).then(r=>r.json()).then(d=>{alert(d.message);location.reload();});
}
</script>
{% else %}
<div class="alert alert-info"><i class="fas fa-info-circle"></i> No favorites yet. <a href="{{ url_for('search') }}">Browse zones and add favorites!</a></div>
{% endif %}
''')

# ============================================================================
# REVIEW TEMPLATE
# ============================================================================
REVIEW_TEMPLATE = BASE_TEMPLATE.replace('{% block content %}{% endblock %}', '''
<div class="row">
  <div class="col-md-8">
    <div class="card mb-4">
      <div class="card-header"><h4 style="margin:0;"><i class="fas fa-star"></i> Review — {{ zone.zone_name }}</h4></div>
      <div class="card-body">
        <form method="POST" action="{{ url_for('submit_review', zone_id=zone.id) }}">
          <div class="mb-3">
            <label class="form-label fw-bold">Rating</label>
            <div class="d-flex gap-3">
              {% for i in [1,2,3,4,5] %}
              <div>
                <input type="radio" name="rating" id="r{{ i }}" value="{{ i }}" {% if i == 5 %}checked{% endif %}>
                <label for="r{{ i }}" style="font-size:1.2rem;">{{ '★' * i }}</label>
              </div>
              {% endfor %}
            </div>
          </div>
          <div class="mb-3">
            <label class="form-label fw-bold">Comment</label>
            <textarea class="form-control" name="comment" rows="5" placeholder="Share your experience...">{% if existing_review %}{{ existing_review.comment }}{% endif %}</textarea>
          </div>
          <button type="submit" class="btn btn-primary btn-lg w-100"><i class="fas fa-paper-plane"></i> Submit Review</button>
        </form>
      </div>
    </div>
  </div>
  <div class="col-md-4">
    <div class="card mb-3"><div class="card-header"><h5 style="margin:0;">Zone Info</h5></div>
      <div class="card-body">
        <p class="fw-bold mb-1">{{ zone.zone_name }}</p>
        <p class="text-muted small">{{ zone.address }}</p>
        <p>Cars: <strong>{{ zone.available_car_spaces }}</strong> | Bikes: <strong>{{ zone.available_bike_spaces }}</strong></p>
      </div>
    </div>
    <div class="card"><div class="card-header"><h5 style="margin:0;"><i class="fas fa-comments"></i> Reviews</h5></div>
      <div class="card-body" id="reviews-list"><p class="text-muted"><i class="fas fa-spinner fa-spin"></i> Loading...</p></div>
    </div>
  </div>
</div>
<script>
fetch('/api/zone-reviews/{{ zone.id }}').then(r=>r.json()).then(data => {
  var html = '<p><strong>Avg:</strong> ' + (data.average_rating||'No rating') + '/5 (' + data.total_reviews + ' reviews)</p><hr>';
  html += data.reviews.length ? data.reviews.map(r =>
    '<div class="mb-2 pb-2 border-bottom"><strong>' + '★'.repeat(r.rating) + '</strong> <small class="text-muted">' + r.created_at + '</small><p class="mb-0 small">' + (r.comment||'No comment') + '</p></div>'
  ).join('') : '<p class="text-muted">No reviews yet</p>';
  document.getElementById('reviews-list').innerHTML = html;
});
</script>
''')

# ============================================================================
# PAYMENT TEMPLATE
# ============================================================================
PAYMENT_TEMPLATE = BASE_TEMPLATE.replace('{% block content %}{% endblock %}', '''
<div style="max-width:560px;margin:2rem auto;">
  <div class="card">
    <div class="card-header text-center"><h3 style="margin:0;"><i class="fas fa-credit-card"></i> Secure Payment</h3></div>
    <div class="card-body">
      <div style="background:#f0f7ff;border-radius:10px;padding:1.5rem;margin-bottom:1.5rem;">
        <div class="d-flex justify-content-between mb-2"><span class="text-muted">Zone:</span><strong>{{ booking.parking_zone.zone_name }}</strong></div>
        <div class="d-flex justify-content-between mb-2"><span class="text-muted">Vehicle:</span><strong>{{ booking.vehicle_type|capitalize }} — {{ booking.vehicle_number }}</strong></div>
        <div class="d-flex justify-content-between mb-2"><span class="text-muted">Check-In:</span><strong>{{ booking.check_in_time.strftime('%d %b %Y %I:%M %p') }}</strong></div>
        <div class="d-flex justify-content-between mb-2"><span class="text-muted">Check-Out:</span><strong>{{ booking.check_out_time.strftime('%d %b %Y %I:%M %p') if booking.check_out_time else 'N/A' }}</strong></div>
        <div class="d-flex justify-content-between mb-2"><span class="text-muted">Duration:</span><strong>{{ booking.duration_hours }} hours</strong></div>
        <hr>
        <div class="d-flex justify-content-between"><strong style="font-size:1.1rem;">Total:</strong><strong style="font-size:1.4rem;color:#667eea;">₹{{ booking.amount }}</strong></div>
      </div>

      <ul class="nav nav-tabs mb-3" id="payTabs">
        <li class="nav-item"><button class="nav-link active" id="tab-qr-btn" onclick="switchTab('qr')"><i class="fas fa-qrcode"></i> Scan & Pay (UPI)</button></li>
        <li class="nav-item"><button class="nav-link" id="tab-card-btn" onclick="switchTab('card')"><i class="fas fa-credit-card"></i> Card / Wallet</button></li>
      </ul>

      <div id="tab-qr">
        <div class="text-center mb-3">
          <div class="qr-box" id="qrBox"></div>
          <p class="text-muted small mt-2 mb-0">Scan with any UPI app — GPay, PhonePe, Paytm, BHIM</p>
          <p class="fw-bold mt-1" style="color:#667eea;">₹{{ booking.amount }}</p>
        </div>
        <div id="upiStatus" class="alert alert-info small"><i class="fas fa-circle-notch fa-spin"></i> Waiting for payment confirmation...</div>
        <button class="btn btn-success w-100 mb-2" onclick="simulateScan()"><i class="fas fa-mobile-alt"></i> I've Paid via UPI App</button>
        <p class="text-muted small text-center mb-0">(Demo mode: click above to simulate scanning &amp; approving payment. A real deployment listens for the PSP's webhook automatically.)</p>
      </div>

      <div id="tab-card" style="display:none;">
        <form method="POST" action="{{ url_for('make_payment', booking_id=booking.id) }}">
          <div class="mb-3">
            <label class="form-label fw-bold">Payment Method</label>
            <select class="form-select" name="payment_method">
              <option value="card">💳 Credit/Debit Card</option>
              <option value="wallet">👛 Digital Wallet</option>
              <option value="netbanking">🏦 Net Banking</option>
            </select>
          </div>
          <div style="background:#fff3cd;border-left:4px solid #ffc107;border-radius:8px;padding:1rem;margin-bottom:1rem;">
            <i class="fas fa-shield-alt text-warning"></i> <strong>100% Secure Payment</strong>
            <p class="mb-0 small mt-1">SSL encrypted transaction. Your data is safe.</p>
          </div>
          <button type="submit" class="btn btn-success btn-lg w-100"><i class="fas fa-lock"></i> Pay ₹{{ booking.amount }}</button>
        </form>
      </div>

      <a href="{{ url_for('booking_confirmation', booking_id=booking.id) }}" class="btn btn-outline-secondary w-100 mt-2">Back</a>
    </div>
  </div>
</div>

<script>
function switchTab(name) {
  document.getElementById('tab-qr').style.display = name === 'qr' ? 'block' : 'none';
  document.getElementById('tab-card').style.display = name === 'card' ? 'block' : 'none';
  document.getElementById('tab-qr-btn').classList.toggle('active', name === 'qr');
  document.getElementById('tab-card-btn').classList.toggle('active', name === 'card');
}
new QRCode(document.getElementById('qrBox'), {
  text: {{ upi_payload|tojson }},
  width: 220, height: 220, colorDark: '#2c3e50', colorLight: '#ffffff'
});
function simulateScan() {
  document.getElementById('upiStatus').innerHTML = '<i class="fas fa-circle-notch fa-spin"></i> Confirming with your bank...';
  fetch('/api/confirm-upi/{{ booking.id }}', {method:'POST'})
    .then(r => r.json())
    .then(d => {
      if (d.success) {
        document.getElementById('upiStatus').className = 'alert alert-success small';
        document.getElementById('upiStatus').innerHTML = '<i class="fas fa-check-circle"></i> Payment confirmed! Ref: ' + (d.upi_ref || 'ALREADY PAID');
        setTimeout(function(){ window.location.href = "{{ url_for('booking_confirmation', booking_id=booking.id) }}"; }, 1200);
      } else {
        document.getElementById('upiStatus').className = 'alert alert-danger small';
        document.getElementById('upiStatus').innerHTML = '<i class="fas fa-exclamation-circle"></i> ' + d.message;
      }
    });
}
</script>
''')

# ============================================================================
# IoT DASHBOARD TEMPLATE — LIVE SENSOR FLEET VIEW
# ============================================================================
IOT_DASHBOARD_TEMPLATE = BASE_TEMPLATE.replace('{% block content %}{% endblock %}', '''
<div class="d-flex justify-content-between align-items-center mb-3 flex-wrap gap-2">
  <h2 style="margin:0;"><i class="fas fa-satellite-dish"></i> IoT Sensor Network</h2>
  <form method="GET" class="d-flex gap-2">
    <select name="zone_id" class="form-select form-select-sm" onchange="this.form.submit()" style="min-width:220px;">
      <option value="">All Zones</option>
      {% for z in zones %}
      <option value="{{ z.id }}" {% if z.id == zone_id_filter %}selected{% endif %}>{{ z.zone_name }}</option>
      {% endfor %}
    </select>
  </form>
</div>

<div class="row mb-3">
  <div class="col-md-3 col-6"><div class="stat-card"><div class="stat-number">{{ total }}</div><div class="text-muted mt-1">Total Devices</div></div></div>
  <div class="col-md-3 col-6"><div class="stat-card"><div class="stat-number" style="color:#27ae60;">{{ online }}</div><div class="text-muted mt-1"><span class="sensor-dot online"></span> Online</div></div></div>
  <div class="col-md-3 col-6"><div class="stat-card"><div class="stat-number" style="color:#95a5a6;">{{ offline }}</div><div class="text-muted mt-1"><span class="sensor-dot offline"></span> Offline</div></div></div>
  <div class="col-md-3 col-6"><div class="stat-card"><div class="stat-number" style="color:#e74c3c;">{{ fault }}</div><div class="text-muted mt-1"><span class="sensor-dot fault"></span> Fault</div></div></div>
</div>

{% if low_battery %}
<div class="alert alert-warning"><i class="fas fa-battery-quarter"></i> <strong>{{ low_battery|length }} device(s) low on battery</strong> —
  {{ low_battery|map(attribute='device_code')|join(', ') }}
</div>
{% endif %}

<div class="card">
  <div class="card-header"><h5 style="margin:0;"><i class="fas fa-microchip"></i> Device Fleet</h5></div>
  <div class="card-body p-0">
    <div class="table-responsive">
      <table class="table table-hover mb-0">
        <thead class="table-light">
          <tr><th>Device Code</th><th>Zone</th><th>Type</th><th>Slot</th><th>Status</th><th>Last Reading</th><th>Battery</th><th>Signal</th><th>Last Ping</th></tr>
        </thead>
        <tbody>
          {% for s in sensors %}
          <tr>
            <td class="fw-bold">{{ s.device_code }}</td>
            <td>{{ s.zone.zone_name }}</td>
            <td>
              {% if s.sensor_type == 'ultrasonic_slot' %}<i class="fas fa-ruler-vertical text-primary"></i> Slot ({{ s.vehicle_type }})
              {% elif s.sensor_type == 'entry_gate' %}<i class="fas fa-sign-in-alt text-success"></i> Entry Gate
              {% elif s.sensor_type == 'exit_gate' %}<i class="fas fa-sign-out-alt text-danger"></i> Exit Gate
              {% elif s.sensor_type == 'cctv_count' %}<i class="fas fa-video"></i> CCTV Counter
              {% else %}<i class="fas fa-thermometer-half"></i> Environment
              {% endif %}
            </td>
            <td>{{ s.slot_label or '—' }}</td>
            <td><span class="sensor-chip"><span class="sensor-dot {{ s.status }}"></span> {{ s.status|capitalize }}</span></td>
            <td><code>{{ s.last_value }}</code></td>
            <td><span class="battery-pill">
              {% if s.battery_pct >= 60 %}<i class="fas fa-battery-three-quarters text-success"></i>
              {% elif s.battery_pct >= 20 %}<i class="fas fa-battery-quarter text-warning"></i>
              {% else %}<i class="fas fa-battery-empty text-danger"></i>
              {% endif %} {{ s.battery_pct }}%</span></td>
            <td>{{ s.signal_strength }}%</td>
            <td class="small text-muted">{{ s.last_ping.strftime('%d %b %I:%M %p') if s.last_ping else '—' }}</td>
          </tr>
          {% endfor %}
        </tbody>
      </table>
    </div>
  </div>
</div>

<div class="card mt-3">
  <div class="card-header"><h6 style="margin:0;"><i class="fas fa-code"></i> For Hardware Integrators</h6></div>
  <div class="card-body small text-muted">
    Real ESP32 / Arduino-based ultrasonic or IR sensors can push live readings directly to
    <code>POST /api/iot/ingest</code> with a JSON body like
    <code>{"device_code": "abc123-CS-01", "value": "occupied", "battery_pct": 87}</code>.
    No simulation needed once a real device is registered with a matching device_code.
  </div>
</div>
<script>setTimeout(function(){ location.reload(); }, 15000);</script>
''')


DASHBOARD_TEMPLATE = BASE_TEMPLATE.replace('{% block content %}{% endblock %}', '''
<div class="d-flex justify-content-between align-items-center mb-4 flex-wrap gap-2">
  <h2 style="margin:0;"><i class="fas fa-chart-line"></i> Dashboard</h2>
  <span style="color:#667eea;font-weight:bold;font-size:1.1rem;">Welcome, {{ current_user.username }}!</span>
</div>

<div class="row mb-4">
  <div class="col-md-3 col-6 mb-3"><div class="stat-card"><div class="stat-number" style="color:#3498db;">{{ total_bookings }}</div><div class="text-muted mt-1"><i class="fas fa-ticket-alt"></i> Total Bookings</div></div></div>
  <div class="col-md-3 col-6 mb-3"><div class="stat-card"><div class="stat-number" style="color:#27ae60;">{{ active_bookings }}</div><div class="text-muted mt-1"><i class="fas fa-check-circle"></i> Active</div></div></div>
  <div class="col-md-3 col-6 mb-3"><div class="stat-card"><div class="stat-number" style="color:#e74c3c;">{{ cancelled_bookings }}</div><div class="text-muted mt-1"><i class="fas fa-times-circle"></i> Cancelled</div></div></div>
  <div class="col-md-3 col-6 mb-3"><div class="stat-card"><div class="stat-number" style="color:#667eea;">₹{{ total_spent|int }}</div><div class="text-muted mt-1"><i class="fas fa-wallet"></i> Total Spent</div></div></div>
</div>

<div class="row">
  <div class="col-md-8">
    <div class="card mb-4">
      <div class="card-header"><h5 style="margin:0;"><i class="fas fa-history"></i> Recent Bookings</h5></div>
      <div class="card-body p-0">
        {% if recent_bookings %}
        <div class="table-responsive">
          <table class="table table-hover mb-0">
            <thead class="table-light">
              <tr><th>Zone</th><th>Check-In</th><th>Check-Out</th><th>Amount</th><th>Status</th></tr>
            </thead>
            <tbody>
              {% for b in recent_bookings %}
              <tr>
                <td><strong>{{ b.parking_zone.zone_name[:20] }}</strong><br><small class="text-muted">{{ b.vehicle_number }}</small></td>
                <td><span class="text-success fw-bold">{{ b.check_in_time.strftime('%d %b') }}</span><br><small>{{ b.check_in_time.strftime('%I:%M %p') }}</small></td>
                <td>{% if b.check_out_time %}<span class="text-danger fw-bold">{{ b.check_out_time.strftime('%d %b') }}</span><br><small>{{ b.check_out_time.strftime('%I:%M %p') }}</small>{% else %}<span class="text-muted">N/A</span>{% endif %}</td>
                <td><strong style="color:#667eea;">₹{{ b.amount }}</strong></td>
                <td><span class="badge {% if b.status == 'confirmed' %}bg-success{% else %}bg-danger{% endif %}">{{ b.status|upper }}</span></td>
              </tr>
              {% endfor %}
            </tbody>
          </table>
        </div>
        {% else %}
        <p class="text-center text-muted p-3"><i class="fas fa-info-circle"></i> No bookings yet. <a href="{{ url_for('search') }}">Start now!</a></p>
        {% endif %}
      </div>
    </div>
  </div>
  <div class="col-md-4">
    <div class="card mb-3" style="border-top:4px solid #667eea;">
      <div class="card-body">
        <h6 style="color:#667eea;"><i class="fas fa-bolt"></i> Quick Actions</h6>
        <div class="d-flex flex-column gap-2">
          <a href="{{ url_for('search') }}" class="btn btn-primary btn-sm"><i class="fas fa-search"></i> Search Parking</a>
          <a href="{{ url_for('my_bookings') }}" class="btn btn-success btn-sm"><i class="fas fa-ticket-alt"></i> All Bookings</a>
          <a href="{{ url_for('my_favorites') }}" class="btn btn-danger btn-sm"><i class="fas fa-heart"></i> My Favorites ({{ favorite_count }})</a>
          <a href="{{ url_for('parking_map') }}" class="btn btn-info btn-sm text-white"><i class="fas fa-map"></i> Live Map</a>
        </div>
      </div>
    </div>
    <div class="card" style="border-top:4px solid #f39c12;">
      <div class="card-body">
        <h6 style="color:#f39c12;"><i class="fas fa-lightbulb"></i> Tips</h6>
        <ul class="small ps-3 mb-0">
          <li>Book in advance to secure your spot</li>
          <li>Daily rate saves money for 6+ hours</li>
          <li>Extend bookings before time runs out</li>
          <li>Use favorites for frequent zones</li>
        </ul>
      </div>
    </div>
  </div>
</div>
''')

# ============================================================================
# PARKING MAP TEMPLATE — FIXED
# ============================================================================
PARKING_MAP_TEMPLATE = BASE_TEMPLATE.replace('{% block content %}{% endblock %}', '''
<div class="d-flex justify-content-between align-items-center mb-3">
  <h2 style="margin:0;"><i class="fas fa-map"></i> Live Parking Map</h2>
  <div>
    <select id="mapCityFilter" class="form-select form-select-sm" style="width:auto;display:inline-block;" onchange="filterMap()">
      <option value="">All Cities</option>
    </select>
    <select id="mapTypeFilter" class="form-select form-select-sm ms-2" style="width:auto;display:inline-block;" onchange="filterMap()">
      <option value="">All Types</option>
    </select>
  </div>
</div>

<div class="card p-0 mb-4" style="overflow:hidden;">
  <div style="position:relative;">
    <div id="mapSpinner" class="spinner-overlay" style="height:550px;"><div class="spinner-border text-primary" role="status"></div></div>
    <div id="parkingMap" style="width:100%;height:550px;"></div>
  </div>
</div>

<div class="row text-center mb-3">
  <div class="col-md-4"><span style="display:inline-block;width:14px;height:14px;border-radius:50%;background:#27ae60;border:2px solid white;box-shadow:0 1px 4px rgba(0,0,0,.3);vertical-align:middle;"></span> &gt;50% Available</div>
  <div class="col-md-4"><span style="display:inline-block;width:14px;height:14px;border-radius:50%;background:#f39c12;border:2px solid white;box-shadow:0 1px 4px rgba(0,0,0,.3);vertical-align:middle;"></span> 20–50% Available</div>
  <div class="col-md-4"><span style="display:inline-block;width:14px;height:14px;border-radius:50%;background:#e74c3c;border:2px solid white;box-shadow:0 1px 4px rgba(0,0,0,.3);vertical-align:middle;"></span> &lt;20% Available</div>
</div>

<script>
var allZones = {{ zones|tojson }};
var map, markerMap = {};

document.addEventListener('DOMContentLoaded', function() {
  map = L.map('parkingMap').setView([14.5, 75.7], 7);
  L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
    attribution:'© OpenStreetMap contributors', maxZoom:19
  }).addTo(map);

  // Populate filters
  var cities = [...new Set(allZones.map(z=>z.city))].sort();
  var types = [...new Set(allZones.map(z=>z.location_type))].sort();
  var cf = document.getElementById('mapCityFilter');
  var tf = document.getElementById('mapTypeFilter');
  cities.forEach(c => { cf.innerHTML += '<option value="'+c+'">'+c+'</option>'; });
  types.forEach(t => { tf.innerHTML += '<option value="'+t+'">'+t+'</option>'; });

  renderMarkers(allZones);
  document.getElementById('mapSpinner').style.display = 'none';
});

function renderMarkers(zones) {
  Object.values(markerMap).forEach(m => map.removeLayer(m));
  markerMap = {};
  var pts = [];
  zones.forEach(function(z) {
    var carPct = z.total_car_spaces ? Math.round(z.available_car_spaces/z.total_car_spaces*100) : 0;
    var color = carPct>50?'#27ae60':carPct>20?'#f39c12':'#e74c3c';
    var icon = L.divIcon({className:'',
      html:'<div style="background:'+color+';width:16px;height:16px;border-radius:50%;border:2px solid white;box-shadow:0 1px 5px rgba(0,0,0,.4);"></div>',
      iconSize:[16,16],iconAnchor:[8,8]});
    var m = L.marker([z.latitude, z.longitude], {icon}).addTo(map);
    m.bindPopup(
      '<div style="min-width:240px;font-size:13px;">'
      +'<strong style="color:#667eea;">'+z.zone_name+'</strong><br>'
      +'<span class="text-muted">'+z.city+' — '+z.location_type+'</span><br>'
      +'<span style="font-size:11px;">'+z.address+'</span><br><br>'
      +'🚗 <strong>'+z.available_car_spaces+'/'+z.total_car_spaces+'</strong> cars &nbsp;'
      +'🏍️ <strong>'+z.available_bike_spaces+'/'+z.total_bike_spaces+'</strong> bikes<br>'
      +'⏰ '+z.operating_hours+'<br>'
      +'💰 ₹'+z.hourly_car_rate+'/hr (car) | ₹'+z.hourly_bike_rate+'/hr (bike)<br>'
      +'📞 '+z.phone+'<br><br>'
      +'<a href="/zone/'+z.id+'" style="background:#667eea;color:white;padding:5px 10px;border-radius:6px;text-decoration:none;font-size:12px;">Details</a> '
      +'<a href="/book/'+z.id+'" style="background:#27ae60;color:white;padding:5px 10px;border-radius:6px;text-decoration:none;font-size:12px;">Book Now</a>'
      +'</div>'
    );
    markerMap[z.id] = m;
    pts.push(L.latLng(z.latitude, z.longitude));
  });
  if (pts.length) map.fitBounds(L.latLngBounds(pts), {padding:[30,30]});
}

function filterMap() {
  var city = document.getElementById('mapCityFilter').value;
  var type = document.getElementById('mapTypeFilter').value;
  var filtered = allZones.filter(z =>
    (!city || z.city === city) && (!type || z.location_type === type)
  );
  renderMarkers(filtered);
}
</script>
''')

# ============================================================================
# RUN APP
# ============================================================================
if __name__ == '__main__':
    try:
        init_db()
    except Exception as e:
        import traceback
        print('init_db error:', e)
        traceback.print_exc()
    print("\n" + "="*70)
    print("  🚗  SMARTPARK IoT — FIXED & ENHANCED (v2: IoT + QR Pay + Reviews)")
    print("="*70)
    print(f"  ✓ {len(KARNATAKA_PARKING_DATA)} Karnataka parking zones loaded")
    print("  ✓ IoT sensor fleet: live slot occupancy, gate & CCTV sensors")
    print("  ✓ Real-device ingestion API: POST /api/iot/ingest")
    print("  ✓ UPI QR-code payments (Scan & Pay with GPay/PhonePe/Paytm)")
    print("  ✓ Touchless entry/exit QR codes for boom-barrier gates")
    print("  ✓ Overstay detection & smart alerts")
    print("  ✓ Reviews: helpful votes, rating breakdown, owner replies")
    print("  ✓ EV charging & CCTV zone badges")
    print("  ✓ Maps FIXED — Leaflet initializes correctly in all templates")
    print("  ✓ Check-In & Check-Out times shown clearly everywhere")
    print("  ✓ Booking summary with live checkout time preview")
    print("  ✓ My Bookings: color-coded check-in / check-out cards")
    print("  ✓ Extend booking feature (add extra hours)")
    print("  ✓ Filter by city & zone type in search + map")
    print("  ✓ Availability progress bars on all zone cards")
    print("  ✓ Notification bell with mark-all-read")
    print("  ✓ Dashboard with cancelled count + check-out column")
    print("  Running on → http://localhost:5000")
    print("="*70 + "\n")
    app.run(debug=True, host='0.0.0.0', port=5000, use_reloader=False)