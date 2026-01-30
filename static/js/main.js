const socket = io();
let isConnected = false;

// Store last displayed position values to prevent unnecessary DOM updates
let lastDisplayedWorkPos = { x: null, y: null, z: null };
let lastDisplayedMachinePos = { x: null, y: null, z: null };

// Socket event handlers
socket.on('connect', () => {
    addLog('Connected to server', 'info');
});

socket.on('disconnect', () => {
    addLog('Disconnected from server', 'error');
});

socket.on('connection_status', (data) => {
    isConnected = data.connected;
    updateConnectionUI(data.connected, data.message);
});

socket.on('response', (data) => {
    addLog(`Response: ${data.data}`, 'info');
    // Try to parse position from status response
    parsePosition(data.data);
});

socket.on('position_update', (data) => {
    console.log('Received position_update event:', data);
    if (data) {
        let workPos = data.work || null;
        let machinePos = data.machine || null;
        
        // If work coordinates provided, always update them
        if (workPos) {
            // Verify work coordinates are not all zeros (unless that's the actual position)
            const isAllZeros = (workPos.x === 0 && workPos.y === 0 && workPos.z === 0);
            
            // Get current displayed values
            const posXwEl = document.getElementById('posXw');
            const posYwEl = document.getElementById('posYw');
            const posZwEl = document.getElementById('posZw');
            const currentXw = posXwEl ? parseFloat(posXwEl.textContent) : 0;
            const currentYw = posYwEl ? parseFloat(posYwEl.textContent) : 0;
            const currentZw = posZwEl ? parseFloat(posZwEl.textContent) : 0;
            const currentIsAllZeros = (currentXw === 0 && currentYw === 0 && currentZw === 0);
            
            // If new values are zeros but we had non-zero values before, keep the old values
            if (isAllZeros && !currentIsAllZeros && (currentXw !== 0 || currentYw !== 0 || currentZw !== 0)) {
                console.log('Ignoring zero work coordinates, keeping current values');
                workPos = {
                    x: currentXw,
                    y: currentYw,
                    z: currentZw
                };
            }
            
            updatePosition(workPos, machinePos || null);
        }
        // If only machine coordinates provided, preserve current work coordinates
        else if (machinePos) {
            // Get current work coordinates from display (don't use zeros)
            const posXwEl = document.getElementById('posXw');
            const posYwEl = document.getElementById('posYw');
            const posZwEl = document.getElementById('posZw');
            if (posXwEl && posYwEl && posZwEl) {
                const currentXw = parseFloat(posXwEl.textContent) || 0;
                const currentYw = parseFloat(posYwEl.textContent) || 0;
                const currentZw = parseFloat(posZwEl.textContent) || 0;
                
                // Only use current values if they're not all zeros
                if (currentXw !== 0 || currentYw !== 0 || currentZw !== 0) {
                    workPos = {
                        x: currentXw,
                        y: currentYw,
                        z: currentZw
                    };
                    updatePosition(workPos, machinePos);
                } else {
                    // Current values are zeros, just update machine coordinates
                    updatePosition(null, machinePos);
                }
            } else {
                // No display elements, just update machine coordinates
                updatePosition(null, machinePos);
            }
        }
        // Handle old format for backward compatibility
        else if (typeof data.x !== 'undefined' && typeof data.y !== 'undefined' && typeof data.z !== 'undefined') {
            updatePosition({x: data.x, y: data.y, z: data.z}, null);
        } else {
            console.warn('Position update received but no valid coordinates:', data);
        }
    } else {
        console.error('Invalid position_update data:', data);
    }
});

socket.on('command_sent', (data) => {
    addLog(`Command sent: ${data.command}`, 'info');
    // If it's a movement command, query position multiple times after movement
    if (data.command && data.command.startsWith('$J=')) {
        // Extract step size from command to calculate movement time
        const stepMatch = data.command.match(/[XYZ](-?\d+\.?\d*)/);
        const stepSize = stepMatch ? Math.abs(parseFloat(stepMatch[1])) : 1;
        const feedrate = 100; // Default feedrate
        // Calculate movement time: step (mm) / feedrate (mm/min) * 60 (sec/min) + buffer
        const movementTime = (stepSize / feedrate * 60 + 0.5) * 1000; // Convert to milliseconds
        
        console.log(`Movement will take ~${(movementTime/1000).toFixed(1)}s, querying position after`);
        
        // Query position after movement completes, then a few more times
        setTimeout(() => {
            if (isConnected) {
                console.log('Querying position after movement');
                socket.emit('get_position');
                // Query a few more times to catch the update
                setTimeout(() => socket.emit('get_position'), 300);
                setTimeout(() => socket.emit('get_position'), 600);
            }
        }, movementTime);
    }
});

