#!/usr/bin/env python3
"""
Test script to connect to FluidNC and get position
"""
import requests
import time
import re

# Configuration
IP_ADDRESS = "192.168.1.15"
PORT = 80

def test_connection():
    """Test connection to FluidNC"""
    print(f"Testing connection to FluidNC at {IP_ADDRESS}...")
    
    # Test 1: Check if server is reachable
    try:
        response = requests.get(f'http://{IP_ADDRESS}/', timeout=5)
        print(f"[OK] Server is reachable (Status: {response.status_code})")
    except requests.exceptions.ConnectionError:
        print(f"[ERROR] Cannot connect to {IP_ADDRESS}")
        print("  Check: 1) IP address is correct, 2) FluidNC is powered on, 3) Network connection")
        return False
    except Exception as e:
        print(f"[ERROR] Connection error: {e}")
        return False
    
    # Test 2: Try different status query commands
    status_commands = ['?', '$G', '$#', 'status']
    
    for cmd in status_commands:
        print(f"\nTesting command: '{cmd}' with 'plain' parameter...")
        try:
            url = f'http://{IP_ADDRESS}/command'
            response = requests.get(url, params={'plain': cmd}, timeout=5)
            print(f"  Status Code: {response.status_code}")
            print(f"  Response: {response.text[:200]}")
            
            if response.status_code == 200:
                # Check if response contains position data
                if 'MPos:' in response.text or '<' in response.text or 'G54:' in response.text:
                    print(f"[OK] Status query successful with command '{cmd}'")
                    if parse_position(response.text):
                        return True
                else:
                    # Still try to parse even if we don't see expected markers
                    if parse_position(response.text):
                        return True
        except Exception as e:
            print(f"[ERROR] Error: {e}")
    
    # Test 3: Try status query with 'cmd' parameter
    print("\nTesting status query with 'cmd' parameter...")
    for cmd in ['?', '$G', '$#']:
        try:
            url = f'http://{IP_ADDRESS}/command'
            response = requests.get(url, params={'cmd': cmd}, timeout=5)
            print(f"  Command '{cmd}' - Status Code: {response.status_code}")
            print(f"  Response: {response.text[:200]}")
            
            if response.status_code == 200:
                if 'MPos:' in response.text or '<' in response.text:
                    print(f"[OK] Status query successful with command '{cmd}'")
                    if parse_position(response.text):
                        return True
        except Exception as e:
            print(f"[ERROR] Error: {e}")
    
    return False

def parse_position(response_text):
    """Parse position from FluidNC status response"""
    print("\n" + "="*50)
    print("Parsing position from response...")
    print(f"Full response: {response_text}")
    print("="*50)
    
    # Try different regex patterns for different response formats
    patterns = [
        # Format from $# command: [G54:X,Y,Z] or [G54:-12.000,5.000,-2.300]
        (r'\[G54:([-\d.]+),([-\d.]+),([-\d.]+)\]', 'G54 coordinate system ($# command)'),
        # Standard MPos format: <Idle|MPos:0.000,0.000,0.000|FS:0,0>
        (r'MPos:([-\d.]+),([-\d.]+),([-\d.]+)', 'MPos format'),
        (r'MPos:\s*([-\d.]+),\s*([-\d.]+),\s*([-\d.]+)', 'MPos format with spaces'),
        (r'<[^|]*\|MPos:([-\d.]+),([-\d.]+),([-\d.]+)', 'MPos with angle brackets'),
    ]
    
    for i, (pattern, desc) in enumerate(patterns, 1):
        match = re.search(pattern, response_text)
        if match:
            try:
                x = float(match.group(1))
                y = float(match.group(2))
                z = float(match.group(3))
                print(f"\n[OK] Position found (pattern {i} - {desc}):")
                print(f"  X: {x:.3f} mm")
                print(f"  Y: {y:.3f} mm")
                print(f"  Z: {z:.3f} mm")
                return True
            except ValueError as e:
                print(f"[ERROR] Error parsing values: {e}")
    
    print("\n[ERROR] Could not parse position from response")
    print("  Response format might be different than expected")
    return False

def get_position():
    """Get current position from FluidNC"""
    print("\n" + "="*50)
    print("Getting current position...")
    print("="*50)
    
    url = f'http://{IP_ADDRESS}/command'
    
    # Try different commands that might return status
    # $# returns coordinate system offsets which include current position
    commands_to_try = ['$#', '$G', '?', 'status']
    
    for cmd in commands_to_try:
        # Try GET with 'plain' parameter
        try:
            print(f"\nTrying GET with 'plain={cmd}'")
            response = requests.get(url, params={'plain': cmd}, timeout=5)
            print(f"  Status: {response.status_code}")
            print(f"  Response: {response.text}")
            
            if response.status_code == 200:
                if 'MPos:' in response.text or '<' in response.text:
                    if parse_position(response.text):
                        return True
        except Exception as e:
            print(f"  Error: {e}")
    
    return False

if __name__ == '__main__':
    print("="*50)
    print("FluidNC Connection and Position Test")
    print("="*50)
    
    # Test connection
    if test_connection():
        print("\n[OK] Connection test passed!")
    else:
        print("\n[ERROR] Connection test failed!")
        exit(1)
    
    # Get position
    if get_position():
        print("\n[OK] Position retrieval successful!")
    else:
        print("\n[ERROR] Position retrieval failed!")
        exit(1)
    
    print("\n" + "="*50)
    print("All tests completed!")
    print("="*50)
