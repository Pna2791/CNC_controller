#!/usr/bin/env python3
"""
Python script to move FluidNC CNC machine in a 50x50mm square pattern using TCP
"""
import socket
import time
import sys
import re

# Configuration
IP_ADDRESS = "192.168.1.15"
TCP_PORT = 23  # Standard telnet port for FluidNC G-code commands
SQUARE_SIZE = 50.0  # mm
FEEDRATE = 500  # mm/min (adjust as needed for your machine)
TIMEOUT = 5  # seconds

def connect_to_cnc(ip, port):
    """Connect to FluidNC via TCP socket"""
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(TIMEOUT)
        print(f"Connecting to {ip}:{port}...")
        sock.connect((ip, port))
        print(f"[OK] Connected to FluidNC at {ip}:{port}")
        return sock
    except socket.timeout:
        print(f"[ERROR] Connection timeout - check if FluidNC is running and IP is correct")
        return None
    except socket.error as e:
        print(f"[ERROR] Connection failed: {e}")
        print(f"  Check: 1) IP address is correct ({ip})")
        print(f"         2) FluidNC is powered on")
        print(f"         3) Network connection is active")
        print(f"         4) TCP port {port} is open")
        return None

def send_command(sock, command, wait_response=True):
    """Send G-code command to FluidNC and optionally wait for response"""
    try:
        # Send command with newline
        cmd_bytes = (command + '\n').encode('utf-8')
        sock.sendall(cmd_bytes)
        print(f"  Sent: {command}")
        
        if wait_response:
            # Wait a bit for response
            time.sleep(0.1)
            # Try to read response (non-blocking)
            sock.settimeout(0.5)
            try:
                response = sock.recv(1024).decode('utf-8', errors='ignore').strip()
                if response:
                    print(f"  Response: {response}")
            except socket.timeout:
                # No response is OK, continue
                pass
            except Exception as e:
                print(f"  Warning: Could not read response: {e}")
            finally:
                sock.settimeout(TIMEOUT)
        
        return True
    except Exception as e:
        print(f"[ERROR] Failed to send command '{command}': {e}")
        return False