socket.on('error', (data) => {
    addLog(`Error: ${data.data}`, 'error');
});

socket.on('square_status', (data) => {
    updateSquareStatus(data.status, data.message, data.step);
    addLog(`Square Movement: ${data.message}`, data.status === 'error' ? 'error' : 'info');
});

function connectToCNC() {
    const ip = document.getElementById('ipInput').value.trim();
    if (!ip) {
        alert('Please enter an IP address');
        return;
    }
    socket.emit('connect_to_cnc', { ip: ip });
}

function disconnectFromCNC() {
    socket.emit('disconnect_from_cnc');
}

function moveAxis(axis, direction) {
    if (!isConnected) {
        alert('Not connected to CNC');
        return;
    }

    // Get step size based on axis
    let step;
    if (axis === 'Z') {
        step = parseFloat(document.getElementById('stepSizeZ').value);
    } else {
        step = parseFloat(document.getElementById('stepSizeXY').value);
    }
    
    const feedrate = parseFloat(document.getElementById('feedRate').value);
    
    socket.emit('move_axis', {
        axis: axis,
        direction: direction,
        step: step,
        feedrate: feedrate
    });
}

function moveDiagonal(axis1, dir1, axis2, dir2) {
    if (!isConnected) {
        alert('Not connected to CNC');
        return;
    }

    const step = parseFloat(document.getElementById('stepSizeXY').value);
    const feedrate = parseFloat(document.getElementById('feedRate').value);
    
    // Move both axes simultaneously
    socket.emit('move_axis', {
        axis: axis1,
        direction: dir1,
        step: step,
        feedrate: feedrate
    });
    
    // Small delay then move second axis
    setTimeout(() => {
        socket.emit('move_axis', {
            axis: axis2,
            direction: dir2,
            step: step,
            feedrate: feedrate
        });
    }, 50);
}

function homeMachine() {
    if (!isConnected) {
        alert('Not connected to CNC');
        return;
    }
    
    if (confirm('Send machine to home position? This will move all axes to their home positions.')) {
        socket.emit('send_command', { command: '$H' });
    }
}

function setUnit(axis, unit) {
    // This function can be used to set units if needed
    console.log(`Setting unit for ${axis} to ${unit}`);
}

function increaseStepZ() {
    const stepZInput = document.getElementById('stepSizeZ');
    const currentValue = parseFloat(stepZInput.value);
    const newValue = Math.min(currentValue * 2, 100);
    stepZInput.value = newValue.toFixed(1);
}

function decreaseFeedRate() {
    const feedRateInput = document.getElementById('feedRate');
    const currentValue = parseFloat(feedRateInput.value);
    const newValue = Math.max(currentValue / 2, 10);
    feedRateInput.value = Math.round(newValue);
}

function updateConnectionUI(connected, message) {
    const statusDiv = document.getElementById('status');
    const connectBtn = document.getElementById('connectBtn');
    const disconnectBtn = document.getElementById('disconnectBtn');
    const moveButtons = document.querySelectorAll('.btn-grid:not(.btn-empty)');
    const startSquareBtn = document.getElementById('startSquareBtn');
    const resetPosBtn = document.getElementById('resetPosBtn');
    
    if (connected) {
        statusDiv.textContent = `Connected: ${message}`;
        statusDiv.className = 'status connected';
        connectBtn.disabled = true;
        disconnectBtn.disabled = false;
        moveButtons.forEach(btn => btn.disabled = false);
        startSquareBtn.disabled = false;
        if (resetPosBtn) resetPosBtn.disabled = false;
        startPositionUpdates();
    } else {
        statusDiv.textContent = `Disconnected: ${message}`;
        statusDiv.className = 'status disconnected';
        connectBtn.disabled = false;
        disconnectBtn.disabled = true;
        moveButtons.forEach(btn => btn.disabled = true);
        startSquareBtn.disabled = true;
        if (resetPosBtn) resetPosBtn.disabled = true;
        document.getElementById('cancelSquareBtn').disabled = true;
        document.getElementById('squareStatus').style.display = 'none';
        stopPositionUpdates();
    }

    addLog(message, connected ? 'info' : 'error');
}

let positionUpdateInterval = null;

