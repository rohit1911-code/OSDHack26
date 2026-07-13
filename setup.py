import os
import sys
from setuptools import setup, find_packages

def initialize_project():
    print("Initializing MARK XXX project...")
    
    # Create necessary directories
    config_dir = os.path.join(os.path.dirname(__file__), 'config')
    if not os.path.exists(config_dir):
        os.makedirs(config_dir)
        print("Created config directory.")
        
    # Initialize Database
    try:
        from mysql_connection import init_db
        init_db()
        print("Database initialized successfully.")
    except ImportError:
        print("Could not import mysql_connection. Please ensure dependencies are installed.")
    except Exception as e:
        print(f"Failed to initialize database: {e}")
        
    print("Setup complete! You can now run `python main.py`.")

if __name__ == "__main__":
    if len(sys.argv) == 1:
        # If run simply as `python setup.py`, perform initialization
        initialize_project()
    else:
        # If run with args like `python setup.py install`, use setuptools
        setup(
            name="mark-xxx",
            version="1.0.0",
            description="Next-Generation Personal AI Assistant",
            author="Rohit",
            packages=find_packages(),
            install_requires=[
                "google-genai",
                "pyaudio",
                "Pillow",
                "mysql-connector-python",
                # Note: Add any other dependencies your project relies on here
            ],
            entry_points={
                "console_scripts": [
                    "mark-xxx=main:main",
                ],
            },
        )