def parse_position(response_text):
    """Parse position from FluidNC status response"""
    # Try different regex patterns for different response formats
    patterns = [
        # MPos format (actual machine position): <Idle|MPos:0.000,0.000,0.000|FS:0,0>
        (r'<[^|]*\|MPos:([-\d.]+),([-\d.]+),([-\d.]+)', 'MPos format (machine position)'),
        # WPos format (work position): <Idle|WPos:0.000,0.000,0.000|FS:0,0>
        (r'<[^|]*\|WPos:([-\d.]+),([-\d.]+),([-\d.]+)', 'WPos format (work position)'),
        # MPos format without brackets
        (r'MPos:([-\d.]+),([-\d.]+),([-\d.]+)', 'MPos format (no brackets)'),
        # WPos format without brackets
        (r'WPos:([-\d.]+),([-\d.]+),([-\d.]+)', 'WPos format (no brackets)'),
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

def get_position(sock):
    """Query and return current machine position"""
    try:
        # Send status query command
        cmd_bytes = ('?\n').encode('utf-8')
        sock.sendall(cmd_bytes)
        
        # Wait for response
        time.sleep(0.2)
        sock.settimeout(1.0)
        try:
            response = sock.recv(1024).decode('utf-8', errors='ignore').strip()
            if response:
                position = parse_position(response)
                return position
        except socket.timeout:
            pass
        finally:
            sock.settimeout(TIMEOUT)
    except Exception as e:
        print(f"  Warning: Could not get position: {e}")
    return None

def wait_for_movement(sock, distance, feedrate):
    """Wait for movement to complete based on distance and feedrate"""
    # Calculate time needed: distance (mm) / feedrate (mm/min) * 60 (sec/min) + buffer
    movement_time = (abs(distance) / feedrate * 60) + 0.5
    print(f"  Waiting {movement_time:.2f} seconds for movement to complete...")
    time.sleep(movement_time)
    
    # Optionally wait for "ok" response
    try:
        sock.settimeout(1.0)
        response = sock.recv(1024).decode('utf-8', errors='ignore').strip()
        if response:
            print(f"  Status: {response}")
    except socket.timeout:
        pass
    except Exception as e:
        print(f"  Warning: {e}")
    finally:
        sock.settimeout(TIMEOUT)

def move_square(sock, size, feedrate):
    """Move CNC machine in a square pattern"""
    print(f"\nStarting square movement: {size}x{size}mm at {feedrate}mm/min")
    print("="*60)
    
    # Get initial position
    print("\nGetting initial position...")
    initial_pos = get_position(sock)
    if initial_pos:
        print(f"  Initial Position: X={initial_pos['x']:.3f}mm, Y={initial_pos['y']:.3f}mm, Z={initial_pos['z']:.3f}mm")
    else:
        print("  Could not get initial position (continuing anyway)")
    
    # Enable relative positioning (G91)
    if not send_command(sock, "G91", wait_response=True):
        print("[ERROR] Failed to set relative positioning")
        return False
    
    time.sleep(0.2)
    
    # Move in square pattern:
    # 1. Move +X
    print(f"\n1. Moving +X by {size}mm...")
    if not send_command(sock, f"G1 X{size} F{feedrate}", wait_response=True):
        return False
    wait_for_movement(sock, size, feedrate)
    pos = get_position(sock)
    if pos:
        print(f"  Current Position: X={pos['x']:.3f}mm, Y={pos['y']:.3f}mm, Z={pos['z']:.3f}mm")
    
    # 2. Move +Y
    print(f"\n2. Moving +Y by {size}mm...")
    if not send_command(sock, f"G1 Y{size} F{feedrate}", wait_response=True):
        return False
    wait_for_movement(sock, size, feedrate)
    pos = get_position(sock)
    if pos:
        print(f"  Current Position: X={pos['x']:.3f}mm, Y={pos['y']:.3f}mm, Z={pos['z']:.3f}mm")
    
    # 3. Move -X
    print(f"\n3. Moving -X by {size}mm...")
    if not send_command(sock, f"G1 X-{size} F{feedrate}", wait_response=True):
        return False
    wait_for_movement(sock, size, feedrate)
    pos = get_position(sock)
    if pos:
        print(f"  Current Position: X={pos['x']:.3f}mm, Y={pos['y']:.3f}mm, Z={pos['z']:.3f}mm")
    
    # 4. Move -Y (return to start)
    print(f"\n4. Moving -Y by {size}mm (returning to start)...")
    if not send_command(sock, f"G1 Y-{size} F{feedrate}", wait_response=True):
        return False
    wait_for_movement(sock, size, feedrate)
    pos = get_position(sock)
    if pos:
        print(f"  Current Position: X={pos['x']:.3f}mm, Y={pos['y']:.3f}mm, Z={pos['z']:.3f}mm")
    
    # Restore absolute positioning (G90) - optional but good practice
    print(f"\nRestoring absolute positioning...")
    send_command(sock, "G90", wait_response=True)
    
    # Get final position
    print("\nGetting final position...")
    final_pos = get_position(sock)
    if final_pos:
        print(f"  Final Position: X={final_pos['x']:.3f}mm, Y={final_pos['y']:.3f}mm, Z={final_pos['z']:.3f}mm")
        if initial_pos:
            dx = final_pos['x'] - initial_pos['x']
            dy = final_pos['y'] - initial_pos['y']
            dz = final_pos['z'] - initial_pos['z']
            print(f"  Total Displacement: X={dx:.3f}mm, Y={dy:.3f}mm, Z={dz:.3f}mm")
    
    print("\n" + "="*60)
    print("[OK] Square movement completed!")
    return True

def main():
    """Main function"""
    print("="*60)
    print("FluidNC Square Movement Script")
    print("="*60)
    print(f"Target: {IP_ADDRESS}:{TCP_PORT}")
    print(f"Pattern: {SQUARE_SIZE}x{SQUARE_SIZE}mm square")
    print(f"Feedrate: {FEEDRATE}mm/min")
    print("="*60)
    
    # Connect to CNC
    sock = connect_to_cnc(IP_ADDRESS, TCP_PORT)
    if not sock:
        print("\n[ERROR] Failed to connect. Exiting.")
        sys.exit(1)
    
    try:
        # Perform square movement
        success = move_square(sock, SQUARE_SIZE, FEEDRATE)
        
        if success:
            print("\n[SUCCESS] All movements completed successfully!")
        else:
            print("\n[ERROR] Movement sequence failed!")
            sys.exit(1)
            
    except KeyboardInterrupt:
        print("\n\n[WARNING] Interrupted by user!")
        print("Sending emergency stop...")
        send_command(sock, "!", wait_response=False)  # Emergency stop
        time.sleep(0.5)
        print("Sending reset...")
        send_command(sock, "$X", wait_response=False)  # Unlock after reset
    except Exception as e:
        print(f"\n[ERROR] Unexpected error: {e}")
        sys.exit(1)
    finally:
        # Close connection
        print("\nClosing connection...")
        sock.close()
        print("[OK] Disconnected")

if __name__ == '__main__':
    main()
