"""
FluidNC TCP Connection Handler
"""
import socket
import threading
import time
from flask_socketio import SocketIO
from logger import debug as log_debug, info as log_info, warning as log_warning, error as log_error


class FluidNCConnection:
    """Handles TCP connection to FluidNC machine"""
    
    def __init__(self, ip_address, port=23, session_id=None, socketio=None, position_parser=None):
        self.ip_address = ip_address
        self.port = port  # TCP port (23 is standard telnet port for FluidNC)
        self.session_id = session_id
        self.sock = None
        self.connected = False
        self.read_thread = None
        self.lock = threading.Lock()
        self.TIMEOUT = 5
        self.socketio = socketio
        self.position_parser = position_parser
        
    def connect(self):
        """Connect to FluidNC via TCP"""
        try:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.sock.settimeout(self.TIMEOUT)
            self.sock.connect((self.ip_address, self.port))
            self.connected = True
            
            # Start reading responses in a separate thread
            self.read_thread = threading.Thread(target=self._read_responses, daemon=True)
            self.read_thread.start()
            
            return True, f"Connected via TCP (port {self.port})"
        except socket.timeout:
            self.connected = False
            return False, f"Connection timeout - check if FluidNC is running and IP is correct"
        except socket.error as e:
            self.connected = False
            return False, f"Cannot reach FluidNC at {self.ip_address}:{self.port} - Check: 1) IP is correct, 2) FluidNC is powered on, 3) Network connection is active"
        except Exception as e:
            self.connected = False
            return False, f"TCP connection failed: {str(e)}"
    
    def _read_responses(self):
        """Read responses from FluidNC in a separate thread"""
        if not self.socketio:
            return
            
        try:
            while self.connected and self.sock:
                try:
                    self.sock.settimeout(1.0)
                    response = self.sock.recv(1024).decode('utf-8', errors='ignore').strip()
                    if response:
                        if self.session_id:
                            self.socketio.emit('response', {'data': response}, room=self.session_id)
                        else:
                            self.socketio.emit('response', {'data': response})
                        # Parse and emit position if it's a status response
                        # Only parse if it contains position data (MPos or WPos), not just "ok" or other responses
                        if self.position_parser and ('MPos:' in response or 'WPos:' in response):
                            self.position_parser(response, self.session_id)
                        # Also parse G54 offset if $# command response (in read thread)
                        elif 'G54:' in response:
                            from position_parser import get_g54_offset_from_response, session_machine_positions, session_positions
                            offset = get_g54_offset_from_response(response, self.session_id)
                            if offset and self.session_id:
                                log_debug(f"G54 offset stored from read thread: {offset}")
                                # Only recalculate WPos if we don't have a valid work position yet
                                # This prevents unnecessary recalculations that cause blinking
                                has_valid_work = False
                                if self.session_id in session_positions:
                                    work_pos_check = session_positions[self.session_id]
                                    if work_pos_check is not None:
                                        has_valid_work = (abs(work_pos_check['x']) > 0.001 or 
                                                         abs(work_pos_check['y']) > 0.001 or 
                                                         abs(work_pos_check['z']) > 0.001)
                                
                                if not has_valid_work and self.session_id in session_machine_positions:
                                    machine_pos = session_machine_positions[self.session_id]
                                    # Check if machine_pos is not None before using it
                                    if machine_pos is not None:
                                        work_pos = {
                                            'x': machine_pos['x'] - offset['x'],
                                            'y': machine_pos['y'] - offset['y'],
                                            'z': machine_pos['z'] - offset['z']
                                        }
                                        # Update and emit position with calculated WPos
                                        session_positions[self.session_id] = work_pos
                                        if self.position_parser:
                                            # Create a fake status response to trigger position emission
                                            fake_response = f"<Idle|MPos:{machine_pos['x']:.3f},{machine_pos['y']:.3f},{machine_pos['z']:.3f}|FS:0,0>"
                                            self.position_parser(fake_response, self.session_id)
                                else:
                                    log_debug(f"G54 offset received but work position already valid, skipping recalculation to prevent blinking")
                except socket.timeout:
                    continue
                except Exception as e:
                    if self.connected:
                        if self.session_id:
                            self.socketio.emit('error', {'data': f"Read error: {str(e)}"}, room=self.session_id)
                        else:
                            self.socketio.emit('error', {'data': f"Read error: {str(e)}"})
                    break
        except Exception as e:
            if self.connected and self.socketio:
                if self.session_id:
                    self.socketio.emit('error', {'data': f"Read loop error: {str(e)}"}, room=self.session_id)
                else:
                    self.socketio.emit('error', {'data': f"Read loop error: {str(e)}"})
    
    def disconnect(self):
        """Disconnect from FluidNC"""
        self.connected = False
        if self.sock:
            try:
                self.sock.close()
            except:
                pass
            self.sock = None
    
    def send_command(self, command):
        """Send G-code command to FluidNC via TCP"""
        if not self.connected or not self.sock:
            return False, "Not connected"
        
        if not self.socketio:
            return False, "SocketIO not initialized"
        
        try:
            with self.lock:
                # Send command with newline
                cmd_bytes = (command + '\n').encode('utf-8')
                self.sock.sendall(cmd_bytes)
                
                # Wait a bit for response
                time.sleep(0.1)
                
                # Try to read response (non-blocking)
                self.sock.settimeout(0.5)
                try:
                    response = self.sock.recv(1024).decode('utf-8', errors='ignore').strip()
                    if response:
                        if self.session_id:
                            self.socketio.emit('response', {'data': response}, room=self.session_id)
                        else:
                            self.socketio.emit('response', {'data': response})
                        # Parse and emit position if it's a status response
                        # Only parse if it contains position data (MPos or WPos), not just "ok" or other responses
                        if self.position_parser and ('MPos:' in response or 'WPos:' in response):
                            self.position_parser(response, self.session_id)
                        # Also parse G54 offset if $# command response
                        elif 'G54:' in response:
                            from position_parser import get_g54_offset_from_response, session_machine_positions, session_positions
                            offset = get_g54_offset_from_response(response, self.session_id)
                            if offset and self.session_id:
                                log_debug(f"G54 offset stored: {offset}")
                                # If we have machine position, recalculate and update WPos
                                if self.session_id in session_machine_positions:
                                    machine_pos = session_machine_positions[self.session_id]
                                    # Check if machine_pos is not None before using it
                                    if machine_pos is not None:
                                        work_pos = {
                                            'x': machine_pos['x'] - offset['x'],
                                            'y': machine_pos['y'] - offset['y'],
                                            'z': machine_pos['z'] - offset['z']
                                        }
                                        # Update stored work position
                                        session_positions[self.session_id] = work_pos
                                        log_debug(f"Recalculated WPos after G54 update: {work_pos}")
                                        # Emit position update with both coordinates
                                        if self.socketio:
                                            position_data = {
                                                'work': work_pos,
                                                'machine': machine_pos
                                            }
                                            self.socketio.emit('position_update', position_data, room=self.session_id)
                                            log_debug(f"Emitted position update after G54 offset change")
                except socket.timeout:
                    # No response is OK, continue
                    pass
                except Exception as e:
                    import traceback
                    log_warning(f"Could not read response: {e}")
                    log_debug(f"Traceback: {traceback.format_exc()}")
                finally:
                    self.sock.settimeout(self.TIMEOUT)
            
            return True, "Command sent via TCP"
        except socket.error as e:
            self.connected = False
            return False, f"Connection lost: {str(e)}"
        except Exception as e:
            return False, f"Send failed: {str(e)}"