function parsePosition(response) {
    // Parse both WPos and MPos from response
    // Format: <Idle|MPos:100.000,50.000,10.000|WPos:1.000,1.000,1.000|FS:0,0>
    let workPos = null;
    let machinePos = null;
    
    // Parse WPos (work coordinates)
    const wposMatch = response.match(/WPos:([-\d.]+),([-\d.]+),([-\d.]+)/);
    if (wposMatch) {
        workPos = {
            x: parseFloat(wposMatch[1]),
            y: parseFloat(wposMatch[2]),
            z: parseFloat(wposMatch[3])
        };
        console.log('Parsed work position from WPos format:', workPos);
    }
    
    // Parse MPos (machine coordinates)
    const mposMatch = response.match(/MPos:([-\d.]+),([-\d.]+),([-\d.]+)/);
    if (mposMatch) {
        machinePos = {
            x: parseFloat(mposMatch[1]),
            y: parseFloat(mposMatch[2]),
            z: parseFloat(mposMatch[3])
        };
        console.log('Parsed machine position from MPos format:', machinePos);
    }
    
    // Fallback to G54 if neither found
    if (!workPos && !machinePos) {
        const g54Match = response.match(/\[G54:([-\d.]+),([-\d.]+),([-\d.]+)\]/);
        if (g54Match) {
            workPos = {
                x: parseFloat(g54Match[1]),
                y: parseFloat(g54Match[2]),
                z: parseFloat(g54Match[3])
            };
            console.log('Parsed position from G54 format (as work):', workPos);
        }
    }
    
    if (workPos || machinePos) {
        updatePosition(workPos || {x: 0, y: 0, z: 0}, machinePos || {x: 0, y: 0, z: 0});
    }
}

function updatePosition(workPos, machinePos) {
    console.log('Updating position display - Work:', workPos, 'Machine:', machinePos);
    try {
        // Update work coordinates if provided (and not null)
        if (workPos !== null && workPos !== undefined) {
            const posXwEl = document.getElementById('posXw');
            const posYwEl = document.getElementById('posYw');
            const posZwEl = document.getElementById('posZw');
            
            if (posXwEl && posYwEl && posZwEl) {
                const newXw = parseFloat(workPos.x || 0);
                const newYw = parseFloat(workPos.y || 0);
                const newZw = parseFloat(workPos.z || 0);
                
                // Only update if values are not all zeros OR if current display is also zeros
                const isAllZeros = (newXw === 0 && newYw === 0 && newZw === 0);
                const currentIsAllZeros = (lastDisplayedWorkPos.x === 0 && lastDisplayedWorkPos.y === 0 && lastDisplayedWorkPos.z === 0);
                
                if (!isAllZeros || currentIsAllZeros) {
                    posXwEl.textContent = newXw.toFixed(3);
                    posYwEl.textContent = newYw.toFixed(3);
                    posZwEl.textContent = newZw.toFixed(3);
                    
                    lastDisplayedWorkPos.x = newXw;
                    lastDisplayedWorkPos.y = newYw;
                    lastDisplayedWorkPos.z = newZw;
                    
                    console.log(`Updated Work Coordinates: X=${newXw.toFixed(3)}, Y=${newYw.toFixed(3)}, Z=${newZw.toFixed(3)}`);
                } else {
                    console.log('Skipped updating work coordinates (zeros detected, keeping current values)');
                }
            }
        }
        
        // Update machine coordinates if provided (and not null)
        if (machinePos !== null && machinePos !== undefined) {
            const posXmEl = document.getElementById('posXm');
            const posYmEl = document.getElementById('posYm');
            const posZmEl = document.getElementById('posZm');
            
            if (posXmEl && posYmEl && posZmEl) {
                const newXm = parseFloat(machinePos.x || 0);
                const newYm = parseFloat(machinePos.y || 0);
                const newZm = parseFloat(machinePos.z || 0);
                
                posXmEl.textContent = newXm.toFixed(3);
                posYmEl.textContent = newYm.toFixed(3);
                posZmEl.textContent = newZm.toFixed(3);
                
                lastDisplayedMachinePos.x = newXm;
                lastDisplayedMachinePos.y = newYm;
                lastDisplayedMachinePos.z = newZm;
                
                console.log(`Updated Machine Coordinates: X=${newXm.toFixed(3)}, Y=${newYm.toFixed(3)}, Z=${newZm.toFixed(3)}`);
            }
        }
        
        console.log('Position display updated successfully');
    } catch (e) {
        console.error('Error updating position display:', e);
    }
}

function startPositionUpdates() {
    if (positionUpdateInterval) {
        clearInterval(positionUpdateInterval);
    }
    // Query position every 1000ms (1 second) to reduce load
    console.log('Starting position updates');
    positionUpdateInterval = setInterval(() => {
        if (isConnected) {
            socket.emit('get_position');
        }
    }, 1000);
}

