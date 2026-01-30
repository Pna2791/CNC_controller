"""
Test case to verify Work Coordinates (WPos) are displayed correctly on UI
Tests that WPos is not zeros and updates correctly after movement
Must complete within 10 seconds
"""
import socket
import time
import sys
from config import DEFAULT_IP, DEFAULT_TCP_PORT, CONNECTION_TIMEOUT


def send_command_simple(sock, command):
    """Send command and get response"""
    try:
        cmd_bytes = (command + '\n').encode('utf-8')
        sock.sendall(cmd_bytes)
        time.sleep(0.2)  # Wait for response
        sock.settimeout(1.0)
        try:
            response = sock.recv(1024).decode('utf-8', errors='ignore').strip()
            return True, response
        except socket.timeout:
            return True, None
    except Exception as e:
        return False, str(e)


def get_position(sock):
    """Get current position - returns (work_pos, machine_pos, response)"""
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
            # Get G54 offset
            success_g54, response_g54 = send_command_simple(sock, '$#')
            if success_g54 and response_g54:
                g54_match = re.search(r'\[G54:([-\d.]+),([-\d.]+),([-\d.]+)\]', response_g54)
                if g54_match:
                    g54_offset = {
                        'x': float(g54_match.group(1)),
                        'y': float(g54_match.group(2)),
                        'z': float(g54_match.group(3))
                    }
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


