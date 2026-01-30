"""
Test script to verify CNC movement and position updates
Tests: X+1mm, then X-1mm, and verifies position values
Uses existing API functions from the codebase
"""
import socket
import time
from config import DEFAULT_IP, DEFAULT_TCP_PORT, CONNECTION_TIMEOUT
from position_parser import parse_position_from_response

# Configuration
IP_ADDRESS = DEFAULT_IP
TCP_PORT = DEFAULT_TCP_PORT
TIMEOUT = CONNECTION_TIMEOUT

def send_command_simple(sock, command):
    """Send command and return response - simple version for testing"""
    try:
        cmd_bytes = (command + '\n').encode('utf-8')
        sock.sendall(cmd_bytes)
        time.sleep(0.2)
        
        sock.settimeout(1.0)
        try:
            response = sock.recv(1024).decode('utf-8', errors='ignore').strip()
            return True, response
        except socket.timeout:
            return True, None
    except Exception as e:
        return False, str(e)

def get_g54_offset(sock):
    """Get G54 work coordinate offset using $# command"""
    success, response = send_command_simple(sock, '$#')
    if success and response:
        import re
        # Parse G54 offset: [G54:X,Y,Z] or [G54:-12.000,5.000,-2.300]
        g54_match = re.search(r'\[G54:([-\d.]+),([-\d.]+),([-\d.]+)\]', response)
        if g54_match:
            return {
                'x': float(g54_match.group(1)),
                'y': float(g54_match.group(2)),
                'z': float(g54_match.group(3))
            }
    return None

def get_position(sock):
    """Query and return current position - calculates WPos from MPos and G54 if needed"""
    success, response = send_command_simple(sock, '?')
    if success and response:
        import re
        work_pos = None
        machine_pos = None
        
        # Try to get WPos directly from status response
        wpos_match = re.search(r'<[^|]*\|WPos:([-\d.]+),([-\d.]+),([-\d.]+)', response)
        if not wpos_match:
            wpos_match = re.search(r'WPos:([-\d.]+),([-\d.]+),([-\d.]+)', response)
        if wpos_match:
            work_pos = {
                'x': float(wpos_match.group(1)),
                'y': float(wpos_match.group(2)),
                'z': float(wpos_match.group(3))
            }
        
        # Get MPos (machine coordinates)
        mpos_match = re.search(r'<[^|]*\|MPos:([-\d.]+),([-\d.]+),([-\d.]+)', response)
        if not mpos_match:
            mpos_match = re.search(r'MPos:([-\d.]+),([-\d.]+),([-\d.]+)', response)
        if mpos_match:
            machine_pos = {
                'x': float(mpos_match.group(1)),
                'y': float(mpos_match.group(2)),
                'z': float(mpos_match.group(3))
            }
        
        # If WPos not found but we have MPos, calculate WPos from MPos and G54 offset
        if not work_pos and machine_pos:
            g54_offset = get_g54_offset(sock)
            if g54_offset:
                # WPos = MPos - G54_offset
                work_pos = {
                    'x': machine_pos['x'] - g54_offset['x'],
                    'y': machine_pos['y'] - g54_offset['y'],
                    'z': machine_pos['z'] - g54_offset['z']
                }
            else:
                # If no G54 offset, assume work coordinates = machine coordinates
                work_pos = machine_pos.copy()
        
        return work_pos, machine_pos, response
    return None, None, None