function stopPositionUpdates() {
    if (positionUpdateInterval) {
        clearInterval(positionUpdateInterval);
        positionUpdateInterval = null;
    }
    // Reset position display
    updatePosition({x: 0, y: 0, z: 0}, {x: 0, y: 0, z: 0});
}

function startSquareMovement() {
    if (!isConnected) {
        alert('Not connected to CNC');
        return;
    }

    const size = parseFloat(document.getElementById('squareSize').value);
    const feedrate = parseFloat(document.getElementById('squareFeedrate').value);

    if (isNaN(size) || size <= 0) {
        alert('Please enter a valid square size');
        return;
    }

    if (isNaN(feedrate) || feedrate <= 0) {
        alert('Please enter a valid feedrate');
        return;
    }

    document.getElementById('startSquareBtn').disabled = true;
    document.getElementById('cancelSquareBtn').disabled = false;
    document.getElementById('squareStatus').style.display = 'block';
    document.getElementById('squareStatus').textContent = 'Starting square movement...';
    document.getElementById('squareStatus').className = 'status connected';

    socket.emit('move_square', {
        size: size,
        feedrate: feedrate
    });
}

function cancelSquareMovement() {
    socket.emit('cancel_square');
    document.getElementById('startSquareBtn').disabled = false;
    document.getElementById('cancelSquareBtn').disabled = true;
    document.getElementById('squareStatus').textContent = 'Movement cancelled';
    document.getElementById('squareStatus').className = 'status disconnected';
}

function updateSquareStatus(status, message, step) {
    const statusDiv = document.getElementById('squareStatus');
    const startBtn = document.getElementById('startSquareBtn');
    const cancelBtn = document.getElementById('cancelSquareBtn');

    statusDiv.style.display = 'block';
    statusDiv.textContent = message;

    if (status === 'started' || status === 'connected' || status === 'moving' || status === 'position_update') {
        statusDiv.className = 'status connected';
        startBtn.disabled = true;
        cancelBtn.disabled = false;
    } else if (status === 'completed') {
        statusDiv.className = 'status connected';
        startBtn.disabled = false;
        cancelBtn.disabled = true;
    } else if (status === 'error' || status === 'cancelled') {
        statusDiv.className = 'status disconnected';
        startBtn.disabled = false;
        cancelBtn.disabled = true;
    }
}

function resetRelativePosition() {
    if (!isConnected) {
        alert('Not connected to CNC');
        return;
    }
    
    if (confirm('Reset relative position to 0,0,0 at current machine position?')) {
        socket.emit('reset_relative_position');
    }
}

function addLog(message, type = 'info') {
    const logContainer = document.getElementById('logContainer');
    const entry = document.createElement('div');
    entry.className = `log-entry ${type}`;
    const timestamp = new Date().toLocaleTimeString();
    entry.textContent = `[${timestamp}] ${message}`;
    logContainer.appendChild(entry);
    logContainer.scrollTop = logContainer.scrollHeight;
}

function viewLogs() {
    // Fetch logs from API
    fetch('/api/logs?lines=200')
        .then(response => response.json())
        .then(data => {
            // Open logs in a new window/tab
            const logWindow = window.open('', '_blank');
            logWindow.document.write(`
                <html>
                    <head>
                        <title>CNC Controller Logs</title>
                        <style>
                            body { font-family: monospace; padding: 20px; background: #1a1a1a; color: #fff; }
                            pre { white-space: pre-wrap; word-wrap: break-word; }
                            h1 { color: #4a90e2; }
                            .info { color: #4a90e2; }
                            .warning { color: #f39c12; }
                            .error { color: #e74c3c; }
                            .debug { color: #95a5a6; }
                        </style>
                    </head>
                    <body>
                        <h1>CNC Controller Logs</h1>
                        <p><strong>Log File:</strong> ${data.log_file}</p>
                        <hr>
                        <pre>${data.logs}</pre>
                    </body>
                </html>
            `);
        })
        .catch(error => {
            console.error('Error fetching logs:', error);
            alert('Error fetching logs: ' + error.message);
        });
}

function clearLogs() {
    if (confirm('Are you sure you want to clear all logs?')) {
        fetch('/api/logs/clear', { method: 'POST' })
            .then(response => response.json())
            .then(data => {
                if (data.success) {
                    addLog('Logs cleared successfully', 'info');
                } else {
                    addLog('Failed to clear logs', 'error');
                }
            })
            .catch(error => {
                console.error('Error clearing logs:', error);
                addLog('Error clearing logs: ' + error.message, 'error');
            });
    }
}
