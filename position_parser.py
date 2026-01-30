"""
Position parsing and coordinate display - SIMPLIFIED VERSION
"""
import re
from flask_socketio import SocketIO
from logger import debug as log_debug, info as log_info, warning as log_warning, error as log_error


# Global state for position tracking
session_positions = {}  # {session_id: {'x': 0.0, 'y': 0.0, 'z': 0.0}} - work coordinates (absolute)
session_machine_positions = {}  # {session_id: {'x': 0.0, 'y': 0.0, 'z': 0.0}} - machine coordinates (absolute)
initial_positions = {}  # {session_id: {'x': 0.0, 'y': 0.0, 'z': 0.0}} - work coordinates reference point for relative calculation
g54_offsets = {}  # {session_id: {'x': 0.0, 'y': 0.0, 'z': 0.0}} - G54 work coordinate offset
# WPos = MPos - G54_offset (when G54 offset is set)

# SocketIO instance (will be set by app.py)
socketio = None


def set_socketio(sio):
    """Set the SocketIO instance"""
    global socketio
    socketio = sio


def get_g54_offset_from_response(response_text, session_id=None):
    """Extract G54 offset from response (if available) and store it"""
    g54_match = re.search(r'\[G54:([-\d.]+),([-\d.]+),([-\d.]+)\]', response_text)
    if g54_match:
        try:
            offset = {
                'x': float(g54_match.group(1)),
                'y': float(g54_match.group(2)),
                'z': float(g54_match.group(3))
            }
            # Store the offset for this session
            if session_id:
                g54_offsets[session_id] = offset
                log_debug(f"Stored G54 offset: {offset}")
            return offset
        except ValueError:
            pass
    return None


def get_stored_g54_offset(session_id):
    """Get stored G54 offset for a session"""
    if session_id:
        offset = g54_offsets.get(session_id)
        if offset:
            log_debug(f"Retrieved stored G54 offset: {offset}")
        return offset
    return None


def calculate_work_position(machine_pos, session_id):
    """Calculate work position from machine position and G54 offset"""
    if not machine_pos or not session_id:
        return None
    
    # Get G54 offset
    g54_offset = get_stored_g54_offset(session_id)
    
    if g54_offset:
        # WPos = MPos - G54_offset
        work_pos = {
            'x': machine_pos['x'] - g54_offset['x'],
            'y': machine_pos['y'] - g54_offset['y'],
            'z': machine_pos['z'] - g54_offset['z']
        }
        log_debug(f"Calculated WPos: MPos={machine_pos}, G54={g54_offset}, WPos={work_pos}")
        return work_pos
    else:
        # No G54 offset, use machine position as work position
        log_debug(f"No G54 offset, using MPos as WPos: {machine_pos}")
        return machine_pos.copy()


