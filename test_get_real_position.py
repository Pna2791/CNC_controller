#!/usr/bin/env python3
"""
Test to find the correct way to get actual machine position from FluidNC
"""
import requests
import time

IP_ADDRESS = "192.168.1.15"

def test_position_commands():
    """Test different commands to get actual position"""
    url = f'http://{IP_ADDRESS}/command'
    
    print("Testing commands to get ACTUAL machine position (not offsets)...")
    print("="*60)
    
    # Commands to try
    commands = [
        ('$Report/Status=1', 'Enable status reporting'),
        ('?', 'Status query'),
        ('$G', 'Get current G-code state'),
        ('$#', 'Get coordinate system offsets (NOT position!)'),
    ]
    
    for cmd, desc in commands:
        print(f"\n{desc}: '{cmd}'")
        try:
            response = requests.get(url, params={'plain': cmd}, timeout=5)
            print(f"  Status: {response.status_code}")
            print(f"  Response: {response.text[:300]}")
            
            # Check for position indicators
            if 'MPos:' in response.text:
                print("  [FOUND] Contains MPos (machine position)!")
            if 'WPos:' in response.text:
                print("  [FOUND] Contains WPos (work position)!")
            if 'G54:' in response.text:
                print("  [NOTE] Contains G54 (this is OFFSET, not position!)")
        except Exception as e:
            print(f"  Error: {e}")
    
    print("\n" + "="*60)
    print("NOTE: $# returns coordinate system OFFSETS, not current position!")
    print("We need MPos or WPos for actual position.")

if __name__ == '__main__':
    test_position_commands()
