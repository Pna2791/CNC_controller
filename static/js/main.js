const socket = io();
let isConnected = false;

// Store last displayed position values to prevent unnecessary DOM updates
let lastDisplayedWorkPos = { x: null, y: null, z: null };
let lastDisplayedMachinePos = { x: null, y: null, z: null };

// Visualizer state
let visualizerCanvas = null;
let visualizerCtx = null;
let toolPath = [];
let currentPosition = { x: 0, y: 0, z: 0 };

// G-code file state
let loadedGcodeFile = null;
let gcodeContent = '';
let gcodeExecutionState = 'idle'; // 'idle', 'running', 'paused', 'cancelled'
let gcodeCurrentLine = 0;
let gcodeLines = [];

// Initialize on page load
document.addEventListener('DOMContentLoaded', () => {
    initializeTabs();
    initializeVisualizer();
    updateStatusBar();
    checkExistingConnection();
    restoreGcodeFile();
});

// Tab switching functionality
function initializeTabs() {
    // Middle panel tabs only (left panel no longer uses tabs)
    const middleTabs = document.querySelectorAll('.middle-panel .tab');
    middleTabs.forEach(tab => {
        tab.addEventListener('click', () => {
            const tabName = tab.getAttribute('data-tab');
            switchMiddleTab(tabName);
        });
    });
}

function switchMiddleTab(tabName) {
    // Update tab active states
    document.querySelectorAll('.middle-panel .tab').forEach(t => t.classList.remove('active'));
    document.querySelectorAll('.middle-panel .tab-content').forEach(c => c.classList.remove('active'));
    
    const activeTab = document.querySelector(`.middle-panel .tab[data-tab="${tabName}"]`);
    const activeContent = document.getElementById(`${tabName}-content`);
    
    if (activeTab) activeTab.classList.add('active');
    if (activeContent) activeContent.classList.add('active');
}

// Visualizer initialization
function initializeVisualizer() {
    visualizerCanvas = document.getElementById('visualizerCanvas');
    if (!visualizerCanvas) return;
    
    visualizerCtx = visualizerCanvas.getContext('2d');
    
    // Set canvas size
    const resizeCanvas = () => {
        const container = visualizerCanvas.parentElement;
        visualizerCanvas.width = container.clientWidth;
        visualizerCanvas.height = container.clientHeight;
        drawVisualizer();
    };
    
    resizeCanvas();
    window.addEventListener('resize', resizeCanvas);
    
    // Draw initial state
    drawVisualizer();
}

function drawVisualizer() {
    if (!visualizerCanvas || !visualizerCtx) return;
    
    const width = visualizerCanvas.width;
    const height = visualizerCanvas.height;
    
    // Clear canvas
    visualizerCtx.fillStyle = '#b0d4f0';
    visualizerCtx.fillRect(0, 0, width, height);
    
    if (toolPath.length === 0) return;
    
    // Calculate bounds
    let minX = Infinity, maxX = -Infinity;
    let minY = Infinity, maxY = -Infinity;
    
    toolPath.forEach(point => {
        minX = Math.min(minX, point.x);
        maxX = Math.max(maxX, point.x);
        minY = Math.min(minY, point.y);
        maxY = Math.max(maxY, point.y);
    });
    
    if (minX === Infinity) return;
    
    // Add padding
    const padding = 20;
    const rangeX = maxX - minX || 1;
    const rangeY = maxY - minY || 1;
    
    // Calculate scale
    const scaleX = (width - padding * 2) / rangeX;
    const scaleY = (height - padding * 2) / rangeY;
    const scale = Math.min(scaleX, scaleY);
    
    // Draw tool path
    visualizerCtx.strokeStyle = '#ffd700';
    visualizerCtx.lineWidth = 1;
    visualizerCtx.beginPath();
    
    toolPath.forEach((point, index) => {
        const x = (point.x - minX) * scale + padding;
        const y = height - ((point.y - minY) * scale + padding); // Flip Y axis
        
        if (index === 0) {
            visualizerCtx.moveTo(x, y);
        } else {
            visualizerCtx.lineTo(x, y);
        }
    });
    
    visualizerCtx.stroke();
    
    // Draw current position marker
    if (currentPosition.x !== undefined && currentPosition.y !== undefined) {
        const x = (currentPosition.x - minX) * scale + padding;
        const y = height - ((currentPosition.y - minY) * scale + padding);
        
        // Draw teardrop marker
        visualizerCtx.fillStyle = '#ffd700';
        visualizerCtx.beginPath();
        visualizerCtx.arc(x, y, 5, 0, Math.PI * 2);
        visualizerCtx.fill();
        
        // Draw triangle tip
        visualizerCtx.beginPath();
        visualizerCtx.moveTo(x, y - 5);
        visualizerCtx.lineTo(x - 3, y - 10);
        visualizerCtx.lineTo(x + 3, y - 10);
        visualizerCtx.closePath();
        visualizerCtx.fill();
    }
}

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

