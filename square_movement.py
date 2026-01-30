"""
Square movement functionality for FluidNC
"""
import socket
import time
import re
from flask_socketio import SocketIO
from position_parser import (
    parse_position_from_response, initial_positions, session_positions,
    session_machine_positions
)

# Global state
tcp_connections = {}  # {session_id: socket}
square_movement_status = {}  # {session_id: {'running': bool, 'cancelled': bool}}

# SocketIO instance (will be set by app.py)
socketio = None


def set_socketio(sio):
    """Set the SocketIO instance"""
    global socketio
    socketio = sio


def get_position_tcp(sock, session_id):
    """Query position via TCP and emit relative position to client"""
    if not socketio:
        return None
        
    try:
        cmd_bytes = ('?\n').encode('utf-8')
        sock.sendall(cmd_bytes)
        time.sleep(0.2)
        sock.settimeout(1.0)
        try:
            response = sock.recv(1024).decode('utf-8', errors='ignore').strip()
            if response:
                # Parse both work and machine positions
                work_pos = None
                machine_pos = None
                
                # Parse WPos
                wpos_match = re.search(r'<[^|]*\|WPos:([-\d.]+),([-\d.]+),([-\d.]+)', response)
                if not wpos_match:
                    wpos_match = re.search(r'WPos:([-\d.]+),([-\d.]+),([-\d.]+)', response)
                if wpos_match:
                    work_pos = {
                        'x': float(wpos_match.group(1)),
                        'y': float(wpos_match.group(2)),
                        'z': float(wpos_match.group(3))
                    }
                
                # Parse MPos
                mpos_match = re.search(r'<[^|]*\|MPos:([-\d.]+),([-\d.]+),([-\d.]+)', response)
                if not mpos_match:
                    mpos_match = re.search(r'MPos:([-\d.]+),([-\d.]+),([-\d.]+)', response)
                if mpos_match:
                    machine_pos = {
                        'x': float(mpos_match.group(1)),
                        'y': float(mpos_match.group(2)),
                        'z': float(mpos_match.group(3))
                    }
                
                if work_pos or machine_pos:
                    # Calculate relative positions
                    rel_work = {'x': 0.0, 'y': 0.0, 'z': 0.0}
                    rel_machine = {'x': 0.0, 'y': 0.0, 'z': 0.0}
                    
                    if work_pos:
                        if session_id in initial_positions:
                            ref_pos = initial_positions[session_id]
                            rel_work = {
                                'x': work_pos['x'] - ref_pos['x'],
                                'y': work_pos['y'] - ref_pos['y'],
                                'z': work_pos['z'] - ref_pos['z']
                            }
                        else:
                            initial_positions[session_id] = work_pos.copy()
                        if session_id in session_positions:
                            session_positions[session_id] = work_pos.copy()
                    
                    if machine_pos:
                        # Machine coordinates are always absolute - don't calculate relative
                        if session_id in session_machine_positions:
                            session_machine_positions[session_id] = machine_pos.copy()
                        else:
                            session_machine_positions[session_id] = machine_pos.copy()
                    
                    # Emit both positions (both absolute to match FluidNC UI)
                    position_data = {
                        'work': work_pos.copy() if work_pos else {'x': 0.0, 'y': 0.0, 'z': 0.0},
                        'machine': machine_pos.copy() if machine_pos else {'x': 0.0, 'y': 0.0, 'z': 0.0}
                    }
                    socketio.emit('position_update', position_data, room=session_id)
                    return work_pos or machine_pos  # Return work position if available, else machine
        except socket.timeout:
            pass
        except Exception as e:
            print(f"Error parsing position: {e}")
        finally:
            sock.settimeout(5)
    except Exception as e:
        print(f"Error getting position via TCP: {e}")
    return None