def test_movement():
    """Test X+1mm then X-1mm movement"""
    print("=" * 60)
    print("CNC Movement Test")
    print("=" * 60)
    
    try:
        # Connect
        print(f"\n[1] Connecting to {IP_ADDRESS}:{TCP_PORT}...")
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(TIMEOUT)
        sock.connect((IP_ADDRESS, TCP_PORT))
        print("    [OK] Connected successfully")
        
        # Get initial position
        print("\n[2] Getting initial position...")
        time.sleep(0.5)
        initial_work, initial_machine, response = get_position(sock)
        
        if initial_work:
            print(f"    Initial Work Position (WPos): X={initial_work['x']:.3f}, Y={initial_work['y']:.3f}, Z={initial_work['z']:.3f}")
        else:
            print("    [ERROR] WPos not found in response")
            print(f"    Response: {response[:200] if response else 'No response'}")
            print("    [ERROR] Test requires WPos to pass - FluidNC must include WPos in status responses")
            sock.close()
            return False
        
        if initial_machine:
            print(f"    Initial Machine Position (MPos): X={initial_machine['x']:.3f}, Y={initial_machine['y']:.3f}, Z={initial_machine['z']:.3f}")
        else:
            print("    [ERROR] MPos not found in response")
            print(f"    Response: {response[:200] if response else 'No response'}")
            sock.close()
            return False
        
        # Unlock if needed
        print("\n[3] Unlocking machine...")
        success, response = send_command_simple(sock, '$X')
        if success:
            print("    [OK] Unlock command sent")
        time.sleep(0.5)
        
        # Move X+1mm
        print("\n[4] Moving X+1mm...")
        feedrate = 100
        command = f"$J=X1.000F{feedrate}"
        success, response = send_command_simple(sock, command)
        if success:
            print(f"    [OK] Jog command sent: {command}")
        else:
            print(f"    [ERROR] Failed to send command: {response}")
            sock.close()
            return False
        
        # Wait for movement to complete
        movement_time = (1.0 / feedrate * 60) + 1.0
        print(f"    Waiting {movement_time:.1f}s for movement to complete...")
        time.sleep(movement_time)
        
        # Query status multiple times to ensure we get updated position
        print("    Querying status multiple times...")
        for i in range(3):
            time.sleep(0.3)
            get_position(sock)
        
        # Get position after X+1
        print("\n[5] Getting position after X+1mm...")
        time.sleep(1.0)
        after_plus_work, after_plus_machine, response = get_position(sock)
        
        if after_plus_work:
            print(f"    Work Position (WPos): X={after_plus_work['x']:.3f}, Y={after_plus_work['y']:.3f}, Z={after_plus_work['z']:.3f}")
            if initial_work:
                diff_x = after_plus_work['x'] - initial_work['x']
                print(f"    Work X difference: {diff_x:.3f}mm (expected: ~1.000mm)")
        else:
            print("    [ERROR] WPos not found in response after X+1 movement")
            print("    [ERROR] Test requires WPos to pass")
        
        if after_plus_machine:
            print(f"    Machine Position (MPos): X={after_plus_machine['x']:.3f}, Y={after_plus_machine['y']:.3f}, Z={after_plus_machine['z']:.3f}")
            if initial_machine:
                diff_x = after_plus_machine['x'] - initial_machine['x']
                print(f"    Machine X difference: {diff_x:.3f}mm (expected: ~1.000mm)")
        else:
            print("    [WARN] MPos not found in response")
        
        # Try a few more times if position didn't change
        if initial_machine and after_plus_machine:
            if abs(after_plus_machine['x'] - initial_machine['x']) < 0.01:
                print("    Position didn't change, querying again...")
                for i in range(3):
                    time.sleep(0.5)
                    after_plus_work, after_plus_machine, response = get_position(sock)
                    if after_plus_machine and abs(after_plus_machine['x'] - initial_machine['x']) > 0.01:
                        break
        
        # Move X-1mm
        print("\n[6] Moving X-1mm...")
        command = f"$J=X-1.000F{feedrate}"
        success, response = send_command_simple(sock, command)
        if success:
            print(f"    [OK] Jog command sent: {command}")
        else:
            print(f"    [ERROR] Failed to send command: {response}")
            sock.close()
            return False
        
        # Wait for movement to complete
        print(f"    Waiting {movement_time:.1f}s for movement to complete...")
        time.sleep(movement_time)
        
        # Get position after X-1
        print("\n[7] Getting position after X-1mm...")
        time.sleep(1.0)
        after_minus_work, after_minus_machine, response = get_position(sock)
        
        if after_minus_work:
            print(f"    Work Position (WPos): X={after_minus_work['x']:.3f}, Y={after_minus_work['y']:.3f}, Z={after_minus_work['z']:.3f}")
            if initial_work:
                diff_x = after_minus_work['x'] - initial_work['x']
                print(f"    Work X difference from initial: {diff_x:.3f}mm (expected: ~0.000mm)")
        else:
            print("    [ERROR] WPos not found in response after X-1 movement")
            print("    [ERROR] Test requires WPos to pass")
        
        if after_minus_machine:
            print(f"    Machine Position (MPos): X={after_minus_machine['x']:.3f}, Y={after_minus_machine['y']:.3f}, Z={after_minus_machine['z']:.3f}")
            if initial_machine:
                diff_x = after_minus_machine['x'] - initial_machine['x']
                print(f"    Machine X difference from initial: {diff_x:.3f}mm (expected: ~0.000mm)")
        else:
            print("    [WARN] MPos not found in response")
        
        # Try a few more times if position didn't change
        if after_plus_machine and after_minus_machine:
            if abs(after_minus_machine['x'] - after_plus_machine['x']) < 0.01:
                print("    Position didn't change, querying again...")
                for i in range(3):
                    time.sleep(0.5)
                    after_minus_work, after_minus_machine, response = get_position(sock)
                    if after_minus_machine and abs(after_minus_machine['x'] - after_plus_machine['x']) > 0.01:
                        break
        
        # Summary
        print("\n" + "=" * 60)
        print("Test Summary")
        print("=" * 60)
        
        all_passed = True
        
        if initial_work and after_plus_work and after_minus_work:
            work_diff_plus = after_plus_work['x'] - initial_work['x']
            work_diff_minus = after_minus_work['x'] - initial_work['x']
            
            print(f"\nWork Coordinates (WPos):")
            print(f"  Initial X: {initial_work['x']:.3f}mm")
            print(f"  After X+1: {after_plus_work['x']:.3f}mm (diff: {work_diff_plus:+.3f}mm)")
            print(f"  After X-1: {after_minus_work['x']:.3f}mm (diff: {work_diff_minus:+.3f}mm)")
            
            if 0.5 <= abs(work_diff_plus) <= 2.0:
                print(f"  [PASS] X+1 movement: PASSED (moved {work_diff_plus:+.3f}mm, within acceptable range)")
            else:
                print(f"  [FAIL] X+1 movement: FAILED (expected ~1.000mm, got {work_diff_plus:.3f}mm)")
                all_passed = False
            
            if abs(work_diff_minus) < 0.1:
                print("  [PASS] X-1 movement (return to start): PASSED")
            else:
                print(f"  [FAIL] X-1 movement (return to start): FAILED (expected ~0.000mm, got {work_diff_minus:.3f}mm)")
                all_passed = False
        else:
            print("\n[FAIL] Work Coordinates (WPos): Could not verify (missing from FluidNC response)")
            print("       Reason: FluidNC status response only contains MPos, not WPos")
            print("       Test requires WPos to pass - ensure FluidNC includes WPos in status responses")
            print("       You may need to set a work coordinate offset (G54, G55, etc.) or configure FluidNC")
            all_passed = False
        
        if initial_machine and after_plus_machine and after_minus_machine:
            machine_diff_plus = after_plus_machine['x'] - initial_machine['x']
            machine_diff_minus = after_minus_machine['x'] - initial_machine['x']
            
            print(f"\nMachine Coordinates (MPos):")
            print(f"  Initial X: {initial_machine['x']:.3f}mm")
            print(f"  After X+1: {after_plus_machine['x']:.3f}mm (diff: {machine_diff_plus:+.3f}mm)")
            print(f"  After X-1: {after_minus_machine['x']:.3f}mm (diff: {machine_diff_minus:+.3f}mm)")
            
            if 0.5 <= abs(machine_diff_plus) <= 2.0:
                print(f"  [PASS] X+1 movement: PASSED (moved {machine_diff_plus:+.3f}mm, within acceptable range)")
            else:
                print(f"  [FAIL] X+1 movement: FAILED (expected ~1.000mm, got {machine_diff_plus:.3f}mm)")
                all_passed = False
            
            if abs(machine_diff_minus) < 0.1:
                print("  [PASS] X-1 movement (return to start): PASSED")
            else:
                print(f"  [FAIL] X-1 movement (return to start): FAILED (expected ~0.000mm, got {machine_diff_minus:.3f}mm)")
                all_passed = False
        else:
            print("\n[WARN] Machine Coordinates (MPos): Could not verify (missing data)")
            all_passed = False
        
        print("\n" + "=" * 60)
        if all_passed:
            print("[PASS] ALL TESTS PASSED")
        else:
            print("[FAIL] SOME TESTS FAILED")
        print("=" * 60)
        
        sock.close()
        return all_passed
        
    except socket.timeout:
        print("[ERROR] Connection timeout - check if FluidNC is running and IP is correct")
        return False
    except socket.error as e:
        print(f"[ERROR] Connection error: {e}")
        return False
    except Exception as e:
        print(f"[ERROR] Error: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == '__main__':
    success = test_movement()
    exit(0 if success else 1)
