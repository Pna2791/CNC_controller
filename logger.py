"""
Logging utility for FluidNC Controller
Saves logs to a file for debugging
"""
import logging
import os
from datetime import datetime
from logging.handlers import RotatingFileHandler

# Log directory
LOG_DIR = 'logs'
LOG_FILE = os.path.join(LOG_DIR, 'cnc_controller.log')

# Create logs directory if it doesn't exist
if not os.path.exists(LOG_DIR):
    os.makedirs(LOG_DIR)

# Configure logging
logger = logging.getLogger('CNCController')
logger.setLevel(logging.DEBUG)

# Create formatters
file_formatter = logging.Formatter(
    '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
console_formatter = logging.Formatter(
    '%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%H:%M:%S'
)

# File handler (rotating, max 10MB per file, keep 5 backups)
file_handler = RotatingFileHandler(
    LOG_FILE,
    maxBytes=10*1024*1024,  # 10MB
    backupCount=5,
    encoding='utf-8'
)
file_handler.setLevel(logging.DEBUG)
file_handler.setFormatter(file_formatter)

# Console handler (for development)
console_handler = logging.StreamHandler()
console_handler.setLevel(logging.INFO)
console_handler.setFormatter(console_formatter)

# Add handlers if not already added
if not logger.handlers:
    logger.addHandler(file_handler)
    logger.addHandler(console_handler)

# Prevent duplicate logs
logger.propagate = False


def debug(message):
    """Log debug message"""
    logger.debug(message)


def info(message):
    """Log info message"""
    logger.info(message)


def warning(message):
    """Log warning message"""
    logger.warning(message)


def error(message):
    """Log error message"""
    logger.error(message)


def get_log_file_path():
    """Get the path to the log file"""
    return LOG_FILE


def read_logs(lines=100):
    """Read last N lines from log file"""
    try:
        with open(LOG_FILE, 'r', encoding='utf-8') as f:
            all_lines = f.readlines()
            return ''.join(all_lines[-lines:])
    except FileNotFoundError:
        return "Log file not found."
    except Exception as e:
        return f"Error reading log file: {e}"


def clear_logs():
    """Clear the log file"""
    try:
        with open(LOG_FILE, 'w', encoding='utf-8') as f:
            f.write('')
        return True
    except Exception as e:
        logger.error(f"Error clearing log file: {e}")
        return False
