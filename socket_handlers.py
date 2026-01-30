"""
SocketIO event handlers for FluidNC Controller
"""
import socket
import threading
import time
from flask import request
from flask_socketio import emit
from connection import FluidNCConnection
from position_parser import (
    parse_and_emit_position, get_relative_position, 
    reset_initial_position, clear_session, session_positions, initial_positions
)
from square_movement import move_square_tcp, cancel_square_movement, is_square_movement_running
from config import DEFAULT_IP, DEFAULT_TCP_PORT
from logger import debug as log_debug, info as log_info, warning as log_warning, error as log_error

# Global state
active_connections = {}  # {session_id: FluidNCConnection}
ip_connections = {}  # {ip_address: FluidNCConnection} - tracks connections by IP to persist across sessions
socketio = None


def set_socketio(sio):
    """Set the SocketIO instance"""
    global socketio
    socketio = sio


def register_handlers(sio):
    """Register all SocketIO event handlers"""
    global socketio
    socketio = sio
    
    @sio.on('connect')
    def handle_connect():
        session_id = request.sid
        # Check if there's a connection for the default IP (or any IP) and restore it
        # We'll check on the client side via API
        emit('status', {'connected': False})
    
    @sio.on('disconnect')
    def handle_disconnect():
        session_id = request.sid
        # Remove from active_connections but keep IP connection if valid
        if session_id in active_connections:
            conn = active_connections[session_id]
            ip_address = conn.ip_address
            
            # Remove from session tracking
            del active_connections[session_id]
            
            # Check if this IP has other active sessions
            has_other_sessions = any(
                s != session_id and c.connected 
                for s, c in active_connections.items() 
                if hasattr(c, 'ip_address') and c.ip_address == ip_address
            )
            
            # Only remove from IP tracking if no other sessions and connection is dead
            if not has_other_sessions and (not conn.connected or not conn.sock):
                if ip_address in ip_connections:
                    del ip_connections[ip_address]
            else:
                # Clear session_id from connection but keep connection alive
                conn.session_id = None
        
        # Clear position tracking for this session
        from position_parser import session_positions, session_machine_positions, g54_offsets, first_position_emitted
        if session_id in session_positions:
            del session_positions[session_id]
        if session_id in session_machine_positions:
            del session_machine_positions[session_id]
        if session_id in g54_offsets:
            del g54_offsets[session_id]
        if session_id in first_position_emitted:
            del first_position_emitted[session_id]
    
    @sio.on('connect_to_cnc')
    def handle_connect_to_cnc(data):
        ip_address = data.get('ip', DEFAULT_IP)
        port = int(data.get('port', DEFAULT_TCP_PORT))
        session_id = request.sid
        
        # Check if there's already a connection to this IP
        if ip_address in ip_connections:
            conn = ip_connections[ip_address]
            # Check if connection is still valid
            if conn.connected and conn.sock:
                # Reuse existing connection, just update session_id
                conn.session_id = session_id
                active_connections[session_id] = conn
                
                # Initialize position tracking for this session
                from position_parser import session_positions, session_machine_positions
                if session_id not in session_positions:
                    session_positions[session_id] = None
                if session_id not in session_machine_positions:
                    session_machine_positions[session_id] = None
                
                # Query current position
                time.sleep(0.3)
                conn.send_command('$#')
                time.sleep(0.3)
                conn.send_command('?')
                time.sleep(1.0)
                
                # Get and emit current position
                from position_parser import get_relative_position
                pos = get_relative_position(session_id)
                position_data = {
                    'work': pos.get('work', {'x': 0.0, 'y': 0.0, 'z': 0.0}),
                    'machine': pos.get('machine', {'x': 0.0, 'y': 0.0, 'z': 0.0})
                }
                socketio.emit('position_update', position_data, room=session_id)
                
                emit('connection_status', {'connected': True, 'message': f'Reconnected to existing session (IP: {ip_address})'})
                log_info(f"Reused existing connection to {ip_address} for session {session_id}")
                return
            else:
                # Connection exists but is dead, remove it
                log_warning(f"Existing connection to {ip_address} is not connected, removing and creating new")
                if ip_address in ip_connections:
                    try:
                        ip_connections[ip_address].disconnect()
                    except:
                        pass
                    del ip_connections[ip_address]
                
                # Initialize position tracking for this session
                from position_parser import session_positions, session_machine_positions
                if session_id not in session_positions:
                    session_positions[session_id] = None
                if session_id not in session_machine_positions:
                    session_machine_positions[session_id] = None
                
                # Query current position
                time.sleep(0.3)
                conn.send_command('$#')
                time.sleep(0.3)
                conn.send_command('?')
                time.sleep(1.0)
                
                # Get and emit current position
                from position_parser import get_relative_position
                pos = get_relative_position(session_id)
                position_data = {
                    'work': pos.get('work', {'x': 0.0, 'y': 0.0, 'z': 0.0}),
                    'machine': pos.get('machine', {'x': 0.0, 'y': 0.0, 'z': 0.0})
                }
                socketio.emit('position_update', position_data, room=session_id)
                
                emit('connection_status', {'connected': True, 'message': f'Reconnected to existing session (IP: {ip_address})'})
                log_info(f"Reused existing connection to {ip_address} for session {session_id}")
                return
        
        # Initialize position tracking for this session (both work and machine)
        # Don't initialize to zeros - let the first position update set the values
        # This prevents zeros from being treated as "no change" when calculated WPos is also zeros
        from position_parser import session_positions, session_machine_positions
        # Only initialize if not already present (don't overwrite existing values)
        if session_id not in session_positions:
            session_positions[session_id] = None  # Will be set by first position update
        if session_id not in session_machine_positions:
            session_machine_positions[session_id] = None  # Will be set by first position update
        
        # Connect via TCP
        conn = FluidNCConnection(
            ip_address, 
            port=port, 
            session_id=session_id,
            socketio=socketio,
            position_parser=parse_and_emit_position
        )
        success, message = conn.connect()
        
        if success:
            active_connections[session_id] = conn
            ip_connections[ip_address] = conn  # Track by IP
            # Clear any old initial positions (work coordinates only)
            from position_parser import initial_positions
            if session_id in initial_positions:
                del initial_positions[session_id]
            # Machine coordinates don't need initial positions - they're always absolute
            
            # Query G54 offset first, then position to get initial/reference position from machine
            time.sleep(0.5)  # Wait a bit for connection to stabilize
            # Query G54 offset first so it's available when we calculate WPos
            conn.send_command('$#')
            time.sleep(0.3)  # Wait for G54 response
            conn.send_command('?')
            # Wait for response to be processed (position will be set in parse_and_emit_position)
            time.sleep(1.0)  # Give more time for response to come back
            
            # Verify initial position was set from machine response
            from position_parser import get_relative_position, session_positions, session_machine_positions
            pos = get_relative_position(session_id)
            # Both work and machine are absolute to match FluidNC UI
            position_data = {
                'work': pos.get('work', {'x': 0.0, 'y': 0.0, 'z': 0.0}),
                'machine': pos.get('machine', {'x': 0.0, 'y': 0.0, 'z': 0.0})
            }
            socketio.emit('position_update', position_data, room=session_id)
            log_debug(f"Emitted position at connection: Work (absolute)={pos.get('work')}, Machine (absolute)={pos.get('machine')}")
            
            emit('connection_status', {'connected': True, 'message': message})
        else:
            emit('connection_status', {
                'connected': False, 
                'message': f'{message}. Verify: 1) IP is correct ({ip_address}), 2) FluidNC is powered on, 3) Network connection is active, 4) TCP port {port} is open'
            })
    
    @sio.on('disconnect_from_cnc')
    def handle_disconnect_from_cnc():
        session_id = request.sid
        if session_id in active_connections:
            conn = active_connections[session_id]
            ip_address = conn.ip_address
            
            # Remove from session tracking
            del active_connections[session_id]
            
            # Check if this IP has other active sessions
            has_other_sessions = any(
                s != session_id and c.connected 
                for s, c in active_connections.items() 
                if hasattr(c, 'ip_address') and c.ip_address == ip_address
            )
            
            # Only disconnect and remove from IP tracking if no other sessions
            if not has_other_sessions:
                conn.disconnect()
                if ip_address in ip_connections:
                    del ip_connections[ip_address]
            else:
                # Just clear session_id from connection
                conn.session_id = None
            
        clear_session(session_id)
        emit('connection_status', {'connected': False, 'message': 'Disconnected'})
    
    @sio.on('move_axis')
    def handle_move_axis(data):
        session_id = request.sid
        if session_id not in active_connections:
            emit('error', {'data': 'Not connected to CNC'})
            return
        
        axis = data.get('axis', 'X').upper()
        direction = data.get('direction', '+')
        step = float(data.get('step', 1.0))
        
        # Calculate movement distance - divide by 2 if using $J (seems to move 2x the commanded distance)
        # Use G91 (relative mode) + G1 instead of $J to match FluidNC UI behavior exactly
        distance = step if direction == '+' else -step
        
        # Get feedrate from frontend if provided, otherwise use default
        feedrate = int(data.get('feedrate', 100))
        
        conn = active_connections[session_id]
        
        # Use G91 (relative mode) + G1 instead of $J to match FluidNC UI behavior
        # First ensure we're in relative mode, then move
        conn.send_command('G91')
        time.sleep(0.1)  # Small delay
        
        # Send G1 movement command (this should move exactly the commanded distance)
        command = f"G1 {axis}{distance:.3f} F{feedrate}"
        success, message = conn.send_command(command)
        
        if success:
            emit('command_sent', {'command': command, 'message': message})
            # Query position after movement completes
            def query_position_after_move():
                # Wait for movement to complete (step size / feedrate * 60 + buffer)
                movement_time = (abs(step) / feedrate * 60) + 0.5  # Convert to seconds, add buffer
                time.sleep(movement_time)
                # Query position multiple times to catch the update
                # Use status command '?' which returns both MPos and WPos
                for i in range(5):  # Query more times to ensure we get the update
                    conn.send_command('?')
                    time.sleep(0.3)  # Slightly longer delay to ensure response is received
            
            thread = threading.Thread(target=query_position_after_move, daemon=True)
            thread.start()
        else:
            emit('error', {'data': message})
    
    @sio.on('send_command')
    def handle_send_command(data):
        session_id = request.sid
        if session_id not in active_connections:
            emit('error', {'data': 'Not connected to CNC'})
            return
        
        command = data.get('command', '')
        conn = active_connections[session_id]
        success, message = conn.send_command(command)
        
        if success:
            emit('command_sent', {'command': command, 'message': message})
        else:
            emit('error', {'data': message})
    
    @sio.on('get_position')
    def handle_get_position():
        """Query current machine position"""
        session_id = request.sid
        log_debug(f"get_position called for session {session_id}")
        if session_id not in active_connections:
            log_warning(f"Session {session_id} not in active_connections")
            emit('error', {'data': 'Not connected to CNC'})
            return
        
        # Query G54 offset first (if not already stored), then status to get MPos
        conn = active_connections[session_id]
        
        # Check if we already have G54 offset stored
        from position_parser import get_stored_g54_offset
        stored_g54 = get_stored_g54_offset(session_id)
        
        if not stored_g54:
            # Query G54 offset first so it's available when we calculate WPos
            log_debug(f"Querying G54 offset first")
            conn.send_command('$#')
            time.sleep(0.3)  # Wait for G54 response to be processed
        
        # Now query status to get MPos
        success, message = conn.send_command('?')
        
        if success:
            log_debug(f"Status query sent, response should contain position")
            # The position will be parsed and emitted by parse_and_emit_position
            # which is called from send_command
            # WPos will be calculated from MPos and stored G54 offset
        else:
            log_warning(f"Failed to query position: {message}")
            # Fallback to tracked position if query fails
            pos = get_relative_position(session_id)
            position_data = {
                'work': pos.get('work', {'x': 0.0, 'y': 0.0, 'z': 0.0}),
                'machine': pos.get('machine', {'x': 0.0, 'y': 0.0, 'z': 0.0})
            }
            socketio.emit('position_update', position_data, room=session_id)
            log_debug(f"Returning position (fallback): Work (absolute)={pos.get('work')}, Machine (absolute)={pos.get('machine')}")
    
    @sio.on('reset_relative_position')
    def handle_reset_relative_position():
        """Set work coordinate origin to current position using G92"""
        session_id = request.sid
        log_debug(f"reset_relative_position called for session {session_id}")
        if session_id not in active_connections:
            emit('error', {'data': 'Not connected to CNC'})
            return
        
        # Get current work position
        from position_parser import session_positions, session_machine_positions
        current_work = session_positions.get(session_id)
        
        if current_work:
            # Send G92 X0 Y0 Z0 to set current position as work origin
            # This will make the current position become 0,0,0 in work coordinates
            conn = active_connections[session_id]
            success, message = conn.send_command('G92 X0 Y0 Z0')
            
            if success:
                # Update the initial position reference for relative calculations
                reset_initial_position(session_id)
                
                # Query position to get updated values
                time.sleep(0.3)
                conn.send_command('?')
                time.sleep(0.5)
                
                # Emit current positions (both absolute, matching FluidNC UI)
                work_abs = session_positions.get(session_id, {'x': 0.0, 'y': 0.0, 'z': 0.0})
                machine_abs = session_machine_positions.get(session_id, {'x': 0.0, 'y': 0.0, 'z': 0.0})
                position_data = {
                    'work': work_abs,
                    'machine': machine_abs
                }
                socketio.emit('position_update', position_data, room=session_id)
                emit('response', {'data': f'Work coordinate origin set (G92). Display shows absolute positions matching FluidNC UI.'}, room=session_id)
            else:
                emit('error', {'data': f'Failed to set work origin: {message}'}, room=session_id)
        else:
            # Query position first if not available
            conn = active_connections[session_id]
            success, message = conn.send_command('?')
            if success:
                time.sleep(0.5)
                # Try again after query
                current_work = session_positions.get(session_id)
                if current_work:
                    success2, message2 = conn.send_command('G92 X0 Y0 Z0')
                    if success2:
                        reset_initial_position(session_id)
                        time.sleep(0.3)
                        conn.send_command('?')
                        time.sleep(0.5)
                        work_abs = session_positions.get(session_id, {'x': 0.0, 'y': 0.0, 'z': 0.0})
                        machine_abs = session_machine_positions.get(session_id, {'x': 0.0, 'y': 0.0, 'z': 0.0})
                        position_data = {
                            'work': work_abs,
                            'machine': machine_abs
                        }
                        socketio.emit('position_update', position_data, room=session_id)
                        emit('response', {'data': f'Work coordinate origin set (G92). Display shows absolute positions matching FluidNC UI.'}, room=session_id)
                    else:
                        emit('error', {'data': f'Failed to set work origin: {message2}'}, room=session_id)
                else:
                    emit('error', {'data': 'Current position not available after query'}, room=session_id)
            else:
                emit('error', {'data': f'Failed to query position: {message}'}, room=session_id)
    
    @sio.on('move_square')
    def handle_move_square(data):
        """Handle square movement request"""
        session_id = request.sid
        
        # Check if already running
        if is_square_movement_running(session_id):
            emit('square_status', {'status': 'error', 'message': 'Square movement already in progress'})
            return
        
        # Get parameters
        size = float(data.get('size', 50.0))
        feedrate = float(data.get('feedrate', 500.0))
        
        # Get IP address from active connection or use default
        ip_address = DEFAULT_IP
        if session_id in active_connections:
            ip_address = active_connections[session_id].ip_address
        
        # Start square movement in a separate thread
        thread = threading.Thread(target=move_square_tcp, args=(ip_address, size, feedrate, session_id), daemon=True)
        thread.start()
        
        emit('square_status', {'status': 'started', 'message': f'Starting {size}x{size}mm square movement at {feedrate}mm/min...'})
    
    @sio.on('cancel_square')
    def handle_cancel_square():
        """Cancel ongoing square movement"""
        session_id = request.sid
        cancel_square_movement(session_id)
        emit('square_status', {'status': 'cancelled', 'message': 'Square movement cancelled'})
    
    # G-code execution state
    gcode_execution_state = {}  # {session_id: {'state': 'idle'|'running'|'paused'|'cancelled', 'lines': [], 'current_line': 0}}
    
    @sio.on('start_gcode')
    def handle_start_gcode(data):
        """Start executing G-code"""
        session_id = request.sid
        if session_id not in active_connections:
            emit('error', {'data': 'Not connected to CNC'})
            return
        
        lines = data.get('lines', [])
        if not lines:
            emit('error', {'data': 'No G-code lines provided'})
            return
        
        gcode_execution_state[session_id] = {
            'state': 'running',
            'lines': lines,
            'current_line': 0
        }
        
        conn = active_connections[session_id]
        log_info(f"Starting G-code execution: {len(lines)} lines")
        
        # Start execution in a separate thread
        def execute_gcode():
            state = gcode_execution_state.get(session_id)
            if not state:
                return
            
            conn = active_connections.get(session_id)
            if not conn:
                return
            
            while state['current_line'] < len(state['lines']):
                if state['state'] == 'cancelled':
                    log_info("G-code execution cancelled")
                    socketio.emit('gcode_status', {'status': 'cancelled', 'message': 'G-code execution cancelled', 'line': state['current_line']}, room=session_id)
                    break
                
                if state['state'] == 'paused':
                    # Wait until resumed
                    while state['state'] == 'paused' and state['state'] != 'cancelled':
                        time.sleep(0.1)
                    if state['state'] == 'cancelled':
                        break
                
                if state['state'] != 'running':
                    break
                
                line = state['lines'][state['current_line']].strip()
                if line and not line.startswith(';') and not line.startswith('('):
                    log_debug(f"Executing line {state['current_line'] + 1}/{len(state['lines'])}: {line}")
                    success, message = conn.send_command(line)
                    
                    if success:
                        socketio.emit('gcode_status', {
                            'status': 'running',
                            'message': f'Line {state["current_line"] + 1}/{len(state["lines"])}: {line}',
                            'line': state['current_line'],
                            'lineNumber': state['current_line'] + 1
                        }, room=session_id)
                        # Wait a bit for command to execute
                        time.sleep(0.3)
                    else:
                        socketio.emit('gcode_status', {
                            'status': 'error',
                            'message': f'Error at line {state["current_line"] + 1}: {message}',
                            'line': state['current_line'],
                            'lineNumber': state['current_line'] + 1
                        }, room=session_id)
                        log_error(f"G-code error at line {state['current_line'] + 1}: {message}")
                        break
                
                state['current_line'] += 1
            
            if state['state'] != 'cancelled' and state['current_line'] >= len(state['lines']):
                log_info("G-code execution completed")
                socketio.emit('gcode_status', {
                    'status': 'completed',
                    'message': f'G-code execution completed ({len(state["lines"])} lines)',
                    'line': state['current_line']
                }, room=session_id)
            
            # Reset state
            if session_id in gcode_execution_state:
                gcode_execution_state[session_id]['state'] = 'idle'
        
        thread = threading.Thread(target=execute_gcode, daemon=True)
        thread.start()
    
    @sio.on('pause_gcode')
    def handle_pause_gcode():
        """Pause G-code execution"""
        session_id = request.sid
        if session_id in gcode_execution_state:
            gcode_execution_state[session_id]['state'] = 'paused'
            log_info("G-code execution paused")
            emit('gcode_status', {'status': 'paused', 'message': 'G-code execution paused'}, room=session_id)
    
    @sio.on('resume_gcode')
    def handle_resume_gcode():
        """Resume G-code execution"""
        session_id = request.sid
        if session_id in gcode_execution_state:
            gcode_execution_state[session_id]['state'] = 'running'
            log_info("G-code execution resumed")
            emit('gcode_status', {'status': 'running', 'message': 'G-code execution resumed'}, room=session_id)
    
    @sio.on('cancel_gcode')
    def handle_cancel_gcode():
        """Cancel G-code execution"""
        session_id = request.sid
        if session_id in gcode_execution_state:
            gcode_execution_state[session_id]['state'] = 'cancelled'
            log_info("G-code execution cancelled")
            emit('gcode_status', {'status': 'cancelled', 'message': 'G-code execution cancelled'}, room=session_id)


def get_active_connections():
    """Get dictionary of active connections"""
    return active_connections

def get_connection_status(ip_address=None):
    """Get connection status for an IP address or all connections"""
    if ip_address:
        if ip_address in ip_connections:
            conn = ip_connections[ip_address]
            return {
                'connected': conn.connected and conn.sock is not None,
                'ip': ip_address,
                'port': conn.port
            }
        return {'connected': False, 'ip': ip_address}
    else:
        # Return all active IP connections
        return {
            ip: {
                'connected': conn.connected and conn.sock is not None,
                'ip': ip,
                'port': conn.port
            }
            for ip, conn in ip_connections.items()
        }