socket.on('gcode_status', (data) => {
    const status = data.status;
    const message = data.message || '';
    const line = data.line !== undefined ? data.line : gcodeCurrentLine;
    const lineNumber = data.lineNumber;
    
    gcodeCurrentLine = line;
    
    if (status === 'completed' || status === 'cancelled') {
        gcodeExecutionState = 'idle';
        gcodeCurrentLine = 0;
        highlightGcodeLine(null, 'completed');
    } else if (status === 'paused') {
        gcodeExecutionState = 'paused';
    } else if (status === 'running') {
        gcodeExecutionState = 'running';
        if (lineNumber !== undefined) {
            highlightGcodeLine(lineNumber, 'executed');
        }
    } else if (status === 'error') {
        if (lineNumber !== undefined) {
            highlightGcodeLine(lineNumber, 'error');
        }
    }
    
    updateGcodeButtons();
    addLog(`G-code: ${message}`, status === 'error' ? 'error' : 'info');
});

function checkExistingConnection() {
    // Check if there's an existing connection to the default IP
    const ip = document.getElementById('ipInput')?.value.trim() || '192.168.1.15';
    
    fetch(`/api/connection/status?ip=${encodeURIComponent(ip)}`)
        .then(response => response.json())
        .then(data => {
            if (data.connected) {
                // Connection exists, restore UI state
                console.log('Found existing connection, restoring UI state');
                // Emit connect event to restore connection for this session
                socket.emit('connect_to_cnc', { ip: ip });
            }
        })
        .catch(error => {
            console.log('No existing connection found or error checking status:', error);
        });
}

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

function resetMachine() {
    if (!isConnected) {
        alert('Not connected to CNC');
        return;
    }
    
    if (confirm('Reset machine? This will send a reset command.')) {
        socket.emit('send_command', { command: '\x18' }); // Ctrl-X (soft reset)
    }
}

