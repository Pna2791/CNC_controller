@echo off
REM Docker run script for FluidNC Controller (Windows)
REM This script builds and runs the Docker container

setlocal enabledelayedexpansion

set IMAGE_NAME=fluidnc-controller
set CONTAINER_NAME=fluidnc-controller
set PORT=5000

echo === FluidNC Controller Docker Setup ===

REM Check if Docker is running
docker info >nul 2>&1
if errorlevel 1 (
    echo Error: Docker is not running. Please start Docker and try again.
    exit /b 1
)

if "%1"=="build" goto build
if "%1"=="run" goto run
if "%1"=="logs" goto logs
if "%1"=="stop" goto stop
if "%1"=="rm" goto remove
if "%1"=="restart" goto restart
if "%1"=="build-run" goto build_run
if "%1"=="" goto build_run

echo Usage: %0 {build^|run^|build-run^|logs^|stop^|rm^|restart}
echo.
echo Commands:
echo   build      - Build the Docker image
echo   run        - Run the container (assumes image is built)
echo   build-run  - Build and run (default)
echo   logs       - Show container logs
echo   stop       - Stop the container
echo   rm         - Remove the container
echo   restart    - Restart the container
exit /b 1

:build
echo Building Docker image...
docker build -t %IMAGE_NAME% .
if errorlevel 1 (
    echo Error: Failed to build image
    exit /b 1
)
echo Image built successfully!
goto end

:run
echo Starting container...
docker run -d --name %CONTAINER_NAME% -p %PORT%:5000 --restart unless-stopped %IMAGE_NAME%
if errorlevel 1 (
    echo Error: Failed to start container
    exit /b 1
)
echo Container started successfully!
echo Application is running at: http://localhost:%PORT%
echo To view logs: docker logs -f %CONTAINER_NAME%
echo To stop: docker stop %CONTAINER_NAME%
goto end

:build_run
call :build
call :cleanup
call :run
goto end

:cleanup
docker ps -a --format "{{.Names}}" | findstr /C:"%CONTAINER_NAME%" >nul 2>&1
if not errorlevel 1 (
    echo Stopping and removing existing container...
    docker stop %CONTAINER_NAME% >nul 2>&1
    docker rm %CONTAINER_NAME% >nul 2>&1
)
goto :eof

:logs
echo Showing container logs...
docker logs -f %CONTAINER_NAME%
goto end

:stop
echo Stopping container...
docker stop %CONTAINER_NAME%
if errorlevel 1 (
    echo Error: Failed to stop container
    exit /b 1
)
echo Container stopped!
goto end

:remove
echo Removing container...
docker stop %CONTAINER_NAME% >nul 2>&1
docker rm %CONTAINER_NAME%
if errorlevel 1 (
    echo Error: Failed to remove container
    exit /b 1
)
echo Container removed!
goto end

:restart
call :stop
call :cleanup
call :run
goto end

:end
endlocal
