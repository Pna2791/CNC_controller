"""
Configuration and constants for FluidNC Controller
"""
# Flask configuration
SECRET_KEY = 'fluidnc_controller_secret'
HOST = '0.0.0.0'
PORT = 5000
DEBUG = True

# TCP connection defaults
DEFAULT_TCP_PORT = 23
DEFAULT_IP = '192.168.1.15'
CONNECTION_TIMEOUT = 5

# Square movement defaults
DEFAULT_SQUARE_SIZE = 50.0
DEFAULT_FEEDRATE = 500.0

# Position update settings
POSITION_UPDATE_INTERVAL = 1000  # milliseconds