def parse_and_emit_position(response_text, session_id=None):
    """Parse positions from FluidNC status response and emit to client - SIMPLIFIED"""
    global socketio
    
    if not socketio or not session_id:
        return False
    
    # Only process if this looks like a status response with position data
    # Skip "ok" responses and other non-position responses
    if 'MPos:' not in response_text and 'WPos:' not in response_text:
        log_debug(f"Skipping non-position response: {response_text[:100]}")
        return False
    
    # Parse WPos (work coordinates) from response
    work_pos = None
    wpos_match = re.search(r'<[^|]*\|WPos:([-\d.]+),([-\d.]+),([-\d.]+)', response_text)
    if not wpos_match:
        wpos_match = re.search(r'WPos:([-\d.]+),([-\d.]+),([-\d.]+)', response_text)
    
    if wpos_match:
        try:
            work_pos = {
                'x': float(wpos_match.group(1)),
                'y': float(wpos_match.group(2)),
                'z': float(wpos_match.group(3))
            }
            log_debug(f"Parsed WPos from response: {work_pos}")
        except ValueError as e:
            log_warning(f"Error parsing WPos: {e}")
    
    # Parse MPos (machine coordinates) from response
    machine_pos = None
    mpos_match = re.search(r'<[^|]*\|MPos:([-\d.]+),([-\d.]+),([-\d.]+)', response_text)
    if not mpos_match:
        mpos_match = re.search(r'MPos:([-\d.]+),([-\d.]+),([-\d.]+)', response_text)
    
    if mpos_match:
        try:
            machine_pos = {
                'x': float(mpos_match.group(1)),
                'y': float(mpos_match.group(2)),
                'z': float(mpos_match.group(3))
            }
            log_debug(f"Parsed MPos from response: {machine_pos}")
        except ValueError as e:
            log_warning(f"Error parsing MPos: {e}")
    
    # If WPos not found but we have MPos, calculate WPos
    if not work_pos and machine_pos:
        work_pos = calculate_work_position(machine_pos, session_id)
    
    # Update stored positions only if we have valid data
    if work_pos:
        session_positions[session_id] = work_pos.copy()
        log_debug(f"Updated work position: {work_pos}")
    
    if machine_pos:
        session_machine_positions[session_id] = machine_pos.copy()
        log_debug(f"Updated machine position: {machine_pos}")
    
    # Build position data to emit
    position_data = {}
    
    # Always include work coordinates if we have valid ones
    if work_pos:
        position_data['work'] = {
            'x': work_pos['x'],
            'y': work_pos['y'],
            'z': work_pos['z']
        }
    # If no work_pos but we have machine_pos, try to calculate it
    elif machine_pos:
        calculated_work = calculate_work_position(machine_pos, session_id)
        if calculated_work:
            position_data['work'] = {
                'x': calculated_work['x'],
                'y': calculated_work['y'],
                'z': calculated_work['z']
            }
            # Also update stored work position
            session_positions[session_id] = calculated_work.copy()
    # If we don't have work_pos but have a previous valid one, use it to prevent zeros
    elif session_id in session_positions:
        prev_work = session_positions[session_id]
        if prev_work is not None:
            # Only use previous if machine_pos is also available (to ensure consistency)
            if machine_pos:
                position_data['work'] = {
                    'x': prev_work['x'],
                    'y': prev_work['y'],
                    'z': prev_work['z']
                }
                log_debug(f"Using previous work position to prevent zeros: {prev_work}")
    
    # Always include machine coordinates if we have them
    if machine_pos:
        position_data['machine'] = {
            'x': machine_pos['x'],
            'y': machine_pos['y'],
            'z': machine_pos['z']
        }
    
    # Only emit if we have valid position data (don't emit zeros)
    if position_data and ('work' in position_data or 'machine' in position_data):
        socketio.emit('position_update', position_data, room=session_id)
        log_info(f"Emitted position_update: Work={position_data.get('work', 'None')}, Machine={position_data.get('machine', 'None')}")
        return True
    
    return False


def parse_position_from_response(response_text):
    """Parse position from FluidNC status response - prioritizes WPos (work coordinates)"""
    patterns = [
        (r'<[^|]*\|WPos:([-\d.]+),([-\d.]+),([-\d.]+)', 'WPos format (work position - Xw, Yw, Zw)'),
        (r'WPos:([-\d.]+),([-\d.]+),([-\d.]+)', 'WPos format (no brackets - work position)'),
        (r'<[^|]*\|MPos:([-\d.]+),([-\d.]+),([-\d.]+)', 'MPos format (machine position - Xm, Ym, Zm)'),
        (r'MPos:([-\d.]+),([-\d.]+),([-\d.]+)', 'MPos format (no brackets - machine position)'),
    ]
    
    for pattern, desc in patterns:
        match = re.search(pattern, response_text)
        if match:
            try:
                x = float(match.group(1))
                y = float(match.group(2))
                z = float(match.group(3))
                return {'x': x, 'y': y, 'z': z}
            except ValueError:
                continue
    return None


def get_relative_position(session_id):
    """Get positions for a session (both work and machine are absolute to match FluidNC UI)"""
    result = {
        'work': {'x': 0.0, 'y': 0.0, 'z': 0.0},
        'machine': {'x': 0.0, 'y': 0.0, 'z': 0.0}
    }
    
    # Work coordinates (absolute - matches FluidNC UI)
    if session_id in session_positions:
        work_pos = session_positions[session_id]
        if work_pos is not None:
            result['work'] = work_pos.copy()
    
    # Machine coordinates (always absolute)
    if session_id in session_machine_positions:
        machine_pos = session_machine_positions[session_id]
        if machine_pos is not None:
            result['machine'] = machine_pos.copy()
    
    return result


def reset_initial_position(session_id):
    """Reset initial position to current position (work coordinates only)"""
    if session_id in session_positions:
        initial_positions[session_id] = session_positions[session_id].copy()
        log_debug(f"Reset work coordinate reference for {session_id}: {initial_positions[session_id]}")
        return True
    return False


def clear_session(session_id):
    """Clear all session data"""
    if session_id in session_positions:
        del session_positions[session_id]
    if session_id in initial_positions:
        del initial_positions[session_id]
    if session_id in session_machine_positions:
        del session_machine_positions[session_id]
    if session_id in g54_offsets:
        del g54_offsets[session_id]