def move_square_tcp(ip_address, size, feedrate, session_id):
    """Move CNC machine in a square pattern using TCP"""
    TCP_PORT = 23
    TIMEOUT = 5
    
    if not socketio:
        return
    
    try:
        # Connect via TCP
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(TIMEOUT)
        sock.connect((ip_address, TCP_PORT))
        tcp_connections[session_id] = sock
        
        # Initialize movement status
        square_movement_status[session_id] = {'running': True, 'cancelled': False}
        
        socketio.emit('square_status', {'status': 'connected', 'message': 'Connected via TCP'}, room=session_id)
        
        # Get initial position (absolute)
        initial_abs_pos = get_position_tcp(sock, session_id)
        if initial_abs_pos:
            # Ensure initial position is set for relative calculations
            if session_id not in initial_positions:
                initial_positions[session_id] = initial_abs_pos.copy()
            socketio.emit('square_status', {
                'status': 'initial_position',
                'message': f'Starting from relative position: X=0.000mm, Y=0.000mm, Z=0.000mm'
            }, room=session_id)
        
        # Enable relative positioning
        cmd = "G91\n"
        sock.sendall(cmd.encode('utf-8'))
        time.sleep(0.2)
        socketio.emit('square_status', {'status': 'moving', 'step': 1, 'message': f'Moving +X by {size}mm...'}, room=session_id)
        
        # Step 1: Move +X
        if square_movement_status[session_id]['cancelled']:
            return
        cmd = f"G1 X{size} F{feedrate}\n"
        sock.sendall(cmd.encode('utf-8'))
        movement_time = (abs(size) / feedrate * 60) + 0.5
        time.sleep(movement_time)
        pos = get_position_tcp(sock, session_id)
        # Position is already emitted by get_position_tcp, just show status
        if pos:
            socketio.emit('square_status', {
                'status': 'position_update',
                'step': 1,
                'message': f'Step 1 completed - Position updated'
            }, room=session_id)
        
        # Step 2: Move +Y
        if square_movement_status[session_id]['cancelled']:
            return
        socketio.emit('square_status', {'status': 'moving', 'step': 2, 'message': f'Moving +Y by {size}mm...'}, room=session_id)
        cmd = f"G1 Y{size} F{feedrate}\n"
        sock.sendall(cmd.encode('utf-8'))
        time.sleep(movement_time)
        pos = get_position_tcp(sock, session_id)
        if pos:
            socketio.emit('square_status', {
                'status': 'position_update',
                'step': 2,
                'message': f'Step 2 completed - Position updated'
            }, room=session_id)
        
        # Step 3: Move -X
        if square_movement_status[session_id]['cancelled']:
            return
        socketio.emit('square_status', {'status': 'moving', 'step': 3, 'message': f'Moving -X by {size}mm...'}, room=session_id)
        cmd = f"G1 X-{size} F{feedrate}\n"
        sock.sendall(cmd.encode('utf-8'))
        time.sleep(movement_time)
        pos = get_position_tcp(sock, session_id)
        if pos:
            socketio.emit('square_status', {
                'status': 'position_update',
                'step': 3,
                'message': f'Step 3 completed - Position updated'
            }, room=session_id)
        
        # Step 4: Move -Y (return to start)
        if square_movement_status[session_id]['cancelled']:
            return
        socketio.emit('square_status', {'status': 'moving', 'step': 4, 'message': f'Moving -Y by {size}mm (returning to start)...'}, room=session_id)
        cmd = f"G1 Y-{size} F{feedrate}\n"
        sock.sendall(cmd.encode('utf-8'))
        time.sleep(movement_time)
        pos = get_position_tcp(sock, session_id)
        if pos:
            socketio.emit('square_status', {
                'status': 'position_update',
                'step': 4,
                'message': f'Step 4 completed - Position updated'
            }, room=session_id)
        
        # Restore absolute positioning
        cmd = "G90\n"
        sock.sendall(cmd.encode('utf-8'))
        time.sleep(0.2)
        
        # Get final position (relative) - position is already emitted by get_position_tcp
        final_abs_pos = get_position_tcp(sock, session_id)
        if final_abs_pos:
            socketio.emit('square_status', {
                'status': 'completed',
                'message': f'Square movement completed! Final position displayed above.'
            }, room=session_id)
        else:
            socketio.emit('square_status', {'status': 'completed', 'message': 'Square movement completed!'}, room=session_id)
        
        square_movement_status[session_id]['running'] = False
        
    except socket.timeout:
        socketio.emit('square_status', {'status': 'error', 'message': 'Connection timeout'}, room=session_id)
        square_movement_status[session_id]['running'] = False
    except socket.error as e:
        socketio.emit('square_status', {'status': 'error', 'message': f'Connection error: {str(e)}'}, room=session_id)
        square_movement_status[session_id]['running'] = False
    except Exception as e:
        socketio.emit('square_status', {'status': 'error', 'message': f'Error: {str(e)}'}, room=session_id)
        square_movement_status[session_id]['running'] = False
    finally:
        if session_id in tcp_connections:
            try:
                tcp_connections[session_id].close()
            except:
                pass
            del tcp_connections[session_id]
        if session_id in square_movement_status:
            square_movement_status[session_id]['running'] = False


def cancel_square_movement(session_id):
    """Cancel ongoing square movement"""
    if session_id in square_movement_status:
        square_movement_status[session_id]['cancelled'] = True
        square_movement_status[session_id]['running'] = False
        
        # Send emergency stop
        if session_id in tcp_connections:
            try:
                tcp_connections[session_id].sendall(b'!\n')  # Emergency stop
                time.sleep(0.5)
                tcp_connections[session_id].sendall(b'$X\n')  # Unlock
            except:
                pass


def is_square_movement_running(session_id):
    """Check if square movement is running for a session"""
    return session_id in square_movement_status and square_movement_status[session_id].get('running', False)