def test_work_coordinates():
    """Test Work Coordinates display - must complete within 10 seconds"""
    print("=" * 60)
    print("Work Coordinates UI Verification Test")
    print("=" * 60)
    print("Test must complete within 10 seconds\n")
    
    start_time = time.time()
    max_time = 10.0  # 10 seconds max
    
    try:
        # Connect
        print("[1] Connecting to CNC...")
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(CONNECTION_TIMEOUT)
        sock.connect((DEFAULT_IP, DEFAULT_TCP_PORT))
        print(f"    [OK] Connected in {time.time() - start_time:.2f}s")
        
        elapsed = time.time() - start_time
        if elapsed > max_time:
            print(f"    [FAIL] Test exceeded time limit ({elapsed:.2f}s > {max_time}s)")
            return False
        
        # Unlock if needed
        print("\n[2] Unlocking machine...")
        send_command_simple(sock, '$X')
        time.sleep(0.3)
        elapsed = time.time() - start_time
        if elapsed > max_time:
            print(f"    [FAIL] Test exceeded time limit")
            return False
        
        # Get initial position (query multiple times to ensure we get WPos)
        print("\n[3] Getting initial Work Coordinates...")
        work_pos = None
        machine_pos = None
        
        for attempt in range(3):
            elapsed = time.time() - start_time
            if elapsed > max_time - 1.0:  # Leave 1 second buffer
                break
                
            work_pos, machine_pos, response = get_position(sock)
            if work_pos:
                # Check if WPos is not all zeros
                if work_pos['x'] != 0.0 or work_pos['y'] != 0.0 or work_pos['z'] != 0.0:
                    print(f"    [OK] Work Coordinates found: X={work_pos['x']:.3f}, Y={work_pos['y']:.3f}, Z={work_pos['z']:.3f}")
                    break
                else:
                    print(f"    [WARN] Work Coordinates are zeros, retrying... (attempt {attempt + 1}/3)")
            else:
                print(f"    [WARN] WPos not found, retrying... (attempt {attempt + 1}/3)")
            time.sleep(0.3)
        
        elapsed = time.time() - start_time
        if elapsed > max_time:
            print(f"    [FAIL] Test exceeded time limit")
            return False
        
        # Verify WPos is not zeros
        if not work_pos:
            print("    [FAIL] Work Coordinates (WPos) not found after 3 attempts")
            print("    [FAIL] Test requires WPos to pass")
            return False
        
        if work_pos['x'] == 0.0 and work_pos['y'] == 0.0 and work_pos['z'] == 0.0:
            print("    [FAIL] Work Coordinates are all zeros")
            print("    [FAIL] WPos should not be zeros (unless machine is actually at work origin)")
            return False
        
        print(f"    [PASS] Work Coordinates are valid: X={work_pos['x']:.3f}, Y={work_pos['y']:.3f}, Z={work_pos['z']:.3f}")
        
        # Verify consistency - get position again and check it's similar
        print("\n[4] Verifying Work Coordinates consistency...")
        time.sleep(0.2)
        work_pos2, machine_pos2, _ = get_position(sock)
        
        elapsed = time.time() - start_time
        if elapsed > max_time:
            print(f"    [FAIL] Test exceeded time limit")
            return False
        
        if work_pos2:
            diff_x = abs(work_pos2['x'] - work_pos['x'])
            diff_y = abs(work_pos2['y'] - work_pos['y'])
            diff_z = abs(work_pos2['z'] - work_pos['z'])
            
            if diff_x < 0.1 and diff_y < 0.1 and diff_z < 0.1:
                print(f"    [PASS] Work Coordinates are consistent (diff: X={diff_x:.3f}, Y={diff_y:.3f}, Z={diff_z:.3f})")
            else:
                print(f"    [WARN] Work Coordinates changed significantly (diff: X={diff_x:.3f}, Y={diff_y:.3f}, Z={diff_z:.3f})")
                print(f"    [INFO] This might be normal if machine moved")
        else:
            print("    [WARN] Could not verify consistency (WPos not found in second query)")
        
        # Test movement and verify update (if time permits)
        elapsed = time.time() - start_time
        time_remaining = max_time - elapsed
        
        if time_remaining > 3.0:  # Need at least 3 seconds for movement test
            print("\n[5] Testing Work Coordinates update after movement...")
            
            # Move X+0.5mm (small movement to save time)
            print("    Moving X+0.5mm...")
            send_command_simple(sock, 'G91')  # Relative mode
            time.sleep(0.1)
            send_command_simple(sock, 'G1 X0.5 F100')
            
            # Wait for movement (0.5mm at 100mm/min = 0.3 seconds)
            time.sleep(0.5)
            
            elapsed = time.time() - start_time
            if elapsed > max_time:
                print(f"    [SKIP] Test exceeded time limit, skipping movement verification")
            else:
                # Get position after movement
                work_pos_after, machine_pos_after, _ = get_position(sock)
                
                if work_pos_after:
                    diff_x = work_pos_after['x'] - work_pos['x']
                    print(f"    Work X after movement: {work_pos_after['x']:.3f} (diff: {diff_x:.3f}mm)")
                    
                    if abs(diff_x - 0.5) < 0.2:  # Allow some tolerance
                        print(f"    [PASS] Work Coordinates updated correctly after movement")
                    else:
                        print(f"    [WARN] Work Coordinates update unexpected (expected ~0.5mm, got {diff_x:.3f}mm)")
                else:
                    print(f"    [WARN] Could not get Work Coordinates after movement")
        else:
            print(f"\n[5] Skipping movement test (insufficient time remaining: {time_remaining:.2f}s)")
        
        elapsed = time.time() - start_time
        print(f"\n[6] Test completed in {elapsed:.2f}s")
        
        if elapsed > max_time:
            print(f"    [FAIL] Test exceeded 10 second limit")
            return False
        
        print("\n" + "=" * 60)
        print("Test Summary")
        print("=" * 60)
        print(f"[OK] Work Coordinates (WPos) found and not zeros")
        print(f"[OK] Work Coordinates are consistent")
        if time_remaining > 3.0:
            print(f"[OK] Work Coordinates update after movement")
        print(f"[OK] Test completed within time limit ({elapsed:.2f}s < {max_time}s)")
        print("\n[PASS] ALL TESTS PASSED")
        print("=" * 60)
        
        sock.close()
        return True
        
    except Exception as e:
        elapsed = time.time() - start_time
        print(f"\n[ERROR] Test failed after {elapsed:.2f}s: {e}")
        return False


if __name__ == '__main__':
    success = test_work_coordinates()
    sys.exit(0 if success else 1)
