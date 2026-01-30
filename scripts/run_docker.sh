#!/bin/bash

# Docker run script for FluidNC Controller
# This script builds and runs the Docker container

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Configuration
IMAGE_NAME="fluidnc-controller"
CONTAINER_NAME="fluidnc-controller"
PORT=5000

echo -e "${GREEN}=== FluidNC Controller Docker Setup ===${NC}"

# Check if Docker is running
if ! docker info > /dev/null 2>&1; then
    echo -e "${RED}Error: Docker is not running. Please start Docker and try again.${NC}"
    exit 1
fi

# Function to build the image
build_image() {
    echo -e "${YELLOW}Building Docker image...${NC}"
    docker build -t $IMAGE_NAME .
    echo -e "${GREEN}Image built successfully!${NC}"
}

# Function to stop and remove existing container
cleanup_container() {
    if docker ps -a --format '{{.Names}}' | grep -q "^${CONTAINER_NAME}$"; then
        echo -e "${YELLOW}Stopping and removing existing container...${NC}"
        docker stop $CONTAINER_NAME > /dev/null 2>&1 || true
        docker rm $CONTAINER_NAME > /dev/null 2>&1 || true
    fi
}

# Function to run the container
run_container() {
    echo -e "${YELLOW}Starting container...${NC}"
    docker run -d \
        --name $CONTAINER_NAME \
        -p $PORT:5000 \
        --restart unless-stopped \
        $IMAGE_NAME
    
    echo -e "${GREEN}Container started successfully!${NC}"
    echo -e "${GREEN}Application is running at: http://localhost:$PORT${NC}"
    echo -e "${YELLOW}To view logs: docker logs -f $CONTAINER_NAME${NC}"
    echo -e "${YELLOW}To stop: docker stop $CONTAINER_NAME${NC}"
}

# Function to show logs
show_logs() {
    echo -e "${YELLOW}Showing container logs...${NC}"
    docker logs -f $CONTAINER_NAME
}

# Function to stop the container
stop_container() {
    echo -e "${YELLOW}Stopping container...${NC}"
    docker stop $CONTAINER_NAME
    echo -e "${GREEN}Container stopped!${NC}"
}

# Function to remove the container
remove_container() {
    echo -e "${YELLOW}Removing container...${NC}"
    docker stop $CONTAINER_NAME > /dev/null 2>&1 || true
    docker rm $CONTAINER_NAME
    echo -e "${GREEN}Container removed!${NC}"
}

# Main script logic
case "${1:-build-run}" in
    build)
        build_image
        ;;
    run)
        cleanup_container
        run_container
        ;;
    build-run)
        build_image
        cleanup_container
        run_container
        ;;
    logs)
        show_logs
        ;;
    stop)
        stop_container
        ;;
    rm)
        remove_container
        ;;
    restart)
        stop_container
        cleanup_container
        run_container
        ;;
    *)
        echo "Usage: $0 {build|run|build-run|logs|stop|rm|restart}"
        echo ""
        echo "Commands:"
        echo "  build      - Build the Docker image"
        echo "  run        - Run the container (assumes image is built)"
        echo "  build-run  - Build and run (default)"
        echo "  logs       - Show container logs"
        echo "  stop       - Stop the container"
        echo "  rm         - Remove the container"
        echo "  restart    - Restart the container"
        exit 1
        ;;
esac
