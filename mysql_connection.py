import mysql.connector
from mysql.connector import Error

def create_connection(database="jarvis_db"):
    connection = None
    try:
        connection = mysql.connector.connect(
            host="localhost",
            user="root",
            password="Rsar@2006",
            database=database
        )
        return connection
    except Error as e:
        print(f"Error while connecting to MySQL: {e}")
        return None

def init_db():
    try:
        # Connect without database to create it
        connection = mysql.connector.connect(
            host="localhost",
            user="root",
            password="Rsar@2006"
        )
        if connection.is_connected():
            cursor = connection.cursor()
            cursor.execute("CREATE DATABASE IF NOT EXISTS jarvis_db")
            cursor.close()
            connection.close()

        # Connect to jarvis_db to create table
        connection = create_connection()
        if connection and connection.is_connected():
            cursor = connection.cursor()
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS memory_store (
                    category VARCHAR(50),
                    key_name VARCHAR(100),
                    value TEXT,
                    PRIMARY KEY (category, key_name)
                )
            """)
            connection.commit()
            cursor.close()
            connection.close()
            print("Database and memory_store table initialized successfully.")
    except Error as e:
        print(f"Error initializing database: {e}")

if __name__ == "__main__":
    init_db()
    conn = create_connection()
    if conn and conn.is_connected():
        print("Successfully connected to jarvis_db")
        conn.close()
