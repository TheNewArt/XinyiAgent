"""
Quick Start Script for XinyiAgent

This script helps users quickly set up and run XinyiAgent.
"""

import os
import subprocess
import sys
from pathlib import Path


def print_banner():
    """Print welcome banner."""
    banner = """
    ╔═══════════════════════════════════════════════════════════╗
    ║                                                           ║
    ║              XinyiAgent - Quick Start                     ║
    ║                                                           ║
    ║     Enterprise-grade Industrial Agent Framework           ║
    ║                Powered by LangGraph                       ║
    ║                                                           ║
    ╚═══════════════════════════════════════════════════════════╝
    """
    print(banner)


def check_python_version():
    """Check if Python version is compatible."""
    version = sys.version_info
    print(f"✓ Python version: {version.major}.{version.minor}.{version.micro}")
    
    if version.major < 3 or (version.major == 3 and version.minor < 10):
        print("✗ Error: Python 3.10+ is required")
        return False
    
    return True


def check_env_file():
    """Check if .env file exists."""
    env_file = Path(".env")
    
    if not env_file.exists():
        print("⚠ .env file not found")
        print("  Creating from .env.example...")
        
        env_example = Path(".env.example")
        if env_example.exists():
            import shutil
            shutil.copy(env_example, env_file)
            print("✓ Created .env file")
            print("  ⚠ Please edit .env and set your API keys")
        else:
            print("✗ .env.example not found")
            return False
    else:
        print("✓ .env file exists")
    
    return True


def install_dependencies():
    """Install project dependencies."""
    print("\nInstalling dependencies...")
    
    try:
        subprocess.check_call([
            sys.executable, "-m", "pip", "install", "-e", "."
        ])
        print("✓ Dependencies installed")
        return True
    except subprocess.CalledProcessError as e:
        print(f"✗ Failed to install dependencies: {e}")
        return False


def run_server(host: str = "0.0.0.0", port: int = 8000, reload: bool = True):
    """Run the XinyiAgent server."""
    print(f"\nStarting XinyiAgent server...")
    print(f"  Host: {host}")
    print(f"  Port: {port}")
    print(f"  Reload: {reload}")
    print("\nAccess the API documentation at:")
    print(f"  http://localhost:{port}/docs")
    print("\nPress Ctrl+C to stop the server\n")
    
    import uvicorn
    uvicorn.run(
        "xinyi_agent.main:app",
        host=host,
        port=port,
        reload=reload,
    )


def run_tests():
    """Run test suite."""
    print("\nRunning tests...")
    
    try:
        subprocess.check_call([
            sys.executable, "-m", "pytest", "tests/", "-v", "--asyncio-mode=auto"
        ])
        print("✓ All tests passed")
        return True
    except subprocess.CalledProcessError as e:
        print(f"✗ Tests failed: {e}")
        return False


def main():
    """Main entry point."""
    print_banner()
    
    # Check Python version
    if not check_python_version():
        sys.exit(1)
    
    # Check environment file
    if not check_env_file():
        sys.exit(1)
    
    # Parse arguments
    import argparse
    parser = argparse.ArgumentParser(description="XinyiAgent Quick Start")
    parser.add_argument(
        "--install",
        action="store_true",
        help="Install dependencies",
    )
    parser.add_argument(
        "--test",
        action="store_true",
        help="Run tests",
    )
    parser.add_argument(
        "--host",
        default="0.0.0.0",
        help="Host to bind to (default: 0.0.0.0)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Port to bind to (default: 8000)",
    )
    parser.add_argument(
        "--no-reload",
        action="store_true",
        help="Disable auto-reload",
    )
    
    args = parser.parse_args()
    
    # Install dependencies if requested
    if args.install:
        if not install_dependencies():
            sys.exit(1)
    
    # Run tests if requested
    if args.test:
        if not run_tests():
            sys.exit(1)
        return
    
    # Run server
    run_server(
        host=args.host,
        port=args.port,
        reload=not args.no_reload,
    )


if __name__ == "__main__":
    main()
