"""
Main Flask application for FluidNC Controller
"""
from flask import Flask, render_template, jsonify, request
from flask_socketio import SocketIO
from config import SECRET_KEY, HOST, PORT, DEBUG
from position_parser import set_socketio as set_position_parser_socketio
from square_movement import set_socketio as set_square_movement_socketio
from socket_handlers import register_handlers, set_socketio as set_socket_handlers_socketio, get_connection_status
from logger import get_log_file_path, read_logs, clear_logs, info as log_info

# Initialize Flask app
app = Flask(__name__)
app.config['SECRET_KEY'] = SECRET_KEY

# Initialize SocketIO
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='threading')

# Set SocketIO instance in all modules that need it
set_position_parser_socketio(socketio)
set_square_movement_socketio(socketio)
set_socket_handlers_socketio(socketio)

# Register SocketIO event handlers
register_handlers(socketio)


@app.route('/')
def index():
    """Main page route"""
    return render_template('index.html')


@app.route('/api/logs')
def get_logs():
    """API endpoint to get logs"""
    lines = request.args.get('lines', 100, type=int)
    return jsonify({
        'logs': read_logs(lines),
        'log_file': get_log_file_path()
    })


@app.route('/api/logs/clear', methods=['POST'])
def clear_logs_endpoint():
    """API endpoint to clear logs"""
    success = clear_logs()
    log_info("Logs cleared via API")
    return jsonify({'success': success})


@app.route('/api/connection/status')
def get_connection_status_endpoint():
    """API endpoint to check connection status"""
    ip_address = request.args.get('ip', None)
    status = get_connection_status(ip_address)
    return jsonify(status)


if __name__ == '__main__':
    socketio.run(app, host=HOST, port=PORT, debug=DEBUG)
