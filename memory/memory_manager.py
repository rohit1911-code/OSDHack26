import json
from threading import Lock
from pathlib import Path
import sys

def get_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent

BASE_DIR    = get_base_dir()

# Ensure we can import mysql_connection from the root directory
sys.path.append(str(BASE_DIR))

try:
    from mysql_connection import create_connection, init_db
    # Ensure DB is initialized when this module is loaded
    init_db()
except ImportError as e:
    print(f"Could not import mysql_connection: {e}")

_lock       = Lock()

MAX_VALUE_LENGTH = 300  

def _empty_memory() -> dict:
    return {
        "identity":      {},
        "preferences":   {},
        "relationships": {},
        "notes":         {}
    }

def load_memory() -> dict:
    memory = _empty_memory()
    try:
        conn = create_connection()
        if conn and conn.is_connected():
            cursor = conn.cursor(dictionary=True)
            cursor.execute("SELECT category, key_name, value FROM memory_store")
            rows = cursor.fetchall()
            for row in rows:
                cat = row['category']
                k = row['key_name']
                v = row['value']
                if cat in memory:
                    memory[cat][k] = {"value": v}
                else:
                    memory[cat] = {k: {"value": v}}
            cursor.close()
            conn.close()
    except Exception as e:
        print(f"[Memory DB] Load error: {e}")
    return memory

def save_memory(memory: dict) -> None:
    if not isinstance(memory, dict):
        return

    with _lock:
        try:
            conn = create_connection()
            if conn and conn.is_connected():
                cursor = conn.cursor()
                for cat, items in memory.items():
                    if not isinstance(items, dict):
                        continue
                    for k, v in items.items():
                        if isinstance(v, dict) and 'value' in v:
                            val = str(v['value'])
                        else:
                            val = str(v)
                        
                        # Use INSERT ... ON DUPLICATE KEY UPDATE
                        cursor.execute("""
                            INSERT INTO memory_store (category, key_name, value)
                            VALUES (%s, %s, %s)
                            ON DUPLICATE KEY UPDATE value = %s
                        """, (cat, k, val, val))
                conn.commit()
                cursor.close()
                conn.close()
        except Exception as e:
            print(f"[Memory DB] Save error: {e}")

def _truncate_value(val: str) -> str:
    if isinstance(val, str) and len(val) > MAX_VALUE_LENGTH:
        return val[:MAX_VALUE_LENGTH].rstrip() + "…"
    return val

def _recursive_update(target: dict, updates: dict) -> bool:
    changed = False

    for key, value in updates.items():
        if value is None:
            continue
        if isinstance(value, str) and not value.strip():
            continue

        if isinstance(value, dict) and "value" not in value:
            if key not in target or not isinstance(target[key], dict):
                target[key] = {}
                changed = True
            if _recursive_update(target[key], value):
                changed = True
        else:
            if isinstance(value, dict) and "value" in value:
                entry = {"value": _truncate_value(str(value["value"]))}
            else:
                entry = {"value": _truncate_value(str(value))}

            if key not in target or target[key] != entry:
                target[key] = entry
                changed = True

    return changed

def update_memory(memory_update: dict) -> dict:
    if not isinstance(memory_update, dict) or not memory_update:
        return load_memory()

    memory = load_memory()

    if _recursive_update(memory, memory_update):
        save_memory(memory)
        print(f"[Memory] Saved to DB: {list(memory_update.keys())}")

    return memory

def format_memory_for_prompt(memory: dict | None) -> str:
    if not memory:
        return ""

    lines = []

    # Identity
    identity = memory.get("identity", {})
    name = identity.get("name", {}).get("value")
    age  = identity.get("age",  {}).get("value")
    bday = identity.get("birthday", {}).get("value")
    city = identity.get("city", {}).get("value")
    if name: lines.append(f"Name: {name}")
    if age:  lines.append(f"Age: {age}")
    if bday: lines.append(f"Birthday: {bday}")
    if city: lines.append(f"City: {city}")

    prefs = memory.get("preferences", {})
    for i, (key, entry) in enumerate(prefs.items()):
        if i >= 5:
            break
        val = entry.get("value") if isinstance(entry, dict) else entry
        if val:
            lines.append(f"{key.replace('_', ' ').title()}: {val}")

    rels = memory.get("relationships", {})
    for i, (key, entry) in enumerate(rels.items()):
        if i >= 5:
            break
        val = entry.get("value") if isinstance(entry, dict) else entry
        if val:
            lines.append(f"{key.title()}: {val}")

    notes = memory.get("notes", {})
    for i, (key, entry) in enumerate(notes.items()):
        if i >= 5:
            break
        val = entry.get("value") if isinstance(entry, dict) else entry
        if val:
            lines.append(f"{key}: {val}")

    if not lines:
        return ""

    result = "[USER MEMORY]\n" + "\n".join(f"- {l}" for l in lines)
    if len(result) > 800:
        result = result[:797] + "…"

    return result + "\n"