function zeroAxis(axis) {
    if (!isConnected) {
        alert('Not connected to CNC');
        return;
    }
    
    if (confirm(`Zero ${axis} axis at current position?`)) {
        socket.emit('send_command', { command: `G92 ${axis}0` });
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
    const statusText = document.getElementById('statusText');
    const statusConnection = document.getElementById('statusConnection');
    const connectBtn = document.getElementById('connectBtn');
    const disconnectBtn = document.getElementById('disconnectBtn');
    const homeBtn = document.getElementById('homeBtn');
    const resetBtn = document.getElementById('resetBtn');
    const jogButtons = document.querySelectorAll('.jog-btn');
    const zeroButtons = document.querySelectorAll('.zero-btn');
    
    if (connected) {
        if (statusText) {
            statusText.textContent = 'CONNECTED';
            statusText.classList.add('connected');
            statusText.classList.remove('disconnected');
        }
        if (statusConnection) {
            statusConnection.textContent = 'CONNECTED';
        }
        if (connectBtn) connectBtn.disabled = true;
        if (disconnectBtn) disconnectBtn.disabled = false;
        if (homeBtn) homeBtn.disabled = false;
        if (resetBtn) resetBtn.disabled = false;
        jogButtons.forEach(btn => {
            // Enable all jog buttons except empty ones
            if (btn.textContent.trim() !== '') {
                btn.disabled = false;
            }
        });
        zeroButtons.forEach(btn => btn.disabled = false);
        startPositionUpdates();
    } else {
        if (statusText) {
            statusText.textContent = 'DISCONNECTED';
            statusText.classList.remove('connected');
            statusText.classList.add('disconnected');
        }
        if (statusConnection) {
            statusConnection.textContent = 'DISCONNECTED';
        }
        if (connectBtn) connectBtn.disabled = false;
        if (disconnectBtn) disconnectBtn.disabled = true;
        if (homeBtn) homeBtn.disabled = true;
        if (resetBtn) resetBtn.disabled = true;
        jogButtons.forEach(btn => btn.disabled = true);
        zeroButtons.forEach(btn => btn.disabled = true);
        stopPositionUpdates();
    }

    addLog(message, connected ? 'info' : 'error');
    updateStatusBar();
    updateGcodeButtons();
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
    
    // Parse feed rate and spindle
    const fsMatch = response.match(/FS:([-\d.]+),([-\d.]+)/);
    if (fsMatch) {
        const feedRateDisplay = document.getElementById('feedRateDisplay');
        const spindleDisplay = document.getElementById('spindleDisplay');
        if (feedRateDisplay) feedRateDisplay.textContent = fsMatch[1];
        if (spindleDisplay) spindleDisplay.textContent = fsMatch[2];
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
                    
                    // Update visualizer current position
                    currentPosition = { x: newXw, y: newYw, z: newZw };
                    drawVisualizer();
                    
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
        
        updateStatusBar();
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

function updateStatusBar() {
    const stepSizeXY = document.getElementById('stepSizeXY');
    const statusStepSize = document.getElementById('statusStepSize');
    if (stepSizeXY && statusStepSize) {
        statusStepSize.textContent = parseFloat(stepSizeXY.value || 10).toFixed(1);
    }
}

function startSquareMovement() {
    if (!isConnected) {
        alert('Not connected to CNC');
        return;
    }

    const size = parseFloat(document.getElementById('squareSize')?.value || 50);
    const feedrate = parseFloat(document.getElementById('squareFeedrate')?.value || 500);

    if (isNaN(size) || size <= 0) {
        alert('Please enter a valid square size');
        return;
    }

    if (isNaN(feedrate) || feedrate <= 0) {
        alert('Please enter a valid feedrate');
        return;
    }

    socket.emit('move_square', {
        size: size,
        feedrate: feedrate
    });
}

function cancelSquareMovement() {
    socket.emit('cancel_square');
}

function updateSquareStatus(status, message, step) {
    addLog(`Square Movement: ${message}`, status === 'error' ? 'error' : 'info');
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
    if (!logContainer) return;
    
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

// G-code file loading
function loadGcodeFile(event) {
    const file = event.target.files[0];
    if (!file) return;
    
    // Check file extension
    const fileName = file.name.toLowerCase();
    if (!fileName.endsWith('.gcode') && !fileName.endsWith('.nc') && !fileName.endsWith('.txt')) {
        alert('Please select a valid G-code file (.gcode, .nc, or .txt)');
        return;
    }
    
    loadedGcodeFile = file;
    
    const reader = new FileReader();
    reader.onload = function(e) {
        gcodeContent = e.target.result;
        displayGcode(gcodeContent, file.name);
        addLog(`G-code file loaded: ${file.name}`, 'info');
    };
    
    reader.onerror = function() {
        alert('Error reading file');
        addLog('Error reading G-code file', 'error');
    };
    
    reader.readAsText(file);
}

function displayGcode(content, fileName) {
    const textarea = document.getElementById('gcodeTextarea');
    const linesContainer = document.getElementById('gcodeLines');
    
    if (textarea) {
        textarea.value = content;
        
        // Create line highlights
        if (linesContainer) {
            const lines = content.split('\n');
            linesContainer.innerHTML = '';
            lines.forEach((line, index) => {
                const lineDiv = document.createElement('div');
                lineDiv.className = 'gcode-line';
                lineDiv.id = `gcode-line-${index + 1}`;
                lineDiv.textContent = line || ' '; // Empty lines need space to maintain height
                linesContainer.appendChild(lineDiv);
            });
        }
        
        // Save to localStorage
        try {
            localStorage.setItem('gcodeContent', content);
            localStorage.setItem('gcodeFileName', fileName || 'Untitled.gcode');
        } catch (e) {
            console.warn('Failed to save G-code to localStorage:', e);
        }
        
        // Update status bar
        const statusFileName = document.getElementById('statusFileName');
        const statusFileRows = document.getElementById('statusFileRows');
        
        if (statusFileName) {
            statusFileName.textContent = fileName || 'Untitled.gcode';
        }
        
        if (statusFileRows) {
            const lines = content.split('\n').length;
            statusFileRows.textContent = `Loaded File: ${lines} rows`;
        }
        
        // Reset execution state
        gcodeExecutionState = 'idle';
        gcodeCurrentLine = 0;
        updateGcodeButtons();
        
        // Switch to G-code tab if not already active
        switchMiddleTab('gcode');
    }
}

function highlightGcodeLine(lineNumber, status) {
    // Remove current line highlight
    const currentLine = document.querySelector('.gcode-line.current');
    if (currentLine) {
        currentLine.classList.remove('current');
    }
    
    if (lineNumber === null) {
        return; // Clear all highlights
    }
    
    const lineElement = document.getElementById(`gcode-line-${lineNumber}`);
    if (lineElement) {
        if (status === 'executed') {
            lineElement.classList.add('executed');
            lineElement.classList.remove('current', 'error');
        } else if (status === 'current') {
            lineElement.classList.add('current');
            lineElement.classList.remove('error');
        } else if (status === 'error') {
            lineElement.classList.add('error');
            lineElement.classList.remove('current');
        }
        
        // Scroll to current line
        lineElement.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }
}

function restoreGcodeFile() {
    try {
        const savedContent = localStorage.getItem('gcodeContent');
        const savedFileName = localStorage.getItem('gcodeFileName');
        
        if (savedContent && savedContent.trim() !== '') {
            gcodeContent = savedContent;
            loadedGcodeFile = savedFileName ? { name: savedFileName } : null;
            
            const textarea = document.getElementById('gcodeTextarea');
            if (textarea) {
                textarea.value = savedContent;
            }
            
            // Update status bar
            const statusFileName = document.getElementById('statusFileName');
            const statusFileRows = document.getElementById('statusFileRows');
            
            if (statusFileName && savedFileName) {
                statusFileName.textContent = savedFileName;
            }
            
            if (statusFileRows) {
                const lines = savedContent.split('\n').length;
                statusFileRows.textContent = `Loaded File: ${lines} rows`;
            }
            
            // Reset execution state
            gcodeExecutionState = 'idle';
            gcodeCurrentLine = 0;
            updateGcodeButtons();
            
            console.log('G-code file restored from localStorage');
        }
    } catch (e) {
        console.warn('Failed to restore G-code from localStorage:', e);
    }
}

// G-code execution functions
function startGcode() {
    if (!isConnected) {
        alert('Not connected to CNC');
        return;
    }
    
    if (!gcodeContent || gcodeContent.trim() === '') {
        alert('No G-code file loaded');
        return;
    }
    
    // Clear previous highlights
    document.querySelectorAll('.gcode-line').forEach(line => {
        line.classList.remove('executed', 'current', 'error');
    });
    
    // Parse G-code into lines
    gcodeLines = gcodeContent.split('\n')
        .map(line => line.trim())
        .filter(line => line !== '' && !line.startsWith(';') && !line.startsWith('('));
    
    if (gcodeLines.length === 0) {
        alert('No valid G-code commands found');
        return;
    }
    
    gcodeCurrentLine = 0;
    gcodeExecutionState = 'running';
    updateGcodeButtons();
    
    addLog(`Starting G-code execution: ${gcodeLines.length} lines`, 'info');
    socket.emit('start_gcode', { lines: gcodeLines });
}

function pauseGcode() {
    if (gcodeExecutionState === 'running') {
        gcodeExecutionState = 'paused';
        updateGcodeButtons();
        socket.emit('pause_gcode');
        addLog('G-code execution paused', 'info');
    }
}

function resumeGcode() {
    if (gcodeExecutionState === 'paused') {
        gcodeExecutionState = 'running';
        updateGcodeButtons();
        socket.emit('resume_gcode');
        addLog('G-code execution resumed', 'info');
    }
}

function cancelGcode() {
    if (gcodeExecutionState === 'running' || gcodeExecutionState === 'paused') {
        gcodeExecutionState = 'cancelled';
        updateGcodeButtons();
        socket.emit('cancel_gcode');
        addLog('G-code execution cancelled', 'info');
        
        // Reset after a moment
        setTimeout(() => {
            gcodeExecutionState = 'idle';
            gcodeCurrentLine = 0;
            updateGcodeButtons();
        }, 1000);
    }
}

function updateGcodeButtons() {
    const startBtn = document.getElementById('gcodeStartBtn');
    const pauseBtn = document.getElementById('gcodePauseBtn');
    const resumeBtn = document.getElementById('gcodeResumeBtn');
    const cancelBtn = document.getElementById('gcodeCancelBtn');
    
    const hasGcode = gcodeContent && gcodeContent.trim() !== '';
    
    if (startBtn) {
        startBtn.disabled = !isConnected || !hasGcode || gcodeExecutionState !== 'idle';
    }
    
    if (pauseBtn) {
        pauseBtn.disabled = gcodeExecutionState !== 'running';
        pauseBtn.style.display = gcodeExecutionState === 'running' ? 'flex' : 'none';
    }
    
    if (resumeBtn) {
        resumeBtn.disabled = gcodeExecutionState !== 'paused';
        resumeBtn.style.display = gcodeExecutionState === 'paused' ? 'flex' : 'none';
    }
    
    if (cancelBtn) {
        cancelBtn.disabled = gcodeExecutionState !== 'running' && gcodeExecutionState !== 'paused';
    }
}

function clearGcode() {
    const textarea = document.getElementById('gcodeTextarea');
    if (textarea) {
        textarea.value = '';
    }
    
    gcodeContent = '';
    loadedGcodeFile = null;
    gcodeLines = [];
    gcodeCurrentLine = 0;
    gcodeExecutionState = 'idle';
    
    // Clear from localStorage
    try {
        localStorage.removeItem('gcodeContent');
        localStorage.removeItem('gcodeFileName');
    } catch (e) {
        console.warn('Failed to clear G-code from localStorage:', e);
    }
    
    const statusFileName = document.getElementById('statusFileName');
    const statusFileRows = document.getElementById('statusFileRows');
    
    if (statusFileName) {
        statusFileName.textContent = 'No file loaded';
    }
    
    if (statusFileRows) {
        statusFileRows.textContent = 'Loaded File: 0 rows';
    }
    
    // Reset file input
    const fileInput = document.getElementById('gcodeFileInput');
    if (fileInput) {
        fileInput.value = '';
    }
    
    updateGcodeButtons();
}

function pauseGcode() {
    if (gcodeExecutionState === 'running') {
        gcodeExecutionState = 'paused';
        updateGcodeButtons();
        socket.emit('pause_gcode');
        addLog('G-code execution paused', 'info');
    }
}

function resumeGcode() {
    if (gcodeExecutionState === 'paused') {
        gcodeExecutionState = 'running';
        updateGcodeButtons();
        socket.emit('resume_gcode');
        addLog('G-code execution resumed', 'info');
    }
}

function cancelGcode() {
    if (gcodeExecutionState === 'running' || gcodeExecutionState === 'paused') {
        gcodeExecutionState = 'cancelled';
        updateGcodeButtons();
        socket.emit('cancel_gcode');
        addLog('G-code execution cancelled', 'info');
        
        // Reset after a moment
        setTimeout(() => {
            gcodeExecutionState = 'idle';
            gcodeCurrentLine = 0;
            updateGcodeButtons();
        }, 1000);
    }
}

function updateGcodeButtons() {
    const startBtn = document.getElementById('gcodeStartBtn');
    const pauseBtn = document.getElementById('gcodePauseBtn');
    const resumeBtn = document.getElementById('gcodeResumeBtn');
    const cancelBtn = document.getElementById('gcodeCancelBtn');
    
    const hasGcode = gcodeContent && gcodeContent.trim() !== '';
    
    if (startBtn) {
        startBtn.disabled = !isConnected || !hasGcode || gcodeExecutionState !== 'idle';
    }
    
    if (pauseBtn) {
        pauseBtn.disabled = gcodeExecutionState !== 'running';
        pauseBtn.style.display = gcodeExecutionState === 'running' ? 'flex' : 'none';
    }
    
    if (resumeBtn) {
        resumeBtn.disabled = gcodeExecutionState !== 'paused';
        resumeBtn.style.display = gcodeExecutionState === 'paused' ? 'flex' : 'none';
    }
    
    if (cancelBtn) {
        cancelBtn.disabled = gcodeExecutionState !== 'running' && gcodeExecutionState !== 'paused';
    }
}